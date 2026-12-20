"""版本发布流控制器（T20）

/workspace/releases 共 10 端点（fork OntologyResource workspace/releases 子集，
D3 去 applicationId）：list/create + get/delete by id + approve/validate/publish/
rollback/diff/download。读门控 ontology:release:read、写门控
ontology:release:write；download 返回 JSON 信封（fileName/mediaType/content），
前端 Blob 触发下载（T19 同律）。limit 边界校验对齐 fork（list 1-500、diff 1-1000）。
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
    WorkspaceReleaseApprove,
    WorkspaceReleaseCreate,
)
from ontology.services.workspace.release_service import ontology_release_service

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


def _limit(value: int, low: int, high: int, default: int) -> int:
    requested = default if value is None else value
    if requested < low or requested > high:
        raise HTTPException(status_code=400, detail=f"limit 必须在 {low}-{high} 之间")
    return requested


@router.get("/ontology/applications/{application_name}/workspace/releases")
async def list_workspace_releases(
    limit: int | None = Query(None),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:read")),
):
    """快照列表（按 createdAt 倒序，含快照图三元数）"""
    return await ontology_release_service.list_releases(_limit(limit, 1, 500, 100))


@router.post("/ontology/applications/{application_name}/workspace/releases", status_code=201)
async def create_workspace_release(
    schema: WorkspaceReleaseCreate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:write")),
):
    """创建快照：复制工作区到不可变命名图，不发布到生产图"""
    return await _run(lambda: ontology_release_service.create_release(schema.model_dump()))


@router.get("/ontology/applications/{application_name}/workspace/releases/{release_id}")
async def get_workspace_release(
    release_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:read")),
):
    return await _run(lambda: ontology_release_service.get_release(release_id))


@router.delete("/ontology/applications/{application_name}/workspace/releases/{release_id}")
async def delete_workspace_release(
    release_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:write")),
):
    await _run(lambda: ontology_release_service.delete_release(release_id))
    return {"deleted": release_id}


@router.get("/ontology/applications/{application_name}/workspace/releases/{release_id}/download")
async def download_workspace_release(
    release_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:read")),
):
    """快照图序列化 Turtle 下载（JSON 信封 fileName/mediaType/content）"""
    return await _run(lambda: ontology_release_service.download_release(release_id))


@router.get("/ontology/applications/{application_name}/workspace/releases/{release_id}/diff")
async def diff_workspace_release(
    release_id: str,
    limit: int | None = Query(None),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:read")),
):
    """工作区与快照差异（added/removed 三元组，不修改任何图）"""
    return await _run(
        lambda: ontology_release_service.diff_release(release_id, _limit(limit, 1, 1000, 200))
    )


@router.post("/ontology/applications/{application_name}/workspace/releases/{release_id}/validate")
async def validate_workspace_release(
    release_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:write")),
):
    """运行发布门禁但不修改生产图（RDF/OWL+SHACL 完整门禁待 T21）"""
    return await _run(lambda: ontology_release_service.validate_release(release_id))


@router.post("/ontology/applications/{application_name}/workspace/releases/{release_id}/approve")
async def approve_workspace_release(
    release_id: str,
    schema: WorkspaceReleaseApprove,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:write")),
):
    return await _run(
        lambda: ontology_release_service.approve_release(release_id, schema.model_dump())
    )


@router.post("/ontology/applications/{application_name}/workspace/releases/{release_id}/publish")
async def publish_workspace_release(
    release_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:write")),
):
    return await _run(lambda: ontology_release_service.publish_release(release_id))


@router.post("/ontology/applications/{application_name}/workspace/releases/{release_id}/rollback")
async def rollback_workspace_release(
    release_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:release:write")),
):
    return await _run(lambda: ontology_release_service.rollback_release(release_id))
