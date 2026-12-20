"""ontology inner 共用写面（服务共用化批 A5）

面向 framework client 的 10 写族端点 + rdf-validate 非变更端点：
身份走 X-Tenant-Id / X-User-Id 头（缺失 400 fail-closed，不用 PAT）；
权限码校验与审计收口 tool_gateway（actor=X-User-Id）；处理器薄壳，
领域异常 → 400/404/409、ForbiddenError → 403（对齐既有写面映射）。
每写族一个端点，具体动作经 body.action 分派（覆盖 PAT 面 40 端点动作集）。
"""

from dataclasses import dataclass

from fastapi import APIRouter, Body, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.exceptions import ForbiddenError
from framework.database.dependencies import get_db_session
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)

router = APIRouter()


@dataclass(frozen=True)
class SharedIdentity:
    tenant_id: str
    user_id: str | None


def require_shared_identity(*, require_user: bool = True):
    """共用写面身份依赖：头缺失 400 fail-closed（区别于 PAT 面的 401/403）"""

    async def _dependency(
        x_tenant_id: str | None = Header(None, alias="X-Tenant-Id"),
        x_user_id: str | None = Header(None, alias="X-User-Id"),
    ) -> SharedIdentity:
        if not x_tenant_id or not x_tenant_id.strip():
            raise HTTPException(status_code=400, detail="缺少 X-Tenant-Id 请求头")
        if require_user and (not x_user_id or not x_user_id.strip()):
            raise HTTPException(status_code=400, detail="缺少 X-User-Id 请求头")
        return SharedIdentity(
            tenant_id=x_tenant_id.strip(),
            user_id=x_user_id.strip() if x_user_id else None,
        )

    return _dependency


def _to_http(exc: Exception) -> HTTPException:
    if isinstance(exc, EntityValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, EntityNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, EntityConflictError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ForbiddenError):
        return HTTPException(status_code=403, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _require_field(body: dict, key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(status_code=400, detail=f"参数 {key} 必填")
    return value.strip()


def _opt_str(body: dict, key: str) -> str | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise HTTPException(status_code=400, detail=f"参数 {key} 必须为字符串")
    return value.strip() or None


def _opt_int(body: dict, key: str, default: int) -> int:
    value = body.get(key, default)
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"参数 {key} 必须为整数") from exc


def _opt_dict(body: dict, key: str) -> dict | None:
    value = body.get(key)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise HTTPException(status_code=400, detail=f"参数 {key} 必须为 JSON 对象")
    return value


def _application(body: dict) -> str:
    return _opt_str(body, "application") or "default"


async def _invoke(action) -> dict:
    """gateway 调用 + 领域异常 HTTP 映射（薄壳统一出口）"""
    try:
        return await action()
    except (EntityValidationError, EntityNotFoundError, EntityConflictError, ForbiddenError) as exc:
        raise _to_http(exc) from exc


def _gateway():
    from ontology.services.gateway.tool_gateway import tool_gateway

    return tool_gateway


# ---------- 10 写族（action 入 body） ----------


@router.post(
    "/model-write",
    tags=["ontology-shared"],
    summary="模型写族：action ∈ class_create/class_update/class_delete/"
    "property_create/property_update/property_delete。",
)
async def model_write(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().model_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            action=_require_field(body, "action"),
            entity_id=_opt_str(body, "id"),
            payload=_opt_dict(body, "payload") or {},
        ),
    )


@router.post(
    "/individual-write",
    tags=["ontology-shared"],
    summary="实例写族：action ∈ create/update/delete/generate。",
)
async def individual_write(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().individual_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            action=_require_field(body, "action"),
            entity_id=_opt_str(body, "id"),
            payload=_opt_dict(body, "payload") or {},
        ),
    )


@router.post(
    "/concept-write",
    tags=["ontology-shared"],
    summary="概念写族：action ∈ scheme_create/scheme_update/scheme_delete/"
    "concept_create/concept_update/concept_delete。",
)
async def concept_write(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().concept_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            action=_require_field(body, "action"),
            entity_id=_opt_str(body, "id"),
            payload=_opt_dict(body, "payload") or {},
        ),
    )


@router.post(
    "/mapping-write",
    tags=["ontology-shared"],
    summary="映射写族：action ∈ create/update/delete/suggest（suggest 免审）。",
)
async def mapping_write(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().mapping_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            action=_require_field(body, "action"),
            entity_id=_opt_str(body, "id"),
            payload=_opt_dict(body, "payload") or {},
        ),
    )


@router.post(
    "/rule-write",
    tags=["ontology-shared"],
    summary="规则写族：action ∈ create/update/delete/dry_run（免审）/execute。",
)
async def rule_write(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().rule_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            action=_require_field(body, "action"),
            entity_id=_opt_str(body, "id"),
            payload=_opt_dict(body, "payload") or {},
            limit=_opt_int(body, "limit", 100),
        ),
    )


@router.post(
    "/artifact-write",
    tags=["ontology-shared"],
    summary="工作区工件写族：action ∈ create/update/delete。",
)
async def artifact_write(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().artifact_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            action=_require_field(body, "action"),
            entity_id=_opt_str(body, "id"),
            payload=_opt_dict(body, "payload") or {},
        ),
    )


@router.post(
    "/release-write",
    tags=["ontology-shared"],
    summary="发布写族：action ∈ create/approve/validate（免审）/publish/rollback/delete。",
)
async def release_write(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().release_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            action=_require_field(body, "action"),
            entity_id=_opt_str(body, "id"),
            payload=_opt_dict(body, "payload") or {},
        ),
    )


@router.post(
    "/shared-library-import",
    tags=["ontology-shared"],
    summary="共享库条目导入（写族唯一动作 import）。",
)
async def shared_library_import(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().shared_library_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            entry_id=_require_field(body, "entry_id"),
        ),
    )


@router.post(
    "/job-write",
    tags=["ontology-shared"],
    summary="任务写族：action ∈ submit（job_type/params）/cancel/retry（job_id）。",
)
async def job_write(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().job_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            action=_require_field(body, "action"),
            job_type=_opt_str(body, "job_type"),
            params=_opt_dict(body, "params"),
            entity_id=_opt_str(body, "job_id"),
        ),
    )


@router.post(
    "/shacl-validate",
    tags=["ontology-shared"],
    summary="SHACL 校验并记录（写族唯一动作 validate）。",
)
async def shacl_validate(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().shacl_write(
            session,
            tenant_id=identity.tenant_id,
            user_id=identity.user_id,
            application=_application(body),
            payload=_opt_dict(body, "payload") or {},
        ),
    )


# ---------- 非变更面（无权限门无审计，租户级） ----------


@router.post(
    "/rdf-validate",
    tags=["ontology-shared"],
    summary="RDF 即席校验（纯函数：无权限门无审计；X-User-Id 可省）。",
)
async def rdf_validate(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_shared_identity(require_user=False)),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    content = _require_field(body, "content")
    return await _gateway().rdf_validate(
        content=content,
        format=_opt_str(body, "format"),
        require_ontology_declaration=bool(body.get("require_ontology_declaration")),
    )
