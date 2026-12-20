"""公告域控制器（C10 余项 B1 尾巴，add-ontology-c10-remaining 组 3）

/announcements 契约对齐 OM AnnouncementResource 形态（camelCase 裸体）：
- 列表 → `{data, paging}`（entityLink / active 过滤）
- create / delete → 裸体 / `{"deleted": id}`

权限：写（create/delete）门控 ontology:task:write（治理写近似，零新权限码，
design §3 记档）；读登录态。挂载次序：本控制器必须置于 get_routers() 返回列表
头部（域路由先于工厂铁律；design §10 顺序 announcements → tasks → feed）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.schemas.collaboration.collaboration import AnnouncementCreate
from ontology.services.collaboration.announcement_service import announcement_service, announcement_to_om_dict

router = APIRouter()

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntitySpecNotFoundError: 404,
    EntityValidationError: 400,
    TaskPermissionDeniedError: 403,
}


async def _run(action):
    """执行领域调用并映射领域异常为 HTTP 状态码（工厂 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/announcements")
async def list_announcements(
    entityLink: str | None = Query(None),
    active: bool | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """公告列表：entityLink 过滤目标实体；active=true 仅返回时间窗内"""
    return await announcement_service.list_announcements(
        session, entity_link=entityLink, active=active, limit=limit, offset=offset
    )


@router.post("/announcements")
async def create_announcement(
    schema: AnnouncementCreate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    announcement = await _run(
        lambda: announcement_service.create_announcement(session, schema, user_id=user_id)
    )
    return announcement_to_om_dict(announcement)


@router.delete("/announcements/{announcement_id}")
async def delete_announcement(
    announcement_id: str,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    await _run(
        lambda: announcement_service.delete_announcement(session, announcement_id, user_id=user_id)
    )
    return {"deleted": announcement_id}
