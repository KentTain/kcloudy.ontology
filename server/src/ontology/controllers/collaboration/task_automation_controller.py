"""任务自动化规则控制器（C14 · design D4 / 端点契约）

GET/POST /taskAutomationRules、PUT/DELETE /taskAutomationRules/{id}。
挂载：module.py 头部域路由（先于工厂贪婪路由铁律）。
权限：读 ontology:task-automation:read；写（含删除）ontology:task-automation:write
（D6 裁定仅两码）。
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.collaboration.task_automation import AutomationRuleCreate, AutomationRuleUpdate
from ontology.services.collaboration.task_automation_service import (
    rule_to_dict,
    task_automation_service,
)

router = APIRouter()

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityConflictError: 409,
    EntityValidationError: 400,
}


async def _run(action):
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/taskAutomationRules")
async def list_rules(
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:task-automation:read")),
):
    return {"data": await task_automation_service.list_rules(session)}


@router.post("/taskAutomationRules", status_code=201)
async def create_rule(
    body: AutomationRuleCreate,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:task-automation:write")),
):
    rule = await _run(lambda: task_automation_service.create_rule(session, body))
    return rule_to_dict(rule)


@router.put("/taskAutomationRules/{rule_id}")
async def update_rule(
    rule_id: str,
    body: AutomationRuleUpdate,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:task-automation:write")),
):
    rule = await _run(
        lambda: task_automation_service.update_rule(session, rule_id, body)
    )
    return rule_to_dict(rule)


@router.delete("/taskAutomationRules/{rule_id}", status_code=204)
async def delete_rule(
    rule_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:task-automation:write")),
):
    await _run(lambda: task_automation_service.delete_rule(session, rule_id))
    return Response(status_code=204)
