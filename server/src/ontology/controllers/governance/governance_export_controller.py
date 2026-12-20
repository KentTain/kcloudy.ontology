"""治理知识导出控制器（缺口③：治理面只读数据 → 个人文档库语料）

POST /governance/exports {kind}：渲染 Markdown → 对象存储 → 登记创建人
个人文档库。权限按 kind 映射既有读码（动态检查——权限码随请求体解析，
不新增权限码）：
- glossary → ontology:glossary:read
- table_schema → ontology:asset:read
- quality_runbook → ontology:quality:read

挂载：module.py 头部域路由（先于工厂贪婪路由铁律，照 glossary_pack 先例）。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.ctx import get_user_id
from framework.database.dependencies import get_db_session
from framework.schemas import BaseModel
from ontology.services.governance.governance_export_service import (
    GovernanceExportError,
    export_governance_knowledge,
)

router = APIRouter()

# kind → 既有读权限码（权限语义=该治理面可见者方可导出语料）
KIND_PERMISSIONS: dict[str, str] = {
    "glossary": "ontology:glossary:read",
    "table_schema": "ontology:asset:read",
    "quality_runbook": "ontology:quality:read",
}


class GovernanceExportRequest(BaseModel):
    """导出请求体（kind 三选一）"""

    kind: str


@router.post("/governance/exports")
async def create_governance_export(
    body: GovernanceExportRequest,
    session: AsyncSession = Depends(get_db_session),
):
    permission = KIND_PERMISSIONS.get(body.kind)
    if permission is None:
        raise HTTPException(status_code=400, detail=f"不支持的导出类型：{body.kind}")

    # 按 kind 动态鉴权（复用 iam 依赖同款核心，权限码随请求体解析）
    user_id = get_user_id()
    if not user_id:
        raise HTTPException(status_code=401, detail="未登录")
    from iam.services import permission_check_service

    if not await permission_check_service.has_permission(session, user_id, permission):
        raise HTTPException(status_code=403, detail="权限不足")

    try:
        result = await export_governance_knowledge(session, body.kind)
    except GovernanceExportError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {"data": result}
