"""OpenLineage 入口端点（三期 5.1-5.2）"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.response import ApiResponse
from framework.database.core.engine import get_session as get_standalone_session
from framework.database.dependencies import get_db_session
from ontology.services.lineage import openlineage_service as ols

router = APIRouter()


@router.post("/openlineage/lineage")
async def ingest_lineage_event(
    body: dict,
    session: AsyncSession = Depends(get_db_session),
):
    """接收 OpenLineage 运行事件并转写血缘边（复用既有写入通道）"""
    if not isinstance(body, dict) or not body:
        raise HTTPException(status_code=400, detail="事件体必须为非空 JSON 对象")
    try:
        result = await ols.ingest_openlineage_event(session, body)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    await session.commit()
    return ApiResponse.success(data=result)


@router.post("/lineage/batch")
async def ingest_lineage_batch(body: dict | list):
    """批量接收 OpenLineage 事件：逐事件独立事务 + 逐条结果报告"""
    events = body if isinstance(body, list) else (body or {}).get("events")
    if not isinstance(events, list) or not events:
        raise HTTPException(status_code=400, detail="body 必须为事件数组或含 events 数组")
    result = await ols.ingest_openlineage_batch(get_standalone_session, events)
    return ApiResponse.success(data=result)
