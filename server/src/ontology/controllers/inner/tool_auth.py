"""Agent 工具面写通道认证（差异补齐批 F1）

写工具必须携带 bot PAT（Bearer kpat_*，iam PAT 认证分流）+ X-Tenant-Id：
401 缺令牌/无效/过期；403 租户不一致或 IAM 权限码不足（复用通配符判定）；
通过后压 TenantContext 并返回 actor payload 供审计留痕。
只读工具维持 inner 面 GET + X-Tenant-Id 现状（无认证，read_only 免审）。
"""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import Header, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from ontology.services.workspace.graph_naming import (
    CURRENT_APPLICATION,
    set_current_application,
)


def require_tool_pat(permission: str):
    """bot PAT 依赖工厂：认证 + 租户一致 + IAM 权限码校验（返回 actor payload）"""

    async def _dependency(
        authorization: str | None = Header(None, alias="Authorization"),
        x_tenant_id: str | None = Header(None, alias="X-Tenant-Id"),
        session: AsyncSession = Depends(get_db_session),
    ) -> dict:
        if not authorization or not authorization.startswith("Bearer kpat_"):
            raise HTTPException(status_code=401, detail="缺少 bot PAT：请求头须携带 Authorization: Bearer kpat_*")
        token = authorization.removeprefix("Bearer ").strip()

        from iam.services.pat_service import authenticate_pat

        payload = await authenticate_pat(session, token)
        if payload is None:
            raise HTTPException(status_code=401, detail="PAT 无效或已过期")
        if not x_tenant_id or x_tenant_id != payload["tenant_id"]:
            raise HTTPException(status_code=403, detail="X-Tenant-Id 与 PAT 租户不一致")

        from iam.services import permission_check_service

        if not await permission_check_service.has_permission(session, payload["user_id"], permission):
            raise HTTPException(status_code=403, detail=f"权限不足: {permission}")
        TenantContext.set_tenant_id(payload["tenant_id"])
        return payload

    return _dependency


@asynccontextmanager
async def app_scope(application: str) -> AsyncIterator[str]:
    """请求级当前应用上下文（workspace 服务 _graph() 感知，finally 复位）"""
    token = set_current_application(application)
    try:
        yield application
    finally:
        CURRENT_APPLICATION.reset(token)


async def record_tool_audit(
    session: AsyncSession,
    *,
    actor: dict,
    permission: str,
    operation_type: str,
    resource_type: str,
    resource_name: str,
    resource_id: str | None = None,
    detail: dict | None = None,
) -> None:
    """工具写成功审计留痕（inner 面无用户上下文，actor 取自 PAT payload）"""
    from datetime import datetime, timezone

    from iam.models.audit_log import AuditLog

    session.add(
        AuditLog(
            tenant_id=actor["tenant_id"],
            business_domain="ontology",
            permission_code=permission,
            operator_by=actor["user_id"],
            operator_name=actor.get("user_name") or actor["user_id"],
            operated_at=datetime.now(timezone.utc),
            operation_type=operation_type,
            resource_type=resource_type,
            resource_id=resource_id,
            resource_name=resource_name,
            detail=detail,
        )
    )
    await session.flush()
