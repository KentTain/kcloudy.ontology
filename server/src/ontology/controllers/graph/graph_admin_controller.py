"""图谱管理端点（resync 全量重建，redis 锁互斥；design.md D5）"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.configs import get_settings
from framework.database.dependencies import get_db_session
from framework.lock.factory import get_lock_provider
from framework.tenant.context import TenantContext
from ontology.services.graph.age_graph_service import age_graph_service

router = APIRouter()

RESYNC_LOCK_KEY = "ontology_graph_resync"
RESYNC_LOCK_TTL = 600  # 秒；防重建悬挂


@router.post("/graph/resync", response_class=ORJSONResponse)
async def resync_graph(
    session: AsyncSession = Depends(get_db_session),
):
    """全量重建本租户图谱；并发触发被锁拒绝（409 重建进行中）。

    重建期间查询持续可用：AGE 图短暂缺失时图查询自动回退 SQL 边表。
    """
    tenant_id = TenantContext.get_tenant_id()
    if not tenant_id:
        raise HTTPException(status_code=400, detail="缺少租户上下文")

    settings = get_settings()
    provider = get_lock_provider(settings.lock)
    lock = await provider.acquire(
        f"{RESYNC_LOCK_KEY}:{tenant_id}", RESYNC_LOCK_TTL, timeout=0
    )
    if lock is None:
        raise HTTPException(status_code=409, detail="图谱重建进行中，请稍后再试")
    try:
        result = await age_graph_service.resync(session, tenant_id)
        await session.commit()
        return result
    finally:
        await provider.release(lock)
