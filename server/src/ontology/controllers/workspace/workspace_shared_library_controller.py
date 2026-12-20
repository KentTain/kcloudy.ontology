"""本体共享库控制器（双中心批 F，fork OntologyResource shared-library 段）

/ontology/applications/{name}/shared-library：列表 + {entryId}/import。
读门控 ontology:shared-library:read、写门控 ontology:shared-library:write。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.workspace.deps import current_application
from ontology.services.workspace.shared_library_service import ontology_shared_library_service

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
}


async def _run(action):
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/ontology/applications/{application_name}/shared-library")
async def list_shared_entries(
    limit: int = Query(100, ge=1, le=100),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:shared-library:read")),
):
    """共享发布条目列表（来源应用/版本/三元组数/引用状态，租户内条目）"""
    from framework.tenant.context import TenantContext

    tenant_id = TenantContext.get_tenant_id() or ""
    return {"data": await ontology_shared_library_service.list_entries(limit, tenant_id=tenant_id)}


@router.post("/ontology/applications/{application_name}/shared-library/{entry_id}/import")
async def import_shared_entry(
    entry_id: str,
    application_name: str = Depends(current_application),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:shared-library:write")),
):
    """复制导入到当前应用工作区（同条目重复导入幂等跳过）"""
    from framework.tenant.context import TenantContext

    tenant_id = TenantContext.get_tenant_id() or ""
    return await _run(
        lambda: ontology_shared_library_service.import_into(tenant_id, application_name, entry_id)
    )
