"""本体文件库控制器（T19）

/workspace/artifacts 共 8 端点（fork OntologyResource workspace/artifacts 子集，
D3 去 applicationId）：list/create + get/update/delete by id + history/version/
download。读门控 ontology:artifact:read、写门控 ontology:artifact:write；
download 返回 JSON 信封（fileName/mediaType/content），前端 Blob 触发下载。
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
    WorkspaceArtifactCreate,
    WorkspaceArtifactUpdate,
)
from ontology.services.workspace.artifact_service import ontology_artifact_service

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


async def _run(action: Callable[[], Awaitable[Any]]) -> Any:
    """领域异常 → HTTP 状态码（工作区域 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/ontology/applications/{application_name}/workspace/artifacts")
async def list_workspace_artifacts(
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:artifact:read")),
):
    """工件列表（按 updatedAt 倒序，不含源文件内容）"""
    return await ontology_artifact_service.list_artifacts()


@router.post("/ontology/applications/{application_name}/workspace/artifacts")
async def create_workspace_artifact(
    schema: WorkspaceArtifactCreate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:artifact:write")),
):
    return await _run(lambda: ontology_artifact_service.create_artifact(schema.model_dump()))


@router.get("/ontology/applications/{application_name}/workspace/artifacts/{artifact_id}")
async def get_workspace_artifact(
    artifact_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:artifact:read")),
):
    return await _run(lambda: ontology_artifact_service.get_artifact(artifact_id))


@router.put("/ontology/applications/{application_name}/workspace/artifacts/{artifact_id}")
async def update_workspace_artifact(
    artifact_id: str,
    schema: WorkspaceArtifactUpdate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:artifact:write")),
):
    return await _run(
        lambda: ontology_artifact_service.update_artifact(artifact_id, schema.model_dump())
    )


@router.delete("/ontology/applications/{application_name}/workspace/artifacts/{artifact_id}")
async def delete_workspace_artifact(
    artifact_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:artifact:write")),
):
    await _run(lambda: ontology_artifact_service.delete_artifact(artifact_id))
    return {"deleted": artifact_id}


@router.get("/ontology/applications/{application_name}/workspace/artifacts/{artifact_id}/history")
async def list_workspace_artifact_history(
    artifact_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:artifact:read")),
):
    """版本历史（按 version 倒序，不含源文件内容）"""
    return await _run(lambda: ontology_artifact_service.list_history(artifact_id))


@router.get("/ontology/applications/{application_name}/workspace/artifacts/{artifact_id}/history/{version}")
async def get_workspace_artifact_version(
    artifact_id: str,
    version: int,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:artifact:read")),
):
    return await _run(lambda: ontology_artifact_service.get_version(artifact_id, version))


@router.get("/ontology/applications/{application_name}/workspace/artifacts/{artifact_id}/download")
async def download_workspace_artifact(
    artifact_id: str,
    version: int | None = Query(None),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:artifact:read")),
):
    """下载（version 缺省取当前版本；JSON 信封 fileName/mediaType/content）"""
    return await _run(lambda: ontology_artifact_service.download_artifact(artifact_id, version))
