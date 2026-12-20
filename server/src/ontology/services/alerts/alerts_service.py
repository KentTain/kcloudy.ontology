"""告警投递管道（三期 2.1-2.4/2.6，design D1）

事件驱动 + 任务队列异步投递：
change event 流（ontology_entity_changed_events）→ AlertMatcherWorker 评估
启用订阅 → 命中经 task_service.submit 入队 → AlertDeliveryTaskConsumer 执行
webhook POST 并落 om_alert_delivery 观测记录。

- 投递绝不内联同步执行；失败由任务骨架重试（重试上限后写 dead 死信记录）
- slack/msTeams 目的地类型预留，投递触发即写「暂不支持」失败记录，不假成功
- 运行观测端点（processedEvents/failedEvents/eventsRecord/diagnosticInfo）
  全部由 om_alert_delivery 聚合
"""

import asyncio
import hashlib
import hmac
import json
from datetime import UTC, datetime

import httpx
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.cache.redis_util import RedisUtil
from framework.tasks.consumer import TaskConsumer
from framework.tasks.service import TaskContext
from framework.tasks.store_protocol import TaskRecord
from ontology.models.alerts import OmAlertDelivery, OmEventSubscriptionEntity
from ontology.services.entity.events_sse_service import STREAM as CHANGE_EVENT_STREAM

_logger = logger.bind(name=__name__)

ALERT_DELIVERY_TASK_TYPE = "ontology_alert_deliver"
ALERT_DELIVERY_TASK_QUEUE = "ontology_alert_deliver_tasks"

MAX_DELIVERY_ATTEMPTS = 3
SUPPORTED_DESTINATION_TYPES = ("webhook",)
UNSUPPORTED_MESSAGE = "目的地类型暂不支持（本期仅 webhook），禁止假成功"


class UnsupportedDestinationError(ValueError):
    """目的地类型未适配（slack/msTeams 预留）"""


def _now() -> datetime:
    return datetime.now(UTC)


def _subscription_destinations(payload: dict) -> list[dict]:
    destinations = payload.get("destinations")
    if isinstance(destinations, list) and destinations:
        return destinations
    single = payload.get("destination")
    return [single] if isinstance(single, dict) and single else []


def _subscription_matches(payload: dict, event: dict) -> bool:
    """订阅条件匹配：filter.entityType / filter.changeType（空 = 全部）"""
    if not payload.get("enabled", True):
        return False
    event_filter = payload.get("filter") or {}
    entity_type = event_filter.get("entityType")
    if entity_type and entity_type != event.get("entity_type"):
        return False
    change_type = event_filter.get("changeType")
    if change_type and change_type != event.get("change_type"):
        return False
    return True


async def list_enabled_subscriptions(session: AsyncSession) -> list[OmEventSubscriptionEntity]:
    query = (
        select(OmEventSubscriptionEntity)
        .where(OmEventSubscriptionEntity.deleted.is_(False))
    )
    result = await session.execute(query)
    return [row for row in result.scalars().all() if row.payload.get("enabled", True)]


async def record_delivery(
    session: AsyncSession,
    *,
    subscription: OmEventSubscriptionEntity,
    event: dict,
    destination: dict,
    status: str,
    attempts: int,
    last_error: str | None = None,
) -> None:
    session.add(
        OmAlertDelivery(
            subscription_id=str(subscription.id),
            subscription_name=subscription.name,
            event_id=str(event.get("id") or event.get("event_id") or ""),
            event_type=str(event.get("change_type", "")),
            entity_type=str(event.get("entity_type", "")),
            entity_fqn=str(event.get("fully_qualified_name", "")),
            destination_type=str(destination.get("type", "")),
            destination_url=str(destination.get("url", "")),
            status=status,
            attempts=attempts,
            last_error=last_error,
            delivered_at=_now() if status == "success" else None,
        )
    )
    await session.flush()


async def match_and_submit(session: AsyncSession, event: dict) -> int:
    """订阅匹配器：评估单条 change event，命中订阅入队投递

    slack/msTeams 目的地不入队，直接写「暂不支持」失败观测记录。
    返回入队（含直记失败）的目的地数。
    """
    from framework.tasks.service import task_service

    submitted = 0
    for subscription in await list_enabled_subscriptions(session):
        if not _subscription_matches(subscription.payload or {}, event):
            continue
        for destination in _subscription_destinations(subscription.payload or {}):
            dest_type = str(destination.get("type", "webhook"))
            if dest_type not in SUPPORTED_DESTINATION_TYPES:
                await record_delivery(
                    session,
                    subscription=subscription,
                    event=event,
                    destination=destination,
                    status="failed",
                    attempts=1,
                    last_error=UNSUPPORTED_MESSAGE,
                )
                submitted += 1
                continue
            await task_service.submit(
                session,
                task_type=ALERT_DELIVERY_TASK_TYPE,
                queue=ALERT_DELIVERY_TASK_QUEUE,
                config_snapshot={
                    "subscriptionId": str(subscription.id),
                    "destination": destination,
                    "event": event,
                },
                resource_type="eventSubscription",
                resource_id=str(subscription.id),
            )
            submitted += 1
    return submitted


def _sign(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def deliver_webhook(
    destination: dict, event: dict, *, timeout: float = 10.0
) -> None:
    """webhook POST（HMAC-SHA256 签名头可选）；非 2xx 抛错由调用方记录"""
    body = json.dumps(event, ensure_ascii=False, default=str).encode()
    headers = {
        "Content-Type": "application/json",
        "X-Ontology-Event-Id": str(event.get("id", "")),
        "X-Ontology-Event-Type": str(event.get("change_type", "")),
    }
    secret = destination.get("secret")
    if secret:
        headers["X-Ontology-Signature"] = _sign(str(secret), body)
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(str(destination["url"]), content=body, headers=headers)
        response.raise_for_status()


async def execute_delivery(session: AsyncSession, config: dict) -> str:
    """投递任务执行体：webhook POST + 观测记录；返回终态 status"""
    from ontology.services.entity.entity_repository import EntityRepository
    from ontology.entities import EVENT_SUBSCRIPTION_SPEC

    subscription = await EntityRepository(EVENT_SUBSCRIPTION_SPEC).get_by_id(
        session, str(config["subscriptionId"])
    )
    if subscription is None or not subscription.payload.get("enabled", True):
        # 订阅已删/禁用：静默跳过（不再产生投递与观测）
        return "skipped"

    destination = config["destination"]
    event = config.get("event") or {}
    attempts = await _count_prior_attempts(
        session, str(subscription.id), str(event.get("id", "")), str(destination.get("url", ""))
    )
    if attempts >= MAX_DELIVERY_ATTEMPTS:
        await record_delivery(
            session,
            subscription=subscription,
            event=event,
            destination=destination,
            status="dead",
            attempts=attempts + 1,
            last_error="重试上限已达，进入死信",
        )
        return "dead"
    try:
        await deliver_webhook(destination, event)
    except Exception as error:  # noqa: BLE001 投递失败记录后抛出由骨架重试
        final = "failed" if attempts + 1 >= MAX_DELIVERY_ATTEMPTS else "failed"
        await record_delivery(
            session,
            subscription=subscription,
            event=event,
            destination=destination,
            status=final,
            attempts=attempts + 1,
            last_error=str(error)[:2000],
        )
        raise
    await record_delivery(
        session,
        subscription=subscription,
        event=event,
        destination=destination,
        status="success",
        attempts=attempts + 1,
    )
    return "success"


async def _count_prior_attempts(
    session: AsyncSession, subscription_id: str, event_id: str, url: str
) -> int:
    result = await session.execute(
        # 实体列形态计数：纯聚合 select_from 不触发租户自动过滤
        select(func.count(OmAlertDelivery.id)).where(
            OmAlertDelivery.subscription_id == subscription_id,
            OmAlertDelivery.event_id == event_id,
            OmAlertDelivery.destination_url == url,
        )
    )
    return int(result.scalar_one() or 0)


async def test_destination(destination: dict, sample_event: dict | None = None) -> dict:
    """testDestination：同步发送测试消息并返回投递结果（不入队不落观测）"""
    dest_type = str(destination.get("type", "webhook"))
    if dest_type not in SUPPORTED_DESTINATION_TYPES:
        raise UnsupportedDestinationError(
            f"{dest_type} " + UNSUPPORTED_MESSAGE
        )
    if not destination.get("url"):
        raise ValueError("目的地缺少 url")
    event = sample_event or {
        "id": "test-destination",
        "change_type": "test",
        "entity_type": "eventSubscription",
        "fully_qualified_name": "test.destination",
        "message": "这是一条 testDestination 测试消息",
    }
    try:
        await deliver_webhook(destination, event)
    except Exception as error:  # noqa: BLE001 返回失败结果而非 500
        return {"success": False, "error": str(error)[:500]}
    return {"success": True, "error": None}


class AlertDeliveryTaskConsumer(TaskConsumer):
    """投递消费者：execute 交由 execute_delivery（观测记录在同一任务会话）"""

    task_type = ALERT_DELIVERY_TASK_TYPE
    queue = ALERT_DELIVERY_TASK_QUEUE

    async def execute(self, task: TaskRecord, ctx: TaskContext) -> None:
        from framework.database.dependencies import get_task_session

        config = task.config_snapshot or {}
        async with get_task_session() as session:
            await execute_delivery(session, config)
            await session.commit()


# —— 运行观测聚合（controller 消费） ——


def _delivery_to_dict(row: OmAlertDelivery) -> dict:
    return {
        "id": str(row.id),
        "subscriptionId": str(row.subscription_id),
        "subscriptionName": row.subscription_name,
        "eventId": row.event_id,
        "eventType": row.event_type,
        "entityType": row.entity_type,
        "entityFQN": row.entity_fqn,
        "destinationType": row.destination_type,
        "destinationUrl": row.destination_url,
        "status": row.status,
        "attempts": row.attempts,
        "lastError": row.last_error,
        "deliveredAt": row.delivered_at.isoformat() if row.delivered_at else None,
        "timestamp": row.created_at.isoformat() if row.created_at else None,
    }


async def list_deliveries(
    session: AsyncSession,
    *,
    subscription_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> list[dict]:
    query = select(OmAlertDelivery).order_by(OmAlertDelivery.created_at.desc())
    if subscription_id:
        query = query.where(OmAlertDelivery.subscription_id == subscription_id)
    if status:
        query = query.where(OmAlertDelivery.status == status)
    result = await session.execute(query.limit(limit))
    return [_delivery_to_dict(row) for row in result.scalars().all()]


async def delivery_summary(
    session: AsyncSession, subscription_id: str
) -> dict:
    rows = await list_deliveries(session, subscription_id=subscription_id, limit=500)
    success = [row for row in rows if row["status"] == "success"]
    failed = [row for row in rows if row["status"] == "failed"]
    dead = [row for row in rows if row["status"] == "dead"]
    return {
        "subscriptionId": subscription_id,
        "processedCount": len(success),
        "failedCount": len(failed) + len(dead),
        "deadCount": len(dead),
        "lastDeliveryAt": rows[0]["timestamp"] if rows else None,
        "recentErrors": [row["lastError"] for row in failed[:5] if row["lastError"]],
    }


class AlertMatcherWorker:
    """change event 流后台消费者：评估命中并入队（独立游标，重启从最新开始）"""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()

    async def _run(self) -> None:
        from framework.tenant.context import TenantContext
        from framework.database.dependencies import get_listener_session

        cursor = "$"
        _logger.info("告警匹配器启动（流: {}）", CHANGE_EVENT_STREAM)
        while not self._stopping.is_set():
            try:
                raw = await RedisUtil.xread({CHANGE_EVENT_STREAM: cursor}, count=50, block=2000)
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001 Redis 抖动退避
                _logger.warning(f"告警匹配器读取失败: {error}")
                await asyncio.sleep(2)
                continue
            if not raw:
                continue
            for _stream, batch in raw:
                for message_id, fields in batch:
                    cursor = message_id
                    try:
                        event = json.loads(fields.get("data", "{}"))
                    except json.JSONDecodeError:
                        continue
                    tenant_id = event.get("tenant_id")
                    if not tenant_id:
                        continue
                    try:
                        async with get_listener_session() as session:
                            TenantContext.set_tenant_id(tenant_id)
                            await match_and_submit(session, {"id": message_id, **event})
                            await session.commit()
                    except Exception as error:  # noqa: BLE001 单事件失败不影响后续
                        _logger.warning(f"告警匹配失败 {message_id}: {error}")
                    finally:
                        TenantContext.clear()

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        self._stopping.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass


alert_matcher_worker = AlertMatcherWorker()


alert_delivery_task_consumer = AlertDeliveryTaskConsumer()


async def setup_alert_consumers() -> None:
    await alert_delivery_task_consumer.start()
    alert_matcher_worker.start()


async def cleanup_alert_consumers() -> None:
    await alert_matcher_worker.stop()
    await alert_delivery_task_consumer.stop()
