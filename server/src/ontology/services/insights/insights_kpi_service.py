"""KPI 与洞察图表域服务（三期 3.1-3.4，design D3）

- 每日快照：insights overview 聚合 → om_report_data（tenant+type+date 幂等覆盖）
- DataInsightChart aggregate：按图表定义的维度/度量在快照序列上聚合（越界日期裁剪）
- KPI 周期评估：对比最新快照产出 om_kpi_result（produced_at 新鲜度时间戳）
- SystemChart：系统指标直读 + SSE 流（内存循环推帧，租户数据由调用侧会话保证）
"""

from datetime import UTC, date as date_type, datetime, timedelta

from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.entities import ASSET_SPECS, INSIGHT_CHART_SPEC, KPI_SPEC
from ontology.models.insights import OmKpiResult, OmReportData
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.insights.insights_service import insights_service

_logger = logger.bind(name=__name__)

ASSET_OVERVIEW_REPORT_TYPE = "asset_overview"

# 系统图表静态定义（数值运行时直读）
SYSTEM_CHARTS = {
    "totalAssets": {"displayName": "资产总量", "unit": "个"},
    "glossaryTerms": {"displayName": "术语总量", "unit": "个"},
    "eventSubscriptions": {"displayName": "事件订阅数", "unit": "个"},
    "ingestionPipelines": {"displayName": "摄取管线数", "unit": "条"},
}


def _now() -> datetime:
    return datetime.now(UTC)


async def run_daily_snapshot(session: AsyncSession, data_date: date_type | None = None) -> dict:
    """资产统计快照：幂等按 (tenant, type, date) 覆盖写 om_report_data

    调度器上下文无租户（自动租户过滤不生效）：有租户上下文（web 手动触发）按当前
    租户出单份快照；无租户上下文按资产实体表的租户分布逐租户出快照，结果行显式
    归属租户，否则 om_report_data 触发 tenant_id 非空约束。
    """
    from framework.tenant.context import TenantContext

    snapshot_date = data_date or datetime.now(UTC).date()
    tenant_id = TenantContext.get_tenant_id()
    if tenant_id:
        return await _snapshot_for_tenant(session, tenant_id, snapshot_date)

    tenant_ids: set[str] = set(await _snapshot_tenant_ids(session))

    total_assets = 0
    for scoped_tenant in sorted(tenant_ids):
        result = await _snapshot_for_tenant(session, scoped_tenant, snapshot_date)
        total_assets += result["totalAssets"]
    return {
        "date": snapshot_date.isoformat(),
        "tenantCount": len(tenant_ids),
        "totalAssets": total_assets,
    }


async def _snapshot_tenant_ids(session: AsyncSession) -> set[str]:
    """快照租户清单：资产实体表按租户去重（排除无租户归属——与 KPI 评估跳过口径一致）"""
    tenant_ids: set[str] = set()
    for spec in ASSET_SPECS.values():
        rows = await session.execute(
            select(spec.model.tenant_id)
            .where(spec.model.deleted.is_(False), spec.model.tenant_id.isnot(None))
            .distinct()
        )
        tenant_ids.update(row[0] for row in rows)
    return tenant_ids


async def _snapshot_for_tenant(
    session: AsyncSession, tenant_id: str, snapshot_date: date_type
) -> dict:
    """单租户快照：幂等按 (tenant, type, date) 覆盖，无行则插入（tenant_id 显式归属）"""
    overview = await insights_service.overview(session, tenant_id=tenant_id)
    existing = (
        await session.execute(
            select(OmReportData).where(
                OmReportData.tenant_id == tenant_id,
                OmReportData.report_data_type == ASSET_OVERVIEW_REPORT_TYPE,
                OmReportData.data_date == snapshot_date,
            )
        )
    ).scalars().first()
    if existing is not None:
        existing.data = overview
        row = existing
    else:
        row = OmReportData(
            tenant_id=tenant_id,
            report_data_type=ASSET_OVERVIEW_REPORT_TYPE,
            data_date=snapshot_date,
            data=overview,
        )
        session.add(row)
    await session.flush()
    return {"date": snapshot_date.isoformat(), "totalAssets": overview["totalAssets"]}


async def get_report_data(
    session: AsyncSession,
    report_data_type: str,
    *,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
    limit: int = 100,
) -> list[dict]:
    query = (
        select(OmReportData)
        .where(OmReportData.report_data_type == report_data_type)
        .order_by(OmReportData.data_date.desc())
    )
    if date_from is not None:
        query = query.where(OmReportData.data_date >= date_from)
    if date_to is not None:
        query = query.where(OmReportData.data_date <= date_to)
    rows = (await session.execute(query.limit(limit))).scalars().all()
    return [
        {
            "date": row.data_date.isoformat(),
            "reportDataType": row.report_data_type,
            "data": row.data,
        }
        for row in rows
    ]


async def delete_report_data(
    session: AsyncSession, report_data_type: str, data_date: date_type
) -> bool:
    row = (
        await session.execute(
            select(OmReportData).where(
                OmReportData.report_data_type == report_data_type,
                OmReportData.data_date == data_date,
            )
        )
    ).scalars().first()
    if row is None:
        return False
    await session.delete(row)
    await session.flush()
    return True


async def chart_aggregate(
    session: AsyncSession,
    chart_payload: dict,
    *,
    date_from: date_type | None = None,
    date_to: date_type | None = None,
) -> dict:
    """即席聚合：按图表维度/度量在快照序列上聚合，越界日期裁剪

    图表 payload 约定：{chartType, sourceType(报表类型，默认 asset_overview),
    dimension(如 assetsByType), measure(如 count)}。
    """
    source_type = chart_payload.get("sourceType") or ASSET_OVERVIEW_REPORT_TYPE
    dimension = chart_payload.get("dimension") or "assetsByType"
    measure = chart_payload.get("measure") or "count"
    rows = await get_report_data(
        session, source_type, date_from=date_from, date_to=date_to, limit=366
    )
    aggregated: dict[str, float] = {}
    for row in sorted(rows, key=lambda item: item["date"]):
        value_map = row["data"].get(dimension)
        if isinstance(value_map, list):
            for entry in value_map:
                name = str(entry.get("name", "unknown"))
                aggregated[name] = aggregated.get(name, 0) + float(entry.get(measure, 0))
        elif isinstance(value_map, (int, float)):
            aggregated[dimension] = aggregated.get(dimension, 0) + float(value_map)
    series = [
        {"name": name, "value": value} for name, value in sorted(aggregated.items())
    ]
    return {
        "chartType": chart_payload.get("chartType") or "bar",
        "dimension": dimension,
        "measure": measure,
        "series": series,
        "window": {
            "from": date_from.isoformat() if date_from else None,
            "to": date_to.isoformat() if date_to else None,
        },
    }


def _read_metric(data: dict, metric: str) -> float:
    """从快照数据读指标：支持顶层标量与 assetsByType 求和"""
    if metric == "assetsByType":
        return float(sum(entry.get("count", 0) for entry in data.get("assetsByType", [])))
    value = data.get(metric)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict) and isinstance(value.get("count"), (int, float)):
        return float(value["count"])
    return 0.0


async def evaluate_kpis(session: AsyncSession) -> list[dict]:
    """KPI 周期评估：最新快照 → 目标值对比 → om_kpi_result（ produced_at）"""
    kpis = await EntityRepository(KPI_SPEC).list_entities(session, limit=1000)
    produced_at = _now()
    results = []
    for kpi in kpis:
        # 调度器上下文无租户（自动租户过滤不生效）：租户取自 KPI 定义本身，
        # 快照查询与结果行均显式按租户隔离，否则 om_kpi_result 触发非空约束
        tenant_id = str(kpi.tenant_id) if kpi.tenant_id else None
        if not tenant_id:
            continue  # 无租户归属的 KPI 定义无法归属结果行，跳过评估
        payload = kpi.payload or {}
        latest = (
            await session.execute(
                select(OmReportData)
                .where(
                    OmReportData.tenant_id == tenant_id,
                    OmReportData.report_data_type == ASSET_OVERVIEW_REPORT_TYPE,
                    OmReportData.data_date <= (produced_at.date() + timedelta(days=1)),
                )
                .order_by(OmReportData.data_date.desc())
                .limit(1)
            )
        ).scalars().first()
        if latest is None:
            continue  # 无快照可评估：KPI 定义不受影响，结果停更由 produced_at 标示
        metric = payload.get("metric") or "totalAssets"
        value = _read_metric(latest.data or {}, metric)
        target = payload.get("targetValue")
        target_value = float(target) if isinstance(target, (int, float)) else None
        direction = payload.get("direction") or "atLeast"
        met = (
            None
            if target_value is None
            else (value >= target_value if direction == "atLeast" else value <= target_value)
        )
        session.add(
            OmKpiResult(
                tenant_id=tenant_id,
                kpi_id=str(kpi.id),
                kpi_fqn=kpi.fully_qualified_name,
                evaluated_at=datetime.combine(latest.data_date, datetime.min.time(), tzinfo=UTC),
                value=value,
                target_value=target_value,
                met_target=met,
                produced_at=produced_at,
                detail={"metric": metric, "snapshotDate": latest.data_date.isoformat()},
            )
        )
        results.append({"kpiId": str(kpi.id), "value": value, "metTarget": met})
    await session.flush()
    return results


async def list_kpi_results(
    session: AsyncSession, kpi_id: str, *, limit: int = 50
) -> list[dict]:
    rows = (
        await session.execute(
            select(OmKpiResult)
            .where(OmKpiResult.kpi_id == kpi_id)
            .order_by(OmKpiResult.produced_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [_kpi_result_to_dict(row) for row in rows]


async def latest_kpi_result(session: AsyncSession, kpi_id: str) -> dict | None:
    row = (
        await session.execute(
            select(OmKpiResult)
            .where(OmKpiResult.kpi_id == kpi_id)
            .order_by(OmKpiResult.produced_at.desc())
            .limit(1)
        )
    ).scalars().first()
    return _kpi_result_to_dict(row) if row else None


def _kpi_result_to_dict(row: OmKpiResult) -> dict:
    return {
        "kpiId": str(row.kpi_id),
        "kpiFQN": row.kpi_fqn,
        "evaluatedAt": row.evaluated_at.isoformat() if row.evaluated_at else None,
        "value": float(row.value),
        "targetValue": float(row.target_value) if row.target_value is not None else None,
        "metTarget": row.met_target,
        "producedAt": row.produced_at.isoformat() if row.produced_at else None,
        "detail": row.detail,
    }


# —— SystemChart（系统指标直读 + SSE） ——


async def system_chart_data(session: AsyncSession, name: str) -> dict:
    if name not in SYSTEM_CHARTS:
        return {}
    if name == "totalAssets":
        value = (await insights_service.overview(session))["totalAssets"]
    elif name == "glossaryTerms":
        from ontology.models.glossary import GlossaryTermEntity
        from sqlalchemy import func

        value = int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(GlossaryTermEntity)
                    .where(GlossaryTermEntity.deleted.is_(False))
                )
            ).scalar_one()
        )
    else:
        from framework.entity.registry import ENTITY_REGISTRY


        spec = ENTITY_REGISTRY.get(
            "ingestionPipeline" if name == "ingestionPipelines" else name
        )
        if spec is None:
            return {}
        value = await EntityRepository(spec).count_entities(session)
    return {
        "name": name,
        "displayName": SYSTEM_CHARTS[name]["displayName"],
        "unit": SYSTEM_CHARTS[name]["unit"],
        "value": value,
        "timestamp": _now().isoformat(),
    }


# OM 数据洞察摘要卡（Alon /dataInsights 消费面）→ 本域聚合映射。
# 口径登记：description/owner 卡返回百分比（ratio*100，前端 formatPercent 直出）；
# tier 卡按 payload.tags 数组含 Tier. 前缀标签计数（OM Tier 即标签语义）。
OM_SUMMARY_CARDS = {
    "TotalDataAssetsSummaryCard",
    "DataAssetsWithDescriptionSummaryCard",
    "DataAssetsWithOwnerSummaryCard",
    "TotalDataAssetsWithTierSummaryCard",
}


async def _count_assets_with_tier(session: AsyncSession) -> int:
    """统计 payload.tags 含 Tier. 前缀标签的数据资产数（逐资产 spec 计数求和）"""
    from sqlalchemy import text

    from framework.tenant.context import TenantContext

    from ontology.entities import ASSET_SPECS

    tier_condition = text(
        "EXISTS (SELECT 1 FROM jsonb_array_elements_text("
        "COALESCE(payload->'tags', '[]'::jsonb)) AS t(t) WHERE t LIKE 'Tier.%')"
    )
    tenant_id = TenantContext.get_tenant_id()
    total = 0
    for spec in ASSET_SPECS.values():
        model = spec.model
        total += int(
            (
                await session.execute(
                    select(func.count(model.id)).where(
                        model.deleted.is_(False),
                        model.tenant_id == tenant_id,
                        tier_condition,
                    )
                )
            ).scalar_one()
        )
    return total


async def summary_card_chart(session: AsyncSession, name: str) -> dict:
    """OM 摘要卡 → OM 图表形状（{results: [{day, count}]}），未知卡名返回空。"""
    if name not in OM_SUMMARY_CARDS:
        return {}
    overview = await insights_service.overview(session)
    if name == "TotalDataAssetsSummaryCard":
        value = overview["totalAssets"]
    elif name == "DataAssetsWithDescriptionSummaryCard":
        value = overview["coverage"]["withDescription"]["ratio"] * 100
    elif name == "DataAssetsWithOwnerSummaryCard":
        value = overview["coverage"]["withOwner"]["ratio"] * 100
    else:  # TotalDataAssetsWithTierSummaryCard
        value = await _count_assets_with_tier(session)
    return {"results": [{"day": int(_now().timestamp() * 1000), "count": value}]}


async def stream_system_chart(name: str, tenant_id: str, *, max_events: int | None = None):
    """SystemChart SSE 流：周期推系统指标帧（id 递增，Last-Event-ID 语义）"""
    import asyncio
    import json

    from framework.database.core.engine import get_session
    from framework.tenant.context import TenantContext

    sequence = 0
    emitted = 0
    while max_events is None or emitted < max_events:
        try:
            async with get_session() as session:
                TenantContext.set_tenant_id(tenant_id)
                data = await system_chart_data(session, name)
        except Exception as error:  # noqa: BLE001 指标读取失败降级为空帧
            _logger.warning(f"SystemChart {name} 读取失败: {error}")
            data = {}
        finally:
            TenantContext.clear()
        if not data:
            yield ": keep-alive\n\n"
            await asyncio.sleep(2)
            continue
        sequence += 1
        yield (
            f"id: {sequence}\nevent: system.chart\ndata: "
            f"{json.dumps(data, ensure_ascii=False)}\n\n"
        )
        emitted += 1
        if max_events is not None and emitted >= max_events:
            return
        await asyncio.sleep(2)


# 供 controller 将 chart payload 聚合走 INSIGHT_CHART_SPEC 解析
async def require_chart(session: AsyncSession, chart_id: str):
    chart = await EntityRepository(INSIGHT_CHART_SPEC).get_by_id(session, chart_id)
    if chart is None:
        from ontology.common.exceptions import EntityNotFoundError

        raise EntityNotFoundError(f"图表不存在: {chart_id}")
    return chart


async def require_kpi(session: AsyncSession, kpi_id: str):
    kpi = await EntityRepository(KPI_SPEC).get_by_id(session, kpi_id)
    if kpi is None:
        from ontology.common.exceptions import EntityNotFoundError

        raise EntityNotFoundError(f"KPI 不存在: {kpi_id}")
    return kpi
