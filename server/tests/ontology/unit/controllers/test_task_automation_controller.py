"""任务自动化规则控制器单元测试（C14 任务 5.2）

契约形态与错误映射直接调用 handler（relation-type 控制器同法）；
权限门禁经路由依赖闭包内省断言（D6：仅 read/write 两码，删除归 write）。
"""

import inspect
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.collaboration import task_automation_controller as ctrl
from ontology.schemas.collaboration.task_automation import AutomationRuleCreate, AutomationRuleUpdate


def _session():
    session = AsyncMock()
    session.info = {}
    return session


def _rule_row(name="r1"):
    """ORM 行形态（蛇形属性，rule_to_dict 输站转 camelCase）"""
    from types import SimpleNamespace

    return SimpleNamespace(
        id="rule-1",
        name=name,
        description=None,
        entity_type="glossaryTerm",
        change_types=["Created"],
        condition_filter={},
        task_type="GlossaryApproval",
        assignee_strategy="reviewers",
        fixed_assignees=[],
        enabled=True,
        created_at=None,
        updated_at=None,
    )


def _create_body():
    return AutomationRuleCreate(
        name="r1",
        entityType="glossaryTerm",
        changeTypes=["Created"],
        taskType="GlossaryApproval",
        assigneeStrategy="reviewers",
    )


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskAutomationContract:
    async def test_list_envelope(self, monkeypatch):
        monkeypatch.setattr(
            ctrl.task_automation_service,
            "list_rules",
            AsyncMock(return_value=[{"id": "rule-1", "name": "r1"}]),
        )
        body = await ctrl.list_rules(session=_session(), _perm=None)
        assert body == {"data": [{"id": "rule-1", "name": "r1"}]}

    async def test_create_returns_rule(self, monkeypatch):
        monkeypatch.setattr(
            ctrl.task_automation_service,
            "create_rule",
            AsyncMock(return_value=_rule_row()),
        )
        body = await ctrl.create_rule(body=_create_body(), session=_session(), _perm=None)
        assert body["name"] == "r1"
        assert body["entityType"] == "glossaryTerm"
        assert body["changeTypes"] == ["Created"]

    async def test_error_mapping(self, monkeypatch):
        for error, status in (
            (EntityNotFoundError("x"), 404),
            (EntityConflictError("x"), 409),
            (EntityValidationError("x"), 400),
        ):
            monkeypatch.setattr(
                ctrl.task_automation_service,
                "update_rule",
                AsyncMock(side_effect=error),
            )
            with pytest.raises(HTTPException) as exc:
                await ctrl.update_rule(
                    rule_id="rule-1",
                    body=AutomationRuleUpdate(enabled=False),
                    session=_session(),
                    _perm=None,
                )
            assert exc.value.status_code == status


def _dependency_permission_codes(route) -> set[str]:
    """收集路由依赖闭包里的权限码（require_permission 工厂闭包变量）"""
    codes: set[str] = set()
    for dep in getattr(route, "dependant", None).dependencies or []:
        for value in inspect.getclosurevars(dep.call).nonlocals.values():
            if isinstance(value, str) and value.startswith("ontology:"):
                codes.add(value)
    return codes


@pytest.mark.unit
class TestTaskAutomationRouteGating:
    """四端点门控 task-automation:read/write（删除归 write，D6 裁定）"""

    def test_routes_gated_with_expected_codes(self):
        gated: dict[tuple[str, str], set[str]] = {}
        for route in ctrl.router.routes:
            key = (next(iter(route.methods)), route.path)
            gated[key] = _dependency_permission_codes(route)
        assert gated[("GET", "/taskAutomationRules")] == {
            "ontology:task-automation:read"
        }
        assert gated[("POST", "/taskAutomationRules")] == {
            "ontology:task-automation:write"
        }
        assert gated[("PUT", "/taskAutomationRules/{rule_id}")] == {
            "ontology:task-automation:write"
        }
        assert gated[("DELETE", "/taskAutomationRules/{rule_id}")] == {
            "ontology:task-automation:write"
        }
