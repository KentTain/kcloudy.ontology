"""治理数据面端点（tasks 3.6/4.1/4.2/4.3）

query 使用统计（usageOf 边 + users/usedBy payload 引用列表）、dataProduct
ports/assets（portOf/assetOf 边，OM Bulk 语义）、术语资产列表、变更事件
分页轮询（与 SSE 同源）。

挂载次序约束：先于 glossaryTerms/dataProducts 实体工厂路由注册
（贪婪 /name/{fqn:path} 会吞子路径，如 /dataProducts/name/{fqn}/inputPorts/add、
/glossaryTerms/name/{fqn}/assets）。
"""

from fastapi import APIRouter, Body, Depends, Query, Request
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.common.paging import build_paging
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.entities import ASSET_V2_SPECS, DATA_PRODUCT_SPEC, GLOSSARY_TERM_SPEC
from ontology.registry import get_entity_spec
from ontology.services.entity.data_plane_service import data_plane_service
from ontology.services.domain.domain_service import domain_service
from ontology.services.entity.entity_edge_service import DIRECTION_IN, DIRECTION_OUT
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.entity.events_sse_service import read_entity_events

router = APIRouter()


@router.get("/glossaryTerms/assetCounts", response_class=ORJSONResponse)
async def glossary_term_asset_counts(
    session: AsyncSession = Depends(get_db_session),
    glossaryFqn: str = Query(...),
):
    """Gv5：术语资产计数（本体 G6 页树徽标）——glossaryFqn 前缀内术语的 assetOf 边数

    响应兼容 Alon 消费形态：{counts: {termFqn: n}, data: 同体}。单段子路径
    会被工厂 GET /{entity_id} 吞噬，故挂载于先于工厂的本控制器。
    """
    from sqlalchemy import and_, func, select

    from ontology.models.entity_relation import EntityRelationEdge
    from ontology.services.domain.domain_service import ASSET_EDGE_RELATION

    term_model = GLOSSARY_TERM_SPEC.model
    rows = await session.execute(
        select(term_model.fully_qualified_name, func.count(EntityRelationEdge.id))
        .join(
            EntityRelationEdge,
            and_(
                EntityRelationEdge.to_id == term_model.id,
                EntityRelationEdge.relation == ASSET_EDGE_RELATION,
            ),
        )
        .where(
            term_model.fully_qualified_name.like(f"{glossaryFqn}.%"),
            term_model.deleted.is_(False),
        )
        .group_by(term_model.fully_qualified_name)
    )
    counts = {fqn: int(count) for fqn, count in rows.all()}
    return {"counts": counts, "data": counts}

_query_repo = EntityRepository(ASSET_V2_SPECS["query"])
_product_repo = EntityRepository(DATA_PRODUCT_SPEC)
_term_repo = EntityRepository(GLOSSARY_TERM_SPEC)

_PORT_FIELDS = ((DIRECTION_IN, "inputPorts"), (DIRECTION_OUT, "outputPorts"))


# ------------------------------------------------------------------
# 3.6 query usage（queryUsedIn 走 usageOf 边；users/usedBy 走 payload 引用列表）
# ------------------------------------------------------------------


async def _add_usage(query_id: str, entity_refs: list[dict], session: AsyncSession):
    await data_plane_service.add_query_usage(session, _query_repo, query_id, entity_refs)
    entity = await _query_repo.require_by_id(session, query_id)
    return entity_to_om_dict(entity)


@router.put("/queries/{query_id}/usage", response_class=ORJSONResponse)
async def add_query_usage(
    query_id: str,
    entity_refs: list[dict] = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(lambda: _add_usage(query_id, entity_refs, session))


@router.delete("/queries/{query_id}/usage", response_class=ORJSONResponse)
async def remove_query_usage(
    query_id: str,
    entity_refs: list[dict] = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    async def _remove():
        await data_plane_service.remove_query_usage(
            session, _query_repo, query_id, entity_refs
        )
        entity = await _query_repo.require_by_id(session, query_id)
        return entity_to_om_dict(entity)

    return await _run(_remove)


def _register_query_reference_routes(field: str) -> None:
    async def _add(query_id: str, values: list[str], session: AsyncSession) -> dict:
        merged = await data_plane_service.add_query_users(
            session, _query_repo, query_id, field, values
        )
        entity = await _query_repo.require_by_id(session, query_id)
        result = entity_to_om_dict(entity)
        result[field] = merged
        return result

    @router.put(f"/queries/{{query_id}}/{field}", response_class=ORJSONResponse)
    async def add_query_references(
        query_id: str,
        values: list[str] = Body(...),
        session: AsyncSession = Depends(get_db_session),
    ):
        return await _run(lambda: _add(query_id, values, session))


_register_query_reference_routes("users")
_register_query_reference_routes("usedBy")


# ------------------------------------------------------------------
# 3.7 queryCostRecord（vendor publish_query_cost 写面，响应不解析）
# ------------------------------------------------------------------


@router.post("/queryCostRecord", response_class=ORJSONResponse)
async def publish_query_cost_record(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: data_plane_service.put_query_cost_record(session, _query_repo, body)
    )


# ------------------------------------------------------------------
# 4.1 dataProduct ports（portOf 边，方向语义：in=inputPorts / out=outputPorts）
# ------------------------------------------------------------------


async def _resolve_product(session: AsyncSession, key: str):
    entity = await _product_repo.get_by_fqn(session, key)
    if entity is None:
        entity = await _product_repo.get_by_id(session, key)
    if entity is None:
        raise EntityNotFoundError(f"dataProduct 不存在: {key}")
    return entity


async def _apply_ports(
    session: AsyncSession,
    product_key: str,
    direction: str,
    remove: bool,
    entity_refs: list[dict],
) -> dict:
    product = await _resolve_product(session, product_key)
    if remove:
        await data_plane_service.remove_product_ports(
            session, _product_repo, product.id, direction, entity_refs
        )
    else:
        await data_plane_service.add_product_ports(
            session, _product_repo, product.id, direction, entity_refs
        )
    entity = await _product_repo.require_by_id(session, product.id)
    result = entity_to_om_dict(entity)
    result["inputPorts"] = await data_plane_service.list_product_ports(
        session, _product_repo, product.id, DIRECTION_IN
    )
    result["outputPorts"] = await data_plane_service.list_product_ports(
        session, _product_repo, product.id, DIRECTION_OUT
    )
    return result


def _extract_port_refs(body: list[dict] | dict) -> list[dict]:
    """兼容裸数组 list[dict] 与 OM BulkAssets 信封 {"assets": [...]}"""
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        assets = body.get("assets")
        if isinstance(assets, list):
            return assets
    return []


async def _enrich_port_refs(session: AsyncSession, refs: list[dict]) -> list[dict]:
    """把端口浅引用 {id, type} 补全为实体摘要（name/fullyQualifiedName/owners/domains/tags）"""
    enriched: list[dict] = []
    for ref in refs:
        entity_id = ref.get("id")
        entity_type = ref.get("type")
        if not entity_id or not entity_type:
            enriched.append(ref)
            continue
        try:
            spec = get_entity_spec(entity_type)
            entity = await EntityRepository(spec).get_by_id(session, entity_id)
        except Exception:
            entity = None
        if entity is None:
            enriched.append(ref)
            continue
        item = entity_to_om_dict(entity)
        item["entityType"] = entity_type
        item["type"] = entity_type
        enriched.append(item)
    return enriched


@router.get("/dataProducts/name/{fqn:path}/inputPorts", response_class=ORJSONResponse)
@router.get("/dataProducts/name/{fqn:path}/outputPorts", response_class=ORJSONResponse)
async def list_product_ports_by_name(
    request: Request,
    fqn: str,
    session: AsyncSession = Depends(get_db_session),
    fields: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """S10（批6）：端口读（Alon getDataProductInput/OutputPorts 消费面）

    方向按路径末段判定；响应 {data, paging}（Alon 兼容数组或分页形态）。
    """
    direction = (
        DIRECTION_OUT if request.url.path.rstrip("/").endswith("outputPorts") else DIRECTION_IN
    )
    product = await _resolve_product(session, fqn)
    items = await data_plane_service.list_product_ports(
        session, _product_repo, product.id, direction
    )
    total = len(items)
    page_items = await _enrich_port_refs(session, items[offset : offset + limit])
    return {
        "data": page_items,
        "paging": build_paging(offset=offset, limit=limit, total=total),
    }


def _register_id_port_routes() -> None:
    for direction, port_field in _PORT_FIELDS:
        for kind, remove in (("add", False), ("remove", True)):

            async def port_op(
                name: str,
                body: list[dict] | dict = Body(...),
                session: AsyncSession = Depends(get_db_session),
                _direction: str = direction,
                _remove: bool = remove,
            ) -> dict:
                refs = _extract_port_refs(body)
                return await _run(
                    lambda: _apply_ports(session, name, _direction, _remove, refs)
                )

            router.add_api_route(
                f"/dataProducts/{{name}}/{port_field}/{kind}",
                port_op,
                methods=["PUT"],
                response_class=ORJSONResponse,
            )


def _register_fqn_port_routes() -> None:
    for direction, port_field in _PORT_FIELDS:
        for kind, remove in (("add", False), ("remove", True)):

            async def port_op(
                fqn: str,
                body: list[dict] | dict = Body(...),
                session: AsyncSession = Depends(get_db_session),
                _direction: str = direction,
                _remove: bool = remove,
            ) -> dict:
                refs = _extract_port_refs(body)
                return await _run(
                    lambda: _apply_ports(session, fqn, _direction, _remove, refs)
                )

            router.add_api_route(
                f"/dataProducts/name/{{fqn:path}}/{port_field}/{kind}",
                port_op,
                methods=["PUT"],
                response_class=ORJSONResponse,
            )


_register_id_port_routes()
_register_fqn_port_routes()


# ------------------------------------------------------------------
# 4.1 dataProduct assets（assetOf 边，BulkAssets 语义：失败引用入 failedRequest）
# ------------------------------------------------------------------


async def _resolve_asset_ref(session: AsyncSession, ref: dict) -> tuple[str, str, object]:
    """把 {id, type, fullyQualifiedName?} 引用解析为 (collection_path, fqn, entity)"""
    entity_type = ref.get("type")
    if not entity_type:
        raise EntityNotFoundError("资产引用需包含 type")
    spec = get_entity_spec(entity_type)
    repository = EntityRepository(spec)
    entity = None
    if ref.get("id"):
        entity = await repository.get_by_id(session, ref["id"])
    if entity is None and ref.get("fullyQualifiedName"):
        entity = await repository.get_by_fqn(session, ref["fullyQualifiedName"])
    if entity is None:
        raise EntityNotFoundError(f"资产不存在: {ref.get('id') or ref.get('fullyQualifiedName')}")
    return spec.collection_path, entity.fully_qualified_name, entity


async def _apply_assets(
    session: AsyncSession, product_key: str, refs: list[dict], remove: bool
) -> dict:
    product = await _resolve_product(session, product_key)
    results: list[dict] = []
    failed: list[dict] = []
    for ref in refs:
        try:
            collection, entity_fqn, entity = await _resolve_asset_ref(session, ref)
        except EntityNotFoundError:
            failed.append(ref)
            continue
        if remove:
            await domain_service.remove_asset(
                session, collection, entity_fqn, "dataProduct", product.fully_qualified_name
            )
        else:
            await domain_service.add_asset(
                session, collection, entity_fqn, "dataProduct", product.fully_qualified_name
            )
        results.append(
            {
                "id": entity.id,
                "type": ref.get("type"),
                "fullyQualifiedName": entity_fqn,
            }
        )
    return {"successRequest": results, "failedRequest": failed}


@router.put("/dataProducts/{name}/assets/add", response_class=ORJSONResponse)
async def add_product_assets(
    name: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(lambda: _apply_assets(session, name, body.get("assets") or [], False))


@router.put("/dataProducts/{name}/assets/remove", response_class=ORJSONResponse)
async def remove_product_assets(
    name: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(lambda: _apply_assets(session, name, body.get("assets") or [], True))


# ------------------------------------------------------------------
# 4.2 术语资产列表
# ------------------------------------------------------------------


async def _list_term_assets(
    key: str, entity_type: str | None, limit: int, offset: int, session: AsyncSession
):
    items, total = await _run(
        lambda: data_plane_service.term_assets(
            session,
            _term_repo,
            key,
            entity_type_filter=entity_type,
            limit=limit,
            offset=offset,
        )
    )
    return {"data": items, "paging": build_paging(offset=offset, limit=limit, total=total)}


@router.get("/glossaryTerms/name/{fqn:path}/assets", response_class=ORJSONResponse)
async def list_term_assets_by_name(
    fqn: str,
    entity_type: str | None = Query(None, alias="entityType"),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    return await _list_term_assets(fqn, entity_type, limit, offset, session)


@router.get("/glossaryTerms/{term_id}/assets", response_class=ORJSONResponse)
async def list_term_assets(
    term_id: str,
    entity_type: str | None = Query(None, alias="entityType"),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    return await _list_term_assets(term_id, entity_type, limit, offset, session)


# ------------------------------------------------------------------
# 4.3 变更事件分页轮询（与 SSE 同源）
# ------------------------------------------------------------------


@router.get("/events", response_class=ORJSONResponse)
async def list_change_events(
    limit: int = Query(10, ge=1, le=1000),
    after: str | None = Query(None),
    before: str | None = Query(None),
    entity_type: str | None = Query(None, alias="entityType"),
    event_type: str | None = Query(None, alias="eventType"),
    session: AsyncSession = Depends(get_db_session),
):
    del session  # 事件源为 Redis Stream，无 DB 读取
    events = await read_entity_events(
        limit=limit,
        after=after,
        before=before,
        entity_type_filter=entity_type,
        change_type_filter=event_type,
        tenant_id=TenantContext.get_tenant_id(),
    )
    return {"data": events}
