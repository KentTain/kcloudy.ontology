"""质量合规则控制器（T21）

/workspace/validation/* 与 /workspace/quality-report、/workspace/inference
共 6 端点（fork OntologyResource validation 子集）：RDF 结构校验（无副作用，
读语义）、SHACL 校验（落校验历史，写语义）、校验历史列表/详情、整体质量
报告（工作区×共享形状）、RDFS/OWL RL 推理（可物化写推断图，写语义）。
读门控 ontology:compliance:read、写门控 ontology:compliance:write。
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
    WorkspaceInferenceRun,
    WorkspaceRdfValidate,
    WorkspaceShaclValidate,
)
from ontology.services.workspace.compliance_service import validate_document
from ontology.services.workspace.inference_service import ontology_inference_service
from ontology.services.workspace.shacl_service import ontology_shacl_service

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


def _limit(value: int, low: int, high: int, default: int) -> int:
    requested = default if value is None else value
    if requested < low or requested > high:
        raise HTTPException(status_code=400, detail=f"limit 必须在 {low}-{high} 之间")
    return requested


async def _run(action: Callable[[], Awaitable[Any]]) -> Any:
    """领域异常 → HTTP 状态码（工作区域 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.post("/ontology/applications/{application_name}/workspace/validation/rdf")
async def validate_workspace_rdf(
    schema: WorkspaceRdfValidate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:compliance:read")),
):
    """RDF/OWL 结构校验（content 缺省=工作区主图导出；无副作用）"""
    return await _run(lambda: validate_document(schema.model_dump()))


@router.post("/ontology/applications/{application_name}/workspace/validation/shacl")
async def validate_workspace_shacl(
    schema: WorkspaceShaclValidate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:compliance:write")),
):
    """SHACL 校验并落校验历史（返回 historyId/historyPersisted）"""
    return await _run(lambda: ontology_shacl_service.validate_and_record(schema.model_dump()))


@router.get("/ontology/applications/{application_name}/workspace/validation/shacl/history")
async def list_workspace_shacl_history(
    limit: int | None = Query(None),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:compliance:read")),
):
    """校验历史（按 generatedAt 倒序，不含完整报告）"""
    return await ontology_shacl_service.history_list(_limit(limit, 1, 200, 50))


@router.get("/ontology/applications/{application_name}/workspace/validation/shacl/history/{history_id}")
async def get_workspace_shacl_history(
    history_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:compliance:read")),
):
    """单条校验历史（含完整报告 JSON）"""
    return await _run(lambda: ontology_shacl_service.history_get(history_id))


@router.get("/ontology/applications/{application_name}/workspace/quality-report")
async def get_workspace_quality_report(
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:compliance:read")),
):
    """整体质量报告（工作区主图 × 共享形状，不落历史）"""
    return await ontology_shacl_service.quality_report()


@router.post("/ontology/applications/{application_name}/workspace/inference")
async def run_workspace_inference(
    schema: WorkspaceInferenceRun,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:compliance:write")),
):
    """RDFS/OWL RL 推理（materialize=true 物化写推断图）"""
    return await _run(lambda: ontology_inference_service.run(schema.model_dump()))
