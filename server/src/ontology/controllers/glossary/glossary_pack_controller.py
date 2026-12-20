"""本体包控制器（C14 · OM 对等补齐，design D3/端点契约）

GET /ontologyPacks（内置包清单）、POST /ontologyPacks/{name}/install、
POST /ontologyPacks/upload（dryRun 预检/正式导入）。
挂载：module.py 头部域路由（先于工厂贪婪路由铁律）。
权限：读 ontology:glossary-pack:read；安装/上传 ontology:glossary-pack:write。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from framework.schemas import BaseModel
from iam.dependencies import require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.services.glossary.glossary_pack_service import glossary_pack_service

router = APIRouter()

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityConflictError: 409,
    EntityValidationError: 400,
}


class PackInstallRequest(BaseModel):
    """install 请求体（targetGlossary 可选，默认取包名）"""

    targetGlossary: str | None = None


class PackUploadRequest(BaseModel):
    """upload 请求体（包 JSON 结构校验在 service 行级执行）"""

    pack: dict
    dryRun: bool = False


async def _run(action):
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/ontologyPacks")
async def list_packs(
    _perm: None = Depends(require_permission("ontology:glossary-pack:read")),
):
    return {"data": glossary_pack_service.list_packs()}


@router.post("/ontologyPacks/{name}/install", status_code=201)
async def install_pack(
    name: str,
    body: PackInstallRequest | None = None,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:glossary-pack:write")),
):
    target = body.targetGlossary if body else None
    return await _run(
        lambda: glossary_pack_service.install(
            session, name, target_glossary=target
        )
    )


@router.post("/ontologyPacks/upload")
async def upload_pack(
    body: PackUploadRequest,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:glossary-pack:write")),
):
    return await _run(
        lambda: glossary_pack_service.upload(session, body.pack, dry_run=body.dryRun)
    )
