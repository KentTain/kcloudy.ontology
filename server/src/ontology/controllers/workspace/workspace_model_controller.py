"""工作区 TBox 建模控制器（T14）

/workspace/classes、/workspace/properties 六组 CRUD（fork OntologyResource
workspace 子集，D3：application_id 隐式 default 不出 API）。读门控
ontology:model:read、写门控 ontology:model:write；挂载于 get_routers 头部
（域路由先于工厂铁律）。
"""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.controllers.workspace.deps import current_application

from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.workspace.workspace import (
    WorkspaceClassCreate,
    WorkspaceClassUpdate,
    WorkspacePropertyCreate,
    WorkspacePropertyUpdate,
)
from ontology.services.workspace.model_service import ontology_model_service

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


async def _run(action: Callable[[], Awaitable[Any]]) -> Any:
    """领域异常 → HTTP 状态码（公告域 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/ontology/applications/{application_name}/workspace/classes")
async def list_workspace_classes(
    search: str | None = Query(None),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:read")),
):
    """类列表（label CONTAINS 过滤，按 label 排序）"""
    return await ontology_model_service.list_classes(search)


@router.post("/ontology/applications/{application_name}/workspace/classes")
async def create_workspace_class(
    schema: WorkspaceClassCreate,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:write")),
):
    return await _run(lambda: ontology_model_service.create_class(schema.model_dump(), session))


@router.get("/ontology/applications/{application_name}/workspace/classes/{class_id}")
async def get_workspace_class(
    class_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:read")),
):
    return await _run(lambda: ontology_model_service.get_class(class_id))


@router.put("/ontology/applications/{application_name}/workspace/classes/{class_id}")
async def update_workspace_class(
    class_id: str,
    schema: WorkspaceClassUpdate,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:write")),
):
    return await _run(
        lambda: ontology_model_service.update_class(class_id, schema.model_dump(), session)
    )


@router.delete("/ontology/applications/{application_name}/workspace/classes/{class_id}")
async def delete_workspace_class(
    class_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:write")),
):
    await _run(lambda: ontology_model_service.delete_class(class_id))
    return {"deleted": class_id}


@router.get("/ontology/applications/{application_name}/workspace/properties")
async def list_workspace_properties(
    search: str | None = Query(None),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:read")),
):
    """属性列表（label CONTAINS 过滤，按 label 排序）"""
    return await ontology_model_service.list_properties(search)


@router.post("/ontology/applications/{application_name}/workspace/properties")
async def create_workspace_property(
    schema: WorkspacePropertyCreate,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:write")),
):
    return await _run(lambda: ontology_model_service.create_property(schema.model_dump(), session))


@router.get("/ontology/applications/{application_name}/workspace/properties/{property_id}")
async def get_workspace_property(
    property_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:read")),
):
    return await _run(lambda: ontology_model_service.get_property(property_id))


@router.put("/ontology/applications/{application_name}/workspace/properties/{property_id}")
async def update_workspace_property(
    property_id: str,
    schema: WorkspacePropertyUpdate,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:write")),
):
    return await _run(
        lambda: ontology_model_service.update_property(property_id, schema.model_dump(), session)
    )


@router.delete("/ontology/applications/{application_name}/workspace/properties/{property_id}")
async def delete_workspace_property(
    property_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:model:write")),
):
    await _run(lambda: ontology_model_service.delete_property(property_id))
    return {"deleted": property_id}
