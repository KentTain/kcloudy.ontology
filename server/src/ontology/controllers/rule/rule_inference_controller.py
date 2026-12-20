"""规则推理域控制器（C13 add-ontology-rule-inference）

/rules 契约（camelCase 裸体）：
- GET /rules → 裸数组 [{code, name, description, category, inputHint, enabled}]
  （开关关闭清单仍可读，仅 enabled=false；design §4）
- POST /rules/{code}/apply → {rule, input, result}（只读推理）

权限：读登录态 + ontology:rule:read 菜单码（推理本身只读，v1 无写码）；
开关关闭时 apply 403。挂载次序：本控制器置于 get_routers() 返回列表头部
（域路由先于工厂铁律）。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
)
from ontology.services.entity.feature_flags import FeatureDisabledError, require_flag
from ontology.services.rule.rule_inference_service import (
    RuleNotFoundError,
    rule_inference_service,
)

router = APIRouter()

_ERROR_STATUS: dict[type, int] = {
    FeatureDisabledError: 403,
    RuleNotFoundError: 404,
    EntityNotFoundError: 404,
    EntitySpecNotFoundError: 404,
    EntityValidationError: 400,
}


async def _run(action):
    """执行领域调用并映射领域异常为 HTTP 状态码（工厂 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/rules")
async def list_rules(
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """规则清单：4 条代码定义规则 + 租户开关 enabled"""
    return await rule_inference_service.list_rules(session)


@router.post("/rules/{rule_code}/apply")
async def apply_rule(
    rule_code: str,
    body: dict,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """执行规则（只读推理）：开关关闭 403；未知规则 404；输入非法 400"""
    await _run(lambda: require_flag(session, "rule_inference_enabled"))
    return await _run(lambda: rule_inference_service.apply(session, rule_code, body))
