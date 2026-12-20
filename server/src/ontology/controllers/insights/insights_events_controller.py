"""洞察聚合与实体变更 SSE 端点"""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import ORJSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.services.entity.events_sse_service import stream_entity_events
from ontology.services.insights.insights_service import insights_service

router = APIRouter()


@router.get("/insights/overview", response_class=ORJSONResponse)
async def insights_overview(session: AsyncSession = Depends(get_db_session)):
    """租户洞察：资产分布与描述/责任人/标签覆盖占比、术语覆盖"""
    from ontology.services.entity.feature_flags import require_flag

    await _run(lambda: require_flag(session, "insights_enabled"))
    return await _run(lambda: insights_service.overview(session))


@router.get("/events/sse")
async def entity_events_sse(
    request: Request,
    type: str | None = Query(None, description="按实体类型过滤"),
    change: str | None = Query(None, description="按变更类型过滤（created/updated/...）"),
):
    """实体变更事件流；断线重连按 Last-Event-ID 续读"""
    from framework.tenant.context import TenantContext

    last_id = request.headers.get("Last-Event-ID", "0")
    generator = stream_entity_events(
        last_id=last_id,
        entity_type_filter=type,
        change_type_filter=change,
        tenant_id=TenantContext.get_tenant_id(),
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
