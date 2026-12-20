"""任务自动化服务单元测试（C14 任务 5.1）

七场景：建任务/去重/空受理人/停用/开关/域隔离/resolve 语义联动
（复用 task_service 状态机的委托形态）。规则 CRUD 校验矩阵与
409/404 同步覆盖。真库租户隔离与事件端到端见集成测试。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.collaboration.task_automation import AutomationRuleCreate, AutomationRuleUpdate
from ontology.services.collaboration import task_automation_service as tam
from ontology.services.collaboration.task_automation_service import AUTOMATION_ACTOR, task_automation_service


def _session():
    session = AsyncMock()
    session.info = {}
    return session


def _mappings_result(rows):
    result = MagicMock()
    result.mappings.return_value.all.return_value = rows
    return result


def _scalars_result(first=None, all_=None):
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    result.scalars.return_value.all.return_value = all_ or []
    return result


def _rule(
    name="glossary-term-approval",
    entity_type="glossaryTerm",
    change_types=("Created", "Updated"),
    condition_filter=None,
    task_type="GlossaryApproval",
    assignee_strategy="reviewers",
    fixed_assignees=(),
    enabled=True,
):
    return SimpleNamespace(
        id="rule-1",
        name=name,
        description=None,
        entity_type=entity_type,
        change_types=list(change_types),
        condition_filter=condition_filter or {},
        task_type=task_type,
        assignee_strategy=assignee_strategy,
        fixed_assignees=list(fixed_assignees),
        enabled=enabled,
    )


def _event(**overrides):
    event = {
        "tenant_id": "t1",
        "entity_type": "glossaryTerm",
        "entity_id": "term-1",
        "fully_qualified_name": "gls.客户",
        "change_type": "created",
        "version": "0.1",
    }
    event.update(overrides)
    return event


def _term_entity(payload=None):
    return SimpleNamespace(
        id="term-1",
        fully_qualified_name="gls.客户",
        payload=payload if payload is not None else {},
    )


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture
def flags_on(monkeypatch):
    monkeypatch.setattr(
        tam, "get_feature_flags", AsyncMock(return_value={"task_automation_enabled": True})
    )


@pytest.fixture
def captured_create(monkeypatch):
    created = {}
    fake_service = SimpleNamespace(
        create_task=AsyncMock(return_value=SimpleNamespace(id="task-1"))
    )
    monkeypatch.setattr(tam, "task_service", fake_service)
    created["mock"] = fake_service.create_task
    return created


@pytest.mark.unit
@pytest.mark.asyncio
class TestHandleEvent:
    async def test_creates_task_on_match(self, flags_on, captured_create):
        """场景①建任务：reviewers 解析 + 标准约 entityLink 委托 create_task"""
        rule = _rule()
        entity = _term_entity({"reviewers": [{"id": "u1", "name": "甲"}], "status": "Draft"})
        session = _session()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(all_=[rule]),  # 规则捞取
                _scalars_result(first=entity),  # 实体解析
                _scalars_result(first=None),  # Open 去重
            ]
        )
        out = await task_automation_service.handle_event(session, _event())
        assert out == {"rule": "glossary-term-approval", "taskId": "task-1"}
        schema = captured_create["mock"].await_args.args[1]
        assert schema.type == "GlossaryApproval"
        assert schema.about == "<#E::glossaryTerm::gls.客户>"
        assert schema.assignees == [{"id": "u1", "name": "甲"}]
        assert captured_create["mock"].await_args.kwargs["user_id"] == AUTOMATION_ACTOR

    async def test_dedup_skips_existing_open_task(self, flags_on, captured_create):
        """场景②去重：同 about+taskType Open 任务存在则跳过"""
        rule = _rule()
        entity = _term_entity({"reviewers": [{"id": "u1"}]})
        session = _session()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(all_=[rule]),
                _scalars_result(first=entity),
                _scalars_result(first="existing-open-task"),
            ]
        )
        out = await task_automation_service.handle_event(session, _event())
        assert out is None
        captured_create["mock"].assert_not_called()

    async def test_empty_assignees_skip(self, flags_on, captured_create):
        """场景③空受理人：reviewers 缺失 / owner 缺失 / fixed 为空均跳过"""
        rule_reviewers = _rule()
        rule_owner = _rule(assignee_strategy="owner")
        rule_fixed = _rule(assignee_strategy="fixed", fixed_assignees=[])
        entity = _term_entity({})  # 无 reviewers 无 owner
        for rule in (rule_reviewers, rule_owner, rule_fixed):
            session = _session()
            session.execute = AsyncMock(
                side_effect=[
                    _scalars_result(all_=[rule]),
                    _scalars_result(first=entity),
                ]
            )
            out = await task_automation_service.handle_event(session, _event())
            assert out is None
        captured_create["mock"].assert_not_called()

    async def test_disabled_rule_not_selected(self, flags_on, captured_create):
        """场景④停用：规则捞取仅取 enabled，停用规则不进入评估"""
        session = _session()
        session.execute = AsyncMock(side_effect=[_scalars_result(all_=[])])
        out = await task_automation_service.handle_event(session, _event())
        assert out is None
        rules_query = session.execute.await_args_list[0].args[0]
        assert "enabled" in str(rules_query)
        captured_create["mock"].assert_not_called()

    async def test_flag_off_skips_everything(self, monkeypatch):
        """场景⑤开关：task_automation_enabled=false 直接跳过（规则不查）"""
        monkeypatch.setattr(
            tam,
            "get_feature_flags",
            AsyncMock(return_value={"task_automation_enabled": False}),
        )
        session = _session()
        out = await task_automation_service.handle_event(session, _event())
        assert out is None
        session.execute.assert_not_called()

    async def test_entity_type_filter_is_sql_side(self, flags_on, captured_create):
        """场景⑥域隔离：规则捞取按事件 entityType SQL 侧过滤（异域规则
        不进入评估；租户隔离由 TenantMixin 自动过滤兜底，集成测试覆盖）"""
        session = _session()
        session.execute = AsyncMock(side_effect=[_scalars_result(all_=[])])
        out = await task_automation_service.handle_event(
            session, _event(entity_type="table")
        )
        assert out is None
        rules_query = session.execute.await_args_list[0].args[0]
        assert "entity_type" in str(rules_query)
        captured_create["mock"].assert_not_called()

    async def test_resolve_semantics_delegation(self, flags_on, captured_create):
        """场景⑦resolve 语义联动：GlossaryApproval 经 task_service 状态机
        创建（resolve·Approved → term.status 副作用矩阵由既有 C10 测试覆盖，
        此处钉死委托形态与 entityLink 可解析性）"""
        rule = _rule(condition_filter={"field": "status", "op": "eq", "value": "Draft"})
        entity = _term_entity(
            {"reviewers": [{"id": "u1"}], "status": "Draft"}
        )
        session = _session()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(all_=[rule]),
                _scalars_result(first=entity),
                _scalars_result(first=None),
            ]
        )
        out = await task_automation_service.handle_event(session, _event())
        assert out is not None
        schema = captured_create["mock"].await_args.args[1]
        assert schema.type == "GlossaryApproval"
        # entityLink 形态与 task_service.parse_entity_link 契约一致
        from ontology.services.quality.quality_service import parse_entity_link

        parsed_type, parsed_fqn = parse_entity_link(schema.about)
        assert (parsed_type, parsed_fqn) == ("glossaryTerm", "gls.客户")

    async def test_condition_filter_mismatch_skips(self, flags_on, captured_create):
        """条件过滤等值不命中跳过；未知 op 不命中"""
        rule = _rule(condition_filter={"field": "status", "op": "eq", "value": "Approved"})
        entity = _term_entity({"reviewers": [{"id": "u1"}], "status": "Draft"})
        session = _session()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(all_=[rule]),
                _scalars_result(first=entity),
            ]
        )
        assert await task_automation_service.handle_event(session, _event()) is None
        captured_create["mock"].assert_not_called()

    async def test_change_type_case_insensitive(self, flags_on, captured_create):
        """规则 Created/事件 created 大小写归一命中"""
        rule = _rule(change_types=("Created",))
        entity = _term_entity({"reviewers": [{"id": "u1"}]})
        session = _session()
        session.execute = AsyncMock(
            side_effect=[
                _scalars_result(all_=[rule]),
                _scalars_result(first=entity),
                _scalars_result(first=None),
            ]
        )
        assert await task_automation_service.handle_event(session, _event()) is not None

    async def test_owner_and_fixed_strategies(self, flags_on, captured_create):
        """owner 取 payload.owner；fixed 取规则配置"""
        owner_rule = _rule(assignee_strategy="owner")
        fixed_rule = _rule(
            assignee_strategy="fixed",
            fixed_assignees=[{"id": "bot-1", "name": "治理机器人"}],
        )
        entity = _term_entity({"owner": {"id": "u9", "name": "属主"}})
        for rule, expected in (
            (owner_rule, [{"id": "u9", "name": "属主"}]),
            (fixed_rule, [{"id": "bot-1", "name": "治理机器人"}]),
        ):
            session = _session()
            session.execute = AsyncMock(
                side_effect=[
                    _scalars_result(all_=[rule]),
                    _scalars_result(first=entity),
                    _scalars_result(first=None),
                ]
            )
            assert await task_automation_service.handle_event(session, _event())
            schema = captured_create["mock"].await_args.args[1]
            assert schema.assignees == expected


@pytest.mark.unit
@pytest.mark.asyncio
class TestRuleCrud:
    def _body(self, **overrides):
        body = {
            "name": "glossary-term-approval",
            "entityType": "glossaryTerm",
            "changeTypes": ["Created"],
            "taskType": "GlossaryApproval",
            "assigneeStrategy": "reviewers",
        }
        body.update(overrides)
        return AutomationRuleCreate(**body)

    async def test_create_success(self):
        session = _session()
        session.execute = AsyncMock(return_value=_scalars_result(first=None))
        rule = await task_automation_service.create_rule(session, self._body())
        assert rule.entity_type == "glossaryTerm"
        assert rule.change_types == ["Created"]
        assert rule.enabled is True

    async def test_create_duplicate_name_409(self):
        session = _session()
        session.execute = AsyncMock(return_value=_scalars_result(first="existing-id"))
        with pytest.raises(EntityConflictError):
            await task_automation_service.create_rule(session, self._body())

    @pytest.mark.parametrize(
        "overrides",
        [
            {"entityType": "noSuchType"},
            {"changeTypes": []},
            {"changeTypes": ["Teleported"]},
            {"taskType": "NotATaskType"},
            {"assigneeStrategy": "random"},
            {"assigneeStrategy": "fixed", "fixedAssignees": []},
            {"name": "  "},
        ],
    )
    async def test_create_validations_400(self, overrides):
        with pytest.raises(EntityValidationError):
            await task_automation_service.create_rule(_session(), self._body(**overrides))

    async def test_update_partial_and_404(self):
        session = _session()
        row = _rule(enabled=True)
        session.get = AsyncMock(return_value=row)
        body = AutomationRuleUpdate(enabled=False)
        updated = await task_automation_service.update_rule(session, "rule-1", body)
        assert updated.enabled is False
        assert updated.name == "glossary-term-approval"  # 未给字段保持原值

        session_missing = _session()
        session_missing.get = AsyncMock(return_value=None)
        with pytest.raises(EntityNotFoundError):
            await task_automation_service.update_rule(
                session_missing, "rule-x", AutomationRuleUpdate(enabled=False)
            )

    async def test_update_name_conflict_409(self):
        session = _session()
        session.get = AsyncMock(return_value=_rule())
        session.execute = AsyncMock(return_value=_scalars_result(first="other-rule"))
        with pytest.raises(EntityConflictError):
            await task_automation_service.update_rule(
                session, "rule-1", AutomationRuleUpdate(name="dup-name")
            )

    async def test_delete_and_404(self):
        session = _session()
        row = _rule()
        session.get = AsyncMock(return_value=row)
        await task_automation_service.delete_rule(session, "rule-1")
        session.delete.assert_awaited_once_with(row)

        session_missing = _session()
        session_missing.get = AsyncMock(return_value=None)
        with pytest.raises(EntityNotFoundError):
            await task_automation_service.delete_rule(session_missing, "rule-x")
