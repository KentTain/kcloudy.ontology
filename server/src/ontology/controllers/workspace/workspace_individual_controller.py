"""工作区实例（ABox）控制器（双中心批 C1，fork OntologyResource individuals 子集）

/ontology/applications/{name}/workspace/individuals 六端点 + generate；
读门控 ontology:individual:read、写门控 ontology:individual:write；
router 级 deps.current_application 依赖注入应用上下文。
"""

from fastapi import APIRouter, Depends, HTTPException, Query

from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.workspace.deps import current_application
from ontology.schemas.workspace.individual import (
    IndividualCreate,
    IndividualGenerate,
    IndividualUpdate,
)
from ontology.services.workspace.individual_service import ontology_individual_service

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


async def _run(action):
    """领域异常 → HTTP 状态码（workspace 域 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/ontology/applications/{application_name}/workspace/individuals")
async def list_individuals(
    search: str | None = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:individual:read")),
):
    return await ontology_individual_service.list_individuals(search, limit)


@router.post("/ontology/applications/{application_name}/workspace/individuals")
async def create_individual(
    schema: IndividualCreate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:individual:write")),
):
    return await _run(lambda: ontology_individual_service.create_individual(schema.model_dump(by_alias=True)))


@router.get("/ontology/applications/{application_name}/workspace/individuals/{individual_id}")
async def get_individual(
    individual_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:individual:read")),
):
    return await _run(lambda: ontology_individual_service.get_individual(individual_id))


@router.put("/ontology/applications/{application_name}/workspace/individuals/{individual_id}")
async def update_individual(
    individual_id: str,
    schema: IndividualUpdate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:individual:write")),
):
    return await _run(
        lambda: ontology_individual_service.update_individual(individual_id, schema.model_dump(by_alias=True))
    )


@router.delete("/ontology/applications/{application_name}/workspace/individuals/{individual_id}")
async def delete_individual(
    individual_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:individual:write")),
):
    await _run(lambda: ontology_individual_service.delete_individual(individual_id))
    return {"deleted": individual_id}


@router.post("/ontology/applications/{application_name}/workspace/individuals/generate")
async def generate_individuals(
    schema: IndividualGenerate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:individual:write")),
):
    return await _run(lambda: ontology_individual_service.generate_individuals(schema.model_dump(by_alias=True)))
