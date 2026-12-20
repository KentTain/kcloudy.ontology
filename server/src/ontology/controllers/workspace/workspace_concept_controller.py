"""工作区 SKOS 概念控制器（T17）

/workspace/concept-schemes 与 /workspace/concepts 共 11 端点（fork
OntologyResource concepts/concept-schemes 子集，D3 去 applicationId）+
术语导入 import-from-glossary。读门控 ontology:skos:read、写门控
ontology:skos:write；挂载于 get_routers 头部（域路由先于工厂铁律）。
"""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from ontology.controllers.workspace.deps import current_application

from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.workspace.workspace import (
    WorkspaceConceptCreate,
    WorkspaceConceptImport,
    WorkspaceConceptSchemeCreate,
    WorkspaceConceptSchemeUpdate,
    WorkspaceConceptUpdate,
)
from ontology.services.workspace.concept_service import (
    ontology_concept_scheme_service,
    ontology_concept_service,
)

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


async def _run(action: Callable[[], Awaitable[Any]]) -> Any:
    """领域异常 → HTTP 状态码（工作区规则域 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


# ---------- SKOS 体系 ----------


@router.get("/ontology/applications/{application_name}/workspace/concept-schemes")
async def list_workspace_concept_schemes(
    search: str | None = Query(None),
    limit: int = Query(100),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:read")),
):
    """体系列表（prefLabel CONTAINS 过滤，按 label 排序）"""
    return await ontology_concept_scheme_service.list_schemes(search, limit)


@router.post("/ontology/applications/{application_name}/workspace/concept-schemes")
async def create_workspace_concept_scheme(
    schema: WorkspaceConceptSchemeCreate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:write")),
):
    return await _run(lambda: ontology_concept_scheme_service.create_scheme(schema.model_dump()))


@router.get("/ontology/applications/{application_name}/workspace/concept-schemes/{scheme_id}")
async def get_workspace_concept_scheme(
    scheme_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:read")),
):
    return await _run(lambda: ontology_concept_scheme_service.get_scheme(scheme_id))


@router.put("/ontology/applications/{application_name}/workspace/concept-schemes/{scheme_id}")
async def update_workspace_concept_scheme(
    scheme_id: str,
    schema: WorkspaceConceptSchemeUpdate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:write")),
):
    return await _run(
        lambda: ontology_concept_scheme_service.update_scheme(scheme_id, schema.model_dump())
    )


@router.delete("/ontology/applications/{application_name}/workspace/concept-schemes/{scheme_id}")
async def delete_workspace_concept_scheme(
    scheme_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:write")),
):
    await _run(lambda: ontology_concept_scheme_service.delete_scheme(scheme_id))
    return {"deleted": scheme_id}


# ---------- SKOS 概念 ----------


@router.get("/ontology/applications/{application_name}/workspace/concepts")
async def list_workspace_concepts(
    search: str | None = Query(None),
    limit: int = Query(100),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:read")),
):
    """概念列表（prefLabel CONTAINS 过滤，按 label 排序）"""
    return await ontology_concept_service.list_concepts(search, limit)


@router.post("/ontology/applications/{application_name}/workspace/concepts/import-from-glossary")
async def import_workspace_concepts_from_glossary(
    schema: WorkspaceConceptImport,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:write")),
):
    """术语库导入（确定性 id 幂等替换体系与概念）"""
    return await _run(lambda: ontology_concept_service.import_from_glossary(schema.model_dump()))


@router.post("/ontology/applications/{application_name}/workspace/concepts")
async def create_workspace_concept(
    schema: WorkspaceConceptCreate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:write")),
):
    return await _run(lambda: ontology_concept_service.create_concept(schema.model_dump()))


@router.get("/ontology/applications/{application_name}/workspace/concepts/{concept_id}")
async def get_workspace_concept(
    concept_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:read")),
):
    return await _run(lambda: ontology_concept_service.get_concept(concept_id))


@router.put("/ontology/applications/{application_name}/workspace/concepts/{concept_id}")
async def update_workspace_concept(
    concept_id: str,
    schema: WorkspaceConceptUpdate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:write")),
):
    return await _run(
        lambda: ontology_concept_service.update_concept(concept_id, schema.model_dump())
    )


@router.delete("/ontology/applications/{application_name}/workspace/concepts/{concept_id}")
async def delete_workspace_concept(
    concept_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:skos:write")),
):
    await _run(lambda: ontology_concept_service.delete_concept(concept_id))
    return {"deleted": concept_id}
