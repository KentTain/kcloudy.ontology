"""工作区映射与推荐控制器（T18 + 映射治理 批 A）

/workspace/mappings 共 9 端点（fork OntologyResource mappings 子集，D3 去
applicationId）：list/create/suggest + get/update/delete by id + review/
detail/revisions 治理三端点。suggest 为确定性评分不落盘（读语义）。
读门控 ontology:mapping:read、写门控 ontology:mapping:write；suggest/
detail/revisions 需 DB 会话。治理三端点为多段子路径，与单段
/mappings/{mapping_id} 形状不相交，注册顺序无关路由冲突。
"""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from ontology.controllers.workspace.deps import current_application
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.workspace.workspace import (
    WorkspaceMappingCreate,
    WorkspaceMappingReview,
    WorkspaceMappingSuggest,
    WorkspaceMappingUpdate,
)
from ontology.services.workspace.mapping_governance_service import (
    get_mapping_detail,
    list_revisions,
)
from ontology.services.workspace.mapping_service import ontology_mapping_service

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


@router.get("/ontology/applications/{application_name}/workspace/mappings")
async def list_workspace_mappings(
    search: str | None = Query(None),
    limit: int = Query(200),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:read")),
):
    """映射列表（sourceField/targetProperty CONTAINS 过滤，按 updatedAt 倒序）"""
    return await ontology_mapping_service.list_mappings(search, limit)


@router.post("/ontology/applications/{application_name}/workspace/mappings/suggest")
async def suggest_workspace_mappings(
    schema: WorkspaceMappingSuggest,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:read")),
):
    """字段含义识别与属性候选推荐（确定性评分，不落盘）"""
    return await ontology_mapping_service.suggest_mappings(session, schema.model_dump())


@router.post("/ontology/applications/{application_name}/workspace/mappings")
async def create_workspace_mapping(
    schema: WorkspaceMappingCreate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:write")),
):
    return await _run(
        lambda: ontology_mapping_service.create_mapping(schema.model_dump(), _user)
    )


@router.get("/ontology/applications/{application_name}/workspace/mappings/{mapping_id}")
async def get_workspace_mapping(
    mapping_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:read")),
):
    return await _run(lambda: ontology_mapping_service.get_mapping(mapping_id))


@router.put("/ontology/applications/{application_name}/workspace/mappings/{mapping_id}")
async def update_workspace_mapping(
    mapping_id: str,
    schema: WorkspaceMappingUpdate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:write")),
):
    return await _run(
        lambda: ontology_mapping_service.update_mapping(mapping_id, schema.model_dump(), _user)
    )


@router.delete("/ontology/applications/{application_name}/workspace/mappings/{mapping_id}")
async def delete_workspace_mapping(
    mapping_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:write")),
):
    await _run(lambda: ontology_mapping_service.delete_mapping(mapping_id, _user))
    return {"deleted": mapping_id}


# ---------- 映射治理（本体中心详情与映射治理增强 批 A）----------
# 子路径端点与单段 GET /mappings/{mapping_id} 形状不相交，注册顺序无关冲突；
# module.py 装配顺序注释见 get_routers（workspace 面先于 api 面工厂）


@router.post("/ontology/applications/{application_name}/workspace/mappings/{mapping_id}/review")
async def review_workspace_mapping(
    mapping_id: str,
    schema: WorkspaceMappingReview,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:write")),
):
    """审核动作（采纳/驳回；驳回意见必填；版本冲突 409）"""
    return await _run(
        lambda: ontology_mapping_service.review_mapping(
            mapping_id,
            schema.decision,
            schema.comment,
            schema.expectedVersion,
            operator_id=_user,
        )
    )


@router.get("/ontology/applications/{application_name}/workspace/mappings/{mapping_id}/detail")
async def get_workspace_mapping_detail(
    mapping_id: str,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:read")),
):
    """详情聚合（基础信息、目标属性、来源字段校验、审核信息、修订前 20 条）"""
    return await _run(lambda: get_mapping_detail(session, mapping_id))


@router.get("/ontology/applications/{application_name}/workspace/mappings/{mapping_id}/revisions")
async def list_workspace_mapping_revisions(
    mapping_id: str,
    limit: int = Query(50, ge=1, le=200),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:mapping:read")),
):
    """修订历史（revision_no 倒序）"""
    return await _run(lambda: list_revisions(session, mapping_id, limit))
