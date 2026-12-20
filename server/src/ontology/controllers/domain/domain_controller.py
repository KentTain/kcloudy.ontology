"""domain/dataProduct 领域特有端点（层级/资产挂载/计数 + OM 资产面）"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.exceptions import EntityNotFoundError
from ontology.common.paging import build_paging, decode_cursor
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.services.domain.domain_service import domain_service

router = APIRouter()


@router.get("/domains/hierarchy", response_class=ORJSONResponse)
async def domain_hierarchy(
    session: AsyncSession = Depends(get_db_session),
    directChildrenOf: str | None = Query(None),
    q: str | None = Query(None),
    limit: int = Query(1000, ge=1, le=1000),
):
    """Gv4：directChildrenOf 定向子域 / q 名称过滤（Alon 数据市场树懒加载）"""
    data = await domain_service.hierarchy(session)
    if directChildrenOf:

        def find(nodes: list[dict]) -> list[dict] | None:
            for node in nodes:
                if node.get("fullyQualifiedName") == directChildrenOf:
                    return node.get("children") or []
                found = find(node.get("children") or [])
                if found is not None:
                    return found
            return None

        data = find(data) or []
    if q:
        data = [node for node in data if q.lower() in str(node.get("name", "")).lower()]
    return {"data": data[:limit]}


# ------------------------------------------------------------------
# OM 资产面对齐（GET /{id}/assets 与 /name/{fqn}/assets 分页 + PUT add/remove）
# ------------------------------------------------------------------


async def _target_fqn_by_id(session: AsyncSession, target_kind: str, target_id: str) -> str:
    row = await domain_service.repository.get_by_id(session, target_id)
    if row is None:
        raise EntityNotFoundError(f"{target_kind} 不存在: {target_id}")
    return row.fully_qualified_name


async def _list_target_assets(
    session: AsyncSession, target_kind: str, target_fqn: str, entity_type, limit, offset
):
    items, total = await domain_service.list_assets(
        session,
        target_kind,
        target_fqn,
        entity_type=entity_type,
        limit=limit,
        offset=offset,
    )
    return {"assets": items, "paging": build_paging(offset=offset, limit=limit, total=total)}


@router.get("/domains/name/{fqn:path}/assets", response_class=ORJSONResponse)
async def list_domain_assets_by_name(
    fqn: str,
    entity_type: str | None = Query(None, alias="entityType"),
    limit: int = Query(10, ge=1, le=1000),
    after: str | None = Query(None),
    before: str | None = Query(None),
    session: AsyncSession = Depends(get_db_session),
):
    offset = decode_cursor(after) if after else (decode_cursor(before) if before else 0)
    return await _run(
        lambda: _list_target_assets(session, "domain", fqn, entity_type, limit, offset)
    )


@router.get("/domains/{domain_id}/assets", response_class=ORJSONResponse)
async def list_domain_assets(
    domain_id: str,
    entity_type: str | None = Query(None, alias="entityType"),
    limit: int = Query(10, ge=1, le=1000),
    after: str | None = Query(None),
    before: str | None = Query(None),
    session: AsyncSession = Depends(get_db_session),
):
    fqn = await _run(lambda: _target_fqn_by_id(session, "domain", domain_id))
    offset = decode_cursor(after) if after else (decode_cursor(before) if before else 0)
    return await _run(
        lambda: _list_target_assets(session, "domain", fqn, entity_type, limit, offset)
    )


@router.put("/domains/name/{fqn:path}/assets/add", response_class=ORJSONResponse)
async def add_domain_assets_bulk(
    fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: domain_service.bulk_add_assets(session, "domain", fqn, body.get("assets") or [])
    )


@router.put("/domains/name/{fqn:path}/assets/remove", response_class=ORJSONResponse)
async def remove_domain_assets_bulk(
    fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: domain_service.bulk_remove_assets(session, "domain", fqn, body.get("assets") or [])
    )


@router.post("/{target_kind}/{target_fqn}/assets", status_code=201, response_class=ORJSONResponse)
async def add_asset(
    target_kind: str,
    target_fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    collection = body.get("collection")
    entity_fqn = body.get("fqn")
    if not collection or not entity_fqn:
        raise HTTPException(status_code=400, detail="collection 与 fqn 为必填字段")
    edge = await _run(
        lambda: domain_service.add_asset(session, collection, entity_fqn, target_kind, target_fqn)
    )
    return {"fromId": edge.from_id, "toId": edge.to_id, "relation": edge.relation}


@router.delete(
    "/{target_kind}/{target_fqn}/assets/{collection}/{entity_fqn}",
    response_class=ORJSONResponse,
)
async def remove_asset(
    target_kind: str,
    target_fqn: str,
    collection: str,
    entity_fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    await _run(
        lambda: domain_service.remove_asset(session, collection, entity_fqn, target_kind, target_fqn)
    )
    return {"deleted": True}


@router.get("/{target_kind}/{target_fqn}/assets/counts", response_class=ORJSONResponse)
async def asset_counts(
    target_kind: str,
    target_fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(lambda: domain_service.asset_counts(session, target_kind, target_fqn))
