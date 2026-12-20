"""图查询端点（邻居/路径/子图；AGE 不可用自动回退 SQL）"""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.services.graph.graph_query_service import graph_query_service

router = APIRouter()


@router.get("/graph/neighbors/{entity_id}", response_class=ORJSONResponse)
async def graph_neighbors(
    entity_id: str,
    session: AsyncSession = Depends(get_db_session),
    type: str | None = Query(None, description="按实体类型过滤，如 table/glossaryTerm"),
):
    return await _run(
        lambda: graph_query_service.neighbors(session, entity_id, entity_type_filter=type)
    )


@router.get("/graph/paths", response_class=ORJSONResponse)
async def graph_paths(
    session: AsyncSession = Depends(get_db_session),
    from_id: str = Query(..., alias="from"),
    to_id: str = Query(..., alias="to"),
    max_hops: int = Query(5, ge=1, le=5),
):
    return await _run(
        lambda: graph_query_service.paths(session, from_id, to_id, max_hops=max_hops)
    )


@router.get("/graph/subgraph/{entity_id}", response_class=ORJSONResponse)
async def graph_subgraph(
    entity_id: str,
    session: AsyncSession = Depends(get_db_session),
    depth: int = Query(1, ge=1, le=5),
):
    return await _run(lambda: graph_query_service.subgraph(session, entity_id, depth=depth))
