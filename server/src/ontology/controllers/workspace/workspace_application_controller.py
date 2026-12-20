"""本体应用控制器（双中心改造批 A3，fork alon OntologyResource applications 段）

/ontology/applications 域路由：列表/创建/详情/编辑/配置/级联删除 + 应用级
图投影。读门控 ontology:ontology-application:read、写门控
ontology:ontology-application:write；挂载于 get_routers 头部（域路由先于
工厂铁律——/ontology/applications 与实体工厂路径无交集，仍按域前置惯例）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.workspace.application import (
    OntologyApplicationConfigUpdate,
    OntologyApplicationCreate,
    OntologyApplicationUpdate,
)
from ontology.services.workspace.application_service import ontology_application_service

router = APIRouter()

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


@router.get("/ontology/applications")
async def list_applications(
    search: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:ontology-application:read")),
):
    """应用列表（name/displayName 模糊过滤，按创建时间正序）"""
    return await ontology_application_service.list_applications(
        session, limit=limit, offset=offset, search=search
    )


@router.post("/ontology/applications")
async def create_application(
    schema: OntologyApplicationCreate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:ontology-application:write")),
):
    return await _run(
        lambda: ontology_application_service.create_application(session, schema.model_dump(), user_id)
    )


@router.get("/ontology/applications/{application_name}")
async def get_application(
    application_name: str,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:ontology-application:read")),
):
    return await _run(lambda: ontology_application_service.get_application(session, application_name))


@router.put("/ontology/applications/{application_name}")
async def update_application(
    application_name: str,
    schema: OntologyApplicationUpdate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:ontology-application:write")),
):
    return await _run(
        lambda: ontology_application_service.update_application(
            session, application_name, schema.model_dump(), user_id
        )
    )


@router.put("/ontology/applications/{application_name}/config")
async def update_application_config(
    application_name: str,
    schema: OntologyApplicationConfigUpdate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:ontology-application:write")),
):
    return await _run(
        lambda: ontology_application_service.update_config(
            session, application_name, schema.config.model_dump(), user_id
        )
    )


@router.delete("/ontology/applications/{application_name}")
async def delete_application(
    application_name: str,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:ontology-application:write")),
):
    return await _run(
        lambda: ontology_application_service.delete_application(session, application_name, user_id)
    )


@router.get("/ontology/applications/{application_name}/graph")
async def get_application_graph(
    application_name: str,
    scope: str = Query("application"),
    mode: str = Query("model"),
    limit: int = Query(1000, ge=1, le=10000),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:ontology-application:read")),
):
    """应用级图投影（建模页三范围/双模式数据源）"""
    return await _run(
        lambda: ontology_application_service.application_graph(
            session, application_name, scope=scope, mode=mode, limit=limit
        )
    )
