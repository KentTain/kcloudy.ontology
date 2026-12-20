"""本体中心工作区控制器共享依赖（双中心改造批 A4）

current_application：FastAPI 依赖——从路径解析应用名、校验存在（404）、
set 请求级 ContextVar 并在请求结束复位。服务层 _graph() 经
current_workspace_graph() 读取，零签名改动感知应用（默认应用直通不查库）。
"""

from fastapi import Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id
from ontology.services.workspace.application_service import ontology_application_service
from ontology.services.workspace.graph_naming import (
    CURRENT_APPLICATION,
    DEFAULT_APPLICATION,
    set_current_application,
)


async def current_application(
    application_name: str = Path(..., description="本体应用稳定标识（name）"),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
) -> str:
    """校验应用存在并把请求级应用上下文压栈（默认应用免查库直通）"""
    if application_name != DEFAULT_APPLICATION:
        await ontology_application_service.get_application_row(session, application_name)
    token = set_current_application(application_name)
    try:
        yield application_name
    finally:
        CURRENT_APPLICATION.reset(token)
