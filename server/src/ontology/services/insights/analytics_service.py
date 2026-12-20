"""Web 使用分析服务（C7 D5）：采集校验 / 每日聚合 / 查询读面

事件表 om_web_analytic_event 分钟桶幂等（同租户同用户同事件同实体同分钟
仅一行）；聚合写 om_report_data（webAnalyticsEntityView/
webAnalyticsUserActivity）同日幂等覆盖 upsert；顺带清理超过保留期的原始
事件。聚合任务跨租户执行：租户上下文临时清空，SQL 条件显式带 tenant_id。
"""

import logging
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from loguru import logger
from sqlalchemy import case, delete, distinct, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.common.paging import build_paging
from framework.entity.registry import ENTITY_REGISTRY
from ontology.models.insights import OmWebAnalyticEvent
from ontology.models.insights import OmReportData
from ontology.services.entity.entity_repository import EntityRepository

_logger = logger.bind(name=__name__)

EVENT_TYPES = ("entityView", "pageView")
PAGEVIEW_ENTITY_TYPE = "page"
REPORT_TYPE_ENTITY_VIEW = "webAnalyticsEntityView"
REPORT_TYPE_USER_ACTIVITY = "webAnalyticsUserActivity"
VALID_REPORT_DATA_TYPES = (REPORT_TYPE_ENTITY_VIEW, REPORT_TYPE_USER_ACTIVITY)
EVENT_RETENTION_DAYS = 90
TOP_N = 20


class AnalyticsValidationError(Exception):
    """批量事件校验失败（errors 为逐条错误说明）"""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


class UnknownReportTypeError(Exception):
    """未知的 reportDataType"""

    def __init__(self, report_type: str):
        self.report_type = report_type
        super().__init__(f"未知报表类型: {report_type}")


def require_report_type(report_type: str) -> str:
    if report_type not in VALID_REPORT_DATA_TYPES:
        raise UnknownReportTypeError(report_type)
    return report_type


def _parse_ts(raw) -> datetime | None:
    """eventTs 宽松解析：ISO 字符串或 epoch 毫秒；非法返回 None（服务端补时）"""
    if raw is None:
        return None
    try:
        if isinstance(raw, (int, float)):
            return datetime.fromtimestamp(raw / 1000, tz=timezone.utc)
        parsed = datetime.fromisoformat(str(raw))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _minute_bucket(ts: datetime) -> datetime:
    return ts.replace(second=0, microsecond=0)


async def collect_events(
    session: AsyncSession,
    *,
    tenant_id: str,
    user_id: str,
    events,
) -> dict:
    """批量采集：类型枚举 + entityView 引用存在性校验，非法整批 400 逐条错误

    落库走 pg_insert on_conflict_do_nothing：分钟桶重复静默去重（幂等）。
    """
    if not isinstance(events, list) or not events:
        raise AnalyticsValidationError(["events 必须为非空数组"])

    errors: list[str] = []
    rows: list[dict] = []
    now = datetime.now(timezone.utc)
    for index, item in enumerate(events, start=1):
        if not isinstance(item, dict):
            errors.append(f"第{index}条: 事件必须为对象")
            continue
        event_type = item.get("eventType")
        entity_type = str(item.get("entityType") or "")
        entity_fqn = str(item.get("entityFqn") or "")
        if event_type not in EVENT_TYPES:
            errors.append(f"第{index}条: eventType 非法: {event_type!r}")
            continue
        if not entity_type or not entity_fqn:
            errors.append(f"第{index}条: entityType/entityFqn 必填")
            continue
        if event_type == "entityView":
            spec = ENTITY_REGISTRY.get(entity_type)
            if spec is None:
                errors.append(f"第{index}条: 实体类型不支持: {entity_type}")
                continue
            entity = await EntityRepository(spec).get_by_fqn(session, entity_fqn)
            if entity is None:
                errors.append(f"第{index}条: 引用实体不存在: {entity_fqn}")
                continue
        elif entity_type != PAGEVIEW_ENTITY_TYPE:
            errors.append(
                f"第{index}条: pageView 事件 entityType 必须为 {PAGEVIEW_ENTITY_TYPE}"
            )
            continue
        event_ts = _minute_bucket(_parse_ts(item.get("eventTs")) or now)
        rows.append(
            {
                "event_type": event_type,
                "entity_type": entity_type,
                "entity_fqn": entity_fqn,
                "event_ts": event_ts,
            }
        )

    if errors:
        raise AnalyticsValidationError(errors)

    if rows:
        stmt = (
            pg_insert(OmWebAnalyticEvent)
            .values(
                [
                    {
                        "id": str(uuid4()),
                        "tenant_id": tenant_id,
                        "user_id": user_id,
                        **row,
                    }
                    for row in rows
                ]
            )
            .on_conflict_do_nothing(
                constraint="uq_om_web_analytic_event_minute_bucket"
            )
        )
        await session.execute(stmt)
    return {"accepted": len(rows)}


async def aggregate_daily_events(session: AsyncSession, day: date | None = None) -> dict:
    """每日聚合（默认昨日）：实体浏览 TopN + 日活/pageView → om_report_data

    跨租户：临时清空租户上下文，逐租户聚合；单类型失败 log+continue。
    顺带清理超过保留期的原始事件。
    """
    target_day = day or (datetime.now(timezone.utc) - timedelta(days=1)).date()
    start = datetime(target_day.year, target_day.month, target_day.day, tzinfo=timezone.utc)
    end = start + timedelta(days=1)

    previous_tenant = TenantContext.get_tenant_id()
    TenantContext.set_tenant_id(None)
    try:
        tenant_ids = (
            await session.execute(
                select(OmWebAnalyticEvent.tenant_id)
                .where(
                    OmWebAnalyticEvent.event_ts >= start,
                    OmWebAnalyticEvent.event_ts < end,
                )
                .distinct()
            )
        ).scalars().all()
        for tenant_id in tenant_ids:
            await _aggregate_tenant(session, tenant_id, start, end, target_day)
        await _cleanup_expired_events(session)
        return {"day": target_day.isoformat(), "tenants": len(tenant_ids)}
    finally:
        TenantContext.set_tenant_id(previous_tenant)


async def _aggregate_tenant(
    session: AsyncSession, tenant_id: str, start: datetime, end: datetime, day: date
) -> None:
    scope = [
        OmWebAnalyticEvent.tenant_id == tenant_id,
        OmWebAnalyticEvent.event_ts >= start,
        OmWebAnalyticEvent.event_ts < end,
    ]
    try:
        rows = (
            await session.execute(
                select(
                    OmWebAnalyticEvent.entity_type,
                    OmWebAnalyticEvent.entity_fqn,
                    func.count(distinct(OmWebAnalyticEvent.event_ts)).label("views"),
                )
                .where(*scope, OmWebAnalyticEvent.event_type == "entityView")
                .group_by(OmWebAnalyticEvent.entity_type, OmWebAnalyticEvent.entity_fqn)
                .order_by(func.count(distinct(OmWebAnalyticEvent.event_ts)).desc())
                .limit(TOP_N)
            )
        ).all()
        items = [
            {"entityType": entity_type, "entityFqn": fqn, "viewCount": int(views)}
            for entity_type, fqn, views in rows
        ]
        await _upsert_report(
            session,
            tenant_id,
            REPORT_TYPE_ENTITY_VIEW,
            day,
            {
                "items": items,
                "totalEvents": sum(item["viewCount"] for item in items),
            },
        )
    except Exception as error:  # noqa: BLE001 单类型失败不阻塞另一类型
        _logger.warning(f"实体浏览 TopN 聚合失败 tenant={tenant_id}: {error}")

    try:
        activity = (
            await session.execute(
                select(
                    func.count(distinct(OmWebAnalyticEvent.user_id)),
                    func.count(
                        distinct(
                            case(
                                (
                                    OmWebAnalyticEvent.event_type == "pageView",
                                    OmWebAnalyticEvent.event_ts,
                                )
                            )
                        )
                    ),
                ).where(*scope)
            )
        ).one()
        await _upsert_report(
            session,
            tenant_id,
            REPORT_TYPE_USER_ACTIVITY,
            day,
            {
                "activeUsers": int(activity[0]),
                "pageViews": int(activity[1]),
            },
        )
    except Exception as error:  # noqa: BLE001
        _logger.warning(f"日活/pageView 聚合失败 tenant={tenant_id}: {error}")


async def _upsert_report(
    session: AsyncSession,
    tenant_id: str,
    report_type: str,
    day: date,
    data: dict,
) -> None:
    stmt = (
        pg_insert(OmReportData)
        .values(
            id=str(uuid4()),
            tenant_id=tenant_id,
            report_data_type=report_type,
            data_date=day,
            data=data,
        )
        .on_conflict_do_update(
            constraint="uq_om_report_data_date",
            set_={"data": data, "updated_at": func.now()},
        )
    )
    await session.execute(stmt)


async def _cleanup_expired_events(session: AsyncSession) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(days=EVENT_RETENTION_DAYS)
    await session.execute(
        delete(OmWebAnalyticEvent).where(OmWebAnalyticEvent.event_ts < cutoff)
    )


async def get_daily_report(
    session: AsyncSession, report_type: str, day: date
) -> dict:
    """按日查询（租户隔离）：未聚合日期空 200（data=None）"""
    row = (
        await session.execute(
            select(OmReportData).where(
                OmReportData.report_data_type == report_type,
                OmReportData.data_date == day,
            )
        )
    ).scalars().first()
    return {
        "reportDataType": report_type,
        "date": day.isoformat(),
        "data": row.data if row else None,
    }


async def list_reports(
    session: AsyncSession, report_type: str, *, limit: int = 30, offset: int = 0
) -> dict:
    """列表分页（租户隔离），data_date 降序"""
    scope = OmReportData.report_data_type == report_type
    total = int(
        (
            await session.execute(select(func.count(OmReportData.id)).where(scope))
        ).scalar_one()
    )
    rows = (
        await session.execute(
            select(OmReportData)
            .where(scope)
            .order_by(OmReportData.data_date.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return {
        "data": [
            {"date": row.data_date.isoformat(), "data": row.data} for row in rows
        ],
        "total": total,
        "paging": build_paging(offset=offset, limit=limit, total=total),
    }
