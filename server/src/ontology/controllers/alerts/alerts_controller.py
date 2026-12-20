"""告警订阅非 CRUD 端点（三期 2.1/2.4/2.6）

CRUD 14 端点由实体引擎工厂承载（eventSubscriptions collection）；本路由承载：
testDestination、按订阅/全量的状态查询、资源枚举、变更历史、syncOffset、
目的地管理（3 条）与运行观测 4 组端点（om_alert_delivery 聚合）。

挂载顺序：先于 eventSubscriptions 工厂路由（贪婪 /name/{fqn:path} 吞子路径）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.response import ApiResponse
from framework.database.dependencies import get_db_session
from framework.entity.registry import ENTITY_REGISTRY
from ontology.entities import EVENT_SUBSCRIPTION_SPEC
from ontology.services.alerts import alerts_service
from ontology.services.entity.entity_repository import EntityRepository

router = APIRouter()


def _repo() -> EntityRepository:
    return EntityRepository(EVENT_SUBSCRIPTION_SPEC)


async def _require_subscription(session: AsyncSession, entity_id: str):
    entity = await _repo().get_by_id(session, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"订阅不存在: {entity_id}")
    return entity


@router.post("/testDestination")
async def test_destination(body: dict, session: AsyncSession = Depends(get_db_session)):
    """发送测试消息到目的地并返回投递结果（不入队不落观测）"""
    destination = body.get("destination") or {}
    try:
        result = await alerts_service.test_destination(destination, body.get("sampleEvent"))
    except alerts_service.UnsupportedDestinationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return ApiResponse.success(data=result)


# ------------------------------------------------------------------
# Q3（批4）：Alon 形态别名——name/{fqn} 与 id/{id} 前缀、双资源路径、事件列表
# ------------------------------------------------------------------


async def _subscription_id_by_fqn(session: AsyncSession, fqn: str) -> str:
    entity = await _repo().get_by_fqn(session, fqn)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"订阅不存在: {fqn}")
    return entity.id


@router.get("/Notification/resources")
@router.get("/observability/resources")
async def list_resources_om_aliases():
    """Alon 双路径别名（与 /resources 同面）"""
    return await list_resources()


@router.get("/name/{fqn:path}/diagnosticInfo")
async def diagnostic_info_by_name(
    fqn: str, session: AsyncSession = Depends(get_db_session)
):
    entity_id = await _subscription_id_by_fqn(session, fqn)
    return await diagnostic_info(entity_id, session)


@router.get("/name/{fqn:path}/eventsRecord")
async def events_record_by_name(
    fqn: str,
    session: AsyncSession = Depends(get_db_session),
    listCountOnly: bool = False,
):
    entity_id = await _subscription_id_by_fqn(session, fqn)
    return await events_record(entity_id, 50, session)


@router.put("/name/{fqn:path}/syncOffset")
async def sync_offset_by_name(
    fqn: str, body: dict, session: AsyncSession = Depends(get_db_session)
):
    entity_id = await _subscription_id_by_fqn(session, fqn)
    return await sync_offset(entity_id, body, session)


@router.get("/id/{entity_id}/listEvents")
async def list_events_by_id(
    entity_id: str,
    session: AsyncSession = Depends(get_db_session),
    limit: int = Query(50, ge=1, le=200),
    paginationOffset: int = Query(0, ge=0),
    status: str | None = Query(None),
):
    """订阅触达事件列表（成功+失败合并，status 过滤）"""
    await _require_subscription(session, entity_id)
    rows = await alerts_service.list_deliveries(
        session, subscription_id=entity_id, limit=limit + paginationOffset
    )
    if status:
        rows = [row for row in rows if str(row.get("status", "")) == status]
    rows = rows[paginationOffset : paginationOffset + limit]
    return ApiResponse.success(
        data={"events": rows, "count": len(rows), "offset": paginationOffset}
    )


@router.get("/resources")
async def list_resources():
    """订阅资源枚举：可订阅的实体类型与变更类型清单"""
    return ApiResponse.success(
        data={
            "entityTypes": sorted(ENTITY_REGISTRY.keys()),
            "changeTypes": ["created", "updated", "patched", "deleted", "restored"],
        }
    )


@router.get("/status")
async def list_statuses(session: AsyncSession = Depends(get_db_session)):
    """全订阅状态列表（含各订阅投递摘要）"""
    subscriptions = await _repo().list_entities(session, limit=1000)
    data = []
    for subscription in subscriptions:
        summary = await alerts_service.delivery_summary(session, str(subscription.id))
        data.append(
            {
                "subscriptionId": str(subscription.id),
                "name": subscription.name,
                "enabled": bool((subscription.payload or {}).get("enabled", True)),
                "destinations": alerts_service._subscription_destinations(
                    subscription.payload or {}
                ),
                **summary,
            }
        )
    return ApiResponse.success(data=data)


@router.get("/{entity_id}/status")
async def get_status(entity_id: str, session: AsyncSession = Depends(get_db_session)):
    subscription = await _require_subscription(session, entity_id)
    summary = await alerts_service.delivery_summary(session, str(subscription.id))
    return ApiResponse.success(
        data={
            "subscriptionId": str(subscription.id),
            "name": subscription.name,
            "enabled": bool((subscription.payload or {}).get("enabled", True)),
            "destinations": alerts_service._subscription_destinations(
                subscription.payload or {}
            ),
            **summary,
        }
    )


@router.get("/{entity_id}/processedEvents")
async def processed_events(
    entity_id: str, limit: int = 50, session: AsyncSession = Depends(get_db_session)
):
    await _require_subscription(session, entity_id)
    rows = await alerts_service.list_deliveries(
        session, subscription_id=entity_id, status="success", limit=limit
    )
    return ApiResponse.success(data={"events": rows, "count": len(rows)})


@router.get("/{entity_id}/failedEvents")
async def failed_events(
    entity_id: str, limit: int = 50, session: AsyncSession = Depends(get_db_session)
):
    await _require_subscription(session, entity_id)
    failed = await alerts_service.list_deliveries(
        session, subscription_id=entity_id, status="failed", limit=limit
    )
    dead = await alerts_service.list_deliveries(
        session, subscription_id=entity_id, status="dead", limit=limit
    )
    return ApiResponse.success(
        data={"events": failed + dead, "count": len(failed) + len(dead)}
    )


@router.get("/{entity_id}/eventsRecord")
async def events_record(
    entity_id: str, limit: int = 50, session: AsyncSession = Depends(get_db_session)
):
    await _require_subscription(session, entity_id)
    rows = await alerts_service.list_deliveries(
        session, subscription_id=entity_id, limit=limit
    )
    return ApiResponse.success(data={"events": rows, "count": len(rows)})


@router.get("/{entity_id}/diagnosticInfo")
async def diagnostic_info(entity_id: str, session: AsyncSession = Depends(get_db_session)):
    await _require_subscription(session, entity_id)
    summary = await alerts_service.delivery_summary(session, entity_id)
    return ApiResponse.success(data=summary)


@router.get("/{entity_id}/history")
async def history(entity_id: str, session: AsyncSession = Depends(get_db_session)):
    """订阅变更历史（版本链投影为 history 条目）"""
    versions = await _repo().list_versions(session, entity_id)
    return ApiResponse.success(
        data=[
            {
                "version": str(row.version),
                "changeType": "updated",
                "timestamp": row.created_at.isoformat() if row.created_at else None,
            }
            for row in versions
        ]
    )


@router.put("/{entity_id}/syncOffset")
async def sync_offset(entity_id: str, body: dict, session: AsyncSession = Depends(get_db_session)):
    """记录订阅同步游标（payload.syncOffset，经 update_entity 递增版本）"""
    await _require_subscription(session, entity_id)
    offset = body.get("syncOffset")
    if offset is None:
        raise HTTPException(status_code=400, detail="缺少 syncOffset")
    entity = await _repo().get_by_id(session, entity_id, include_deleted=True)
    payload = dict(entity.payload or {})
    payload["syncOffset"] = offset
    updated = await _repo().update_entity(session, entity_id, payload=payload)
    return ApiResponse.success(
        data={"syncOffset": (updated.payload or {}).get("syncOffset")}
    )


@router.get("/{entity_id}/destinations")
async def list_destinations(entity_id: str, session: AsyncSession = Depends(get_db_session)):
    subscription = await _require_subscription(session, entity_id)
    return ApiResponse.success(
        data=alerts_service._subscription_destinations(subscription.payload or {})
    )


@router.put("/{entity_id}/destinations")
async def replace_destinations(
    entity_id: str, body: dict, session: AsyncSession = Depends(get_db_session)
):
    await _require_subscription(session, entity_id)
    destinations = body.get("destinations")
    if not isinstance(destinations, list):
        raise HTTPException(status_code=400, detail="destinations 必须为列表")
    entity = await _repo().get_by_id(session, entity_id, include_deleted=True)
    payload = dict(entity.payload or {})
    payload["destinations"] = destinations
    await _repo().update_entity(session, entity_id, payload=payload)
    return ApiResponse.success(data=destinations)


@router.post("/{entity_id}/destinations")
async def add_destination(
    entity_id: str, body: dict, session: AsyncSession = Depends(get_db_session)
):
    await _require_subscription(session, entity_id)
    destination = body.get("destination") or {}
    if not destination.get("type") or not destination.get("url"):
        raise HTTPException(status_code=400, detail="目的地缺少 type/url")
    entity = await _repo().get_by_id(session, entity_id, include_deleted=True)
    payload = dict(entity.payload or {})
    destinations = alerts_service._subscription_destinations(payload)
    destinations.append(destination)
    payload["destinations"] = destinations
    await _repo().update_entity(session, entity_id, payload=payload)
    return ApiResponse.success(data=destinations)
