"""术语关系类型注册表控制器（C14 · OM 对等补齐，design D2/端点契约）

GET/POST/DELETE /glossaryTermRelationTypes（camelCase 裸体契约，
glossaryTerm_controller 同例）。挂载：module.py 头部域路由
（顶级单段路径，先于工厂贪婪路由铁律）。
权限：读 ontology:relation-type:read；建 ontology:relation-type:write；
删 ontology:relation-type:delete。
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.glossary.term_relation_type import RelationTypeCreate
from ontology.services.glossary.term_relation_type_service import (
    relation_type_to_dict,
    term_relation_type_service,
)

router = APIRouter()

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityConflictError: 409,
    EntityValidationError: 400,
}


async def _run(action):
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/glossaryTermRelationTypes")
async def list_relation_types(
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:relation-type:read")),
):
    return {"data": await term_relation_type_service.list_types(session)}


@router.post("/glossaryTermRelationTypes", status_code=201)
async def create_relation_type(
    body: RelationTypeCreate,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:relation-type:write")),
):
    row = await _run(
        lambda: term_relation_type_service.create_type(
            session,
            code=body.code,
            display_name=body.displayName,
            description=body.description,
            inverse=body.inverse,
            rdf_predicate=body.rdfPredicate,
            characteristics=body.characteristics,
        )
    )
    return relation_type_to_dict(row)


@router.delete("/glossaryTermRelationTypes/{code}", status_code=204)
async def delete_relation_type(
    code: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:relation-type:delete")),
):
    await _run(lambda: term_relation_type_service.delete_type(session, code))
    return Response(status_code=204)
