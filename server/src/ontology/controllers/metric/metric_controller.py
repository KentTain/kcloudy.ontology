"""metric 扩展端点（自定义单位管理，design.md D7）

挂载铁律：本路由必须先于 metric 工厂路由挂载——否则 GET /metrics/customUnits
会被工厂单段路由 `GET /{entity_id}` 吞掉。
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.paging import build_paging
from ontology.common.exceptions import EntityNotFoundError
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.entities import METRIC_SPEC
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.metric.custom_unit_service import custom_unit_service
from ontology.services.metric.metric_asset_service import metric_asset_service
from ontology.services.metric.metric_observability_service import (
    metric_observability_service,
)

router = APIRouter()


@router.get("/customUnits", response_class=ORJSONResponse)
async def list_custom_units(
    session: AsyncSession = Depends(get_db_session),
):
    units = await custom_unit_service.list_units(session)
    return {"data": [custom_unit_service.to_dict(unit) for unit in units]}


@router.post("/customUnits", status_code=201, response_class=ORJSONResponse)
async def create_custom_unit(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    if not (body.get("name") or "").strip():
        raise HTTPException(status_code=400, detail="name 为必填字段")
    unit = await _run(lambda: custom_unit_service.create_unit(session, body))
    return custom_unit_service.to_dict(unit)


# ---------------------------------------------------------------------------
# OM 指标资产面（appliedTo 边族，MetricResource 2.0.7 对齐）
# 次序铁律同上：本路由先于 metric 工厂挂载，/{metric_id}/assets 与
# /{metric_fqn}/assets/add|remove 不被工厂单段路由吞掉
# ---------------------------------------------------------------------------


async def _require_metric(session: AsyncSession, metric_ref: str):
    metric = await EntityRepository(METRIC_SPEC).get_by_id(session, metric_ref)
    if metric is None:
        raise EntityNotFoundError(f"metric 不存在: {metric_ref}")
    return metric


@router.get("/{metric_id}/assets", response_class=ORJSONResponse)
async def list_metric_assets(
    metric_id: str,
    limit: int = Query(20, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None, description="资产名/展示名/FQN 不区分大小写包含匹配"),
    entityType: str | None = Query(None, description="按资产实体类型过滤"),
    direction: str | None = Query(None, description="按血缘方向过滤: upstream/downstream/unrelated"),
    session: AsyncSession = Depends(get_db_session),
):
    """OM GET /metrics/{id}/assets 对齐：资产列表带 lineage 方向标注与 affectsHealth"""
    async def _action():
        metric = await _require_metric(session, metric_id)
        items, total = await metric_asset_service.list_assets(
            session,
            metric,
            entity_type=entityType,
            direction=direction,
            q=q,
            limit=limit,
            offset=offset,
        )
        return {"assets": items, "paging": build_paging(offset=offset, limit=limit, total=total)}

    return await _run(_action)


@router.put("/{metric_fqn}/assets/add", response_class=ORJSONResponse)
async def add_metric_assets(
    metric_fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """OM PUT /metrics/{name}/assets/add 对齐：批量幂等挂接资产"""
    return await _run(
        lambda: metric_asset_service.bulk_add_assets(session, metric_fqn, body.get("assets") or [])
    )


@router.put("/{metric_fqn}/assets/remove", response_class=ORJSONResponse)
async def remove_metric_assets(
    metric_fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    """OM PUT /metrics/{name}/assets/remove 对齐：批量摘除资产"""
    return await _run(
        lambda: metric_asset_service.bulk_remove_assets(session, metric_fqn, body.get("assets") or [])
    )


@router.get("/byAsset/{asset_collection}/{asset_ref:path}", response_class=ORJSONResponse)
async def list_asset_metrics(
    asset_collection: str,
    asset_ref: str,
    session: AsyncSession = Depends(get_db_session),
):
    """资产→指标反查（OM AIContextFinder findFrom APPLIED_TO 语义，本项目只读面）

    OM 公开面无对应 REST 端点（资产侧知识归集走 AI 上下文族），本项目为
    资产详情指标区块提供轻量只读反查，契约形状随指标族。
    """
    return await _run(
        lambda: metric_asset_service.list_metrics_for_asset(
            session, asset_collection, asset_ref
        )
    )


@router.get("/{metric_id}/observability", response_class=ORJSONResponse)
async def get_metric_observability(
    metric_id: str,
    session: AsyncSession = Depends(get_db_session),
):
    """OM GET /metrics/{id}/observability 对齐：上游 Table 质量测试健康度 rollup

    挂接边数超上限（1000）时 400；无上游或无终态结果返回对应 reasonCode 与
    Unknown 健康带。
    """
    async def _action():
        metric = await _require_metric(session, metric_id)
        return await metric_observability_service.build(session, metric)

    return await _run(_action)
