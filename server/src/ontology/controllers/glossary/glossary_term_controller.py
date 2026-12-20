"""glossaryTerm 领域特有端点（批量创建/按 id 批量查/状态流转/父变更）"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from iam.dependencies import require_permission
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.controllers.entity.entity_controller_factory import _ERROR_STATUS, _run
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.glossary.glossary_service import TermStatusError, glossary_term_service
from ontology.services.glossary.term_relation_service import (
    InvalidRelationError,
    term_relation_service,
)

router = APIRouter()

# 领域错误 -> 400（补入工厂错误映射，幂等）
_ERROR_STATUS.setdefault(TermStatusError, 400)
_ERROR_STATUS.setdefault(InvalidRelationError, 400)


@router.post("/createMany", status_code=201, response_class=ORJSONResponse)
async def create_terms_bulk(
    body: list[dict] = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:term:write")),
):
    entities = await _run(lambda: glossary_term_service.create_many(session, body))
    return [entity_to_om_dict(entity) for entity in entities]


@router.post("/byIds", response_class=ORJSONResponse)
async def get_terms_by_ids(
    body: list[str] = Body(...),
    fields: str | None = Query(None),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:term:read")),
):
    expanded = {f.strip() for f in fields.split(",") if f.strip()} if fields else None
    entities = await _run(lambda: glossary_term_service.get_by_ids(session, body))
    return {"data": [entity_to_om_dict(entity, fields=expanded) for entity in entities]}


@router.patch("/{entity_id}/status", response_class=ORJSONResponse)
async def change_term_status(
    entity_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:term:write")),
):
    status = body.get("status")
    if not status:
        raise HTTPException(status_code=400, detail="status 为必填字段")
    entity = await _run(
        lambda: glossary_term_service.change_status(session, entity_id, status)
    )
    return entity_to_om_dict(entity)


@router.put("/{entity_id}/parent", response_class=ORJSONResponse)
async def set_term_parent(
    entity_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:term:write")),
):
    parent_fqn = body.get("fullyQualifiedName") or body.get("parent")
    if not parent_fqn:
        raise HTTPException(status_code=400, detail="fullyQualifiedName 为必填字段")
    entity = await _run(
        lambda: glossary_term_service.set_parent(session, entity_id, parent_fqn)
    )
    return entity_to_om_dict(entity)


@router.get("/relationTypes/usage", response_class=ORJSONResponse)
async def relation_type_usage(
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:term:read")),
):
    return {"data": await term_relation_service.relation_type_usage(session)}


@router.get("/{entity_id}/relatedTerms", response_class=ORJSONResponse)
async def list_related_terms(
    entity_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:term:read")),
):
    return {"data": await term_relation_service.list_relations(session, entity_id)}


@router.post("/{entity_id}/relatedTerms", status_code=201, response_class=ORJSONResponse)
async def add_related_term(
    entity_id: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:term:write")),
):
    relation_type = body.get("relationType")
    target_id = body.get("termId")
    if not relation_type or not target_id:
        raise HTTPException(status_code=400, detail="termId 与 relationType 为必填字段")
    edge = await _run(
        lambda: term_relation_service.add_relation(
            session, entity_id, target_id, relation_type
        )
    )
    return {
        "fromId": edge.from_id,
        "toId": edge.to_id,
        "relationType": edge.edge_json.get("relationType"),
    }


@router.delete("/{entity_id}/relatedTerms/{target_id}", response_class=ORJSONResponse)
async def remove_related_term(
    entity_id: str,
    target_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:term:write")),
):
    await _run(lambda: term_relation_service.remove_relation(session, entity_id, target_id))
    return {"deleted": True}
