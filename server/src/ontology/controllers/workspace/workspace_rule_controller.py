"""工作区推理规则控制器（T16）

/workspace/rules 七端点（fork OntologyResource rules 子集，D3 去 applicationId）：
CRUD 五端点 + dry-run + execute。读门控 ontology:rule:read、写门控
ontology:rule:write；挂载于 get_routers 头部（域路由先于工厂铁律）。
"""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from ontology.controllers.workspace.deps import current_application

from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.workspace.workspace import (
    WorkspaceRuleCreate,
    WorkspaceRuleExecute,
    WorkspaceRuleUpdate,
)
from ontology.services.workspace.rule_service import ontology_rule_service

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


async def _run(action: Callable[[], Awaitable[Any]]) -> Any:
    """领域异常 → HTTP 状态码（公告域 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/ontology/applications/{application_name}/workspace/rules")
async def list_workspace_rules(
    search: str | None = Query(None),
    limit: int = Query(100),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:rule:read")),
):
    """规则列表（name CONTAINS 过滤，按 updatedAt 倒序）"""
    return await ontology_rule_service.list_rules(search, limit)


@router.post("/ontology/applications/{application_name}/workspace/rules")
async def create_workspace_rule(
    schema: WorkspaceRuleCreate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:rule:write")),
):
    return await _run(lambda: ontology_rule_service.create_rule(schema.model_dump()))


@router.get("/ontology/applications/{application_name}/workspace/rules/{rule_id}")
async def get_workspace_rule(
    rule_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:rule:read")),
):
    return await _run(lambda: ontology_rule_service.get_rule(rule_id))


@router.put("/ontology/applications/{application_name}/workspace/rules/{rule_id}")
async def update_workspace_rule(
    rule_id: str,
    schema: WorkspaceRuleUpdate,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:rule:write")),
):
    return await _run(lambda: ontology_rule_service.update_rule(rule_id, schema.model_dump()))


@router.delete("/ontology/applications/{application_name}/workspace/rules/{rule_id}")
async def delete_workspace_rule(
    rule_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:rule:write")),
):
    await _run(lambda: ontology_rule_service.delete_rule(rule_id))
    return {"deleted": rule_id}


@router.post("/ontology/applications/{application_name}/workspace/rules/{rule_id}/dry-run")
async def dry_run_workspace_rule(
    rule_id: str,
    limit: int = Query(20),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:rule:read")),
):
    return await _run(lambda: ontology_rule_service.dry_run(rule_id, limit))


@router.post("/ontology/applications/{application_name}/workspace/rules/{rule_id}/execute")
async def execute_workspace_rule(
    rule_id: str,
    schema: WorkspaceRuleExecute | None = None,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:rule:write")),
):
    return await _run(
        lambda: ontology_rule_service.execute_rule(rule_id, schema.model_dump() if schema else None)
    )
