"""三期子域服务单元测试（三期 7.1）

覆盖：订阅条件匹配与入队（alerts）、模板沙箱注入拒绝（notification_template）、
KPI 快照幂等与周期评估（insights_kpi）、incident 非法流转拒绝（test_result）。
"""

from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from jinja2.exceptions import SecurityError, TemplateSyntaxError, UndefinedError

from ontology.common.exceptions import EntityNotFoundError
from ontology.services.alerts import alerts_service as alerts
from ontology.services.insights import insights_kpi_service as iks
from ontology.services.alerts import notification_template_service as nts
from ontology.services.quality import test_result_service as trs


def _session(*, first=None, scalar_one=None):
    session = AsyncMock()
    session.add = MagicMock()
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    if scalar_one is not None:
        result.scalar_one.return_value = scalar_one
    session.execute.return_value = result
    return session


# ========== 订阅条件匹配 ==========


@pytest.mark.unit
class TestSubscriptionMatches:
    EVENT = {
        "id": "e1",
        "entity_type": "table",
        "change_type": "updated",
        "fully_qualified_name": "pg.crm.public.orders",
    }

    def test_empty_filter_matches_all(self):
        assert alerts._subscription_matches({"enabled": True, "filter": {}}, self.EVENT)

    def test_no_filter_matches_all(self):
        assert alerts._subscription_matches({"enabled": True}, self.EVENT)

    def test_entity_type_match(self):
        payload = {"filter": {"entityType": "table", "changeType": "updated"}}
        assert alerts._subscription_matches(payload, self.EVENT)

    def test_entity_type_mismatch_rejected(self):
        assert not alerts._subscription_matches(
            {"filter": {"entityType": "dashboard"}}, self.EVENT
        )

    def test_change_type_mismatch_rejected(self):
        assert not alerts._subscription_matches(
            {"filter": {"changeType": "created"}}, self.EVENT
        )

    def test_disabled_subscription_never_matches(self):
        assert not alerts._subscription_matches({"enabled": False}, self.EVENT)


@pytest.mark.unit
class TestSubscriptionDestinations:
    def test_destinations_list(self):
        payload = {"destinations": [{"type": "webhook", "url": "https://a"}]}
        assert alerts._subscription_destinations(payload) == payload["destinations"]

    def test_single_destination_fallback(self):
        payload = {"destination": {"type": "webhook", "url": "https://a"}}
        assert len(alerts._subscription_destinations(payload)) == 1

    def test_missing_destination_empty(self):
        assert alerts._subscription_destinations({}) == []


@pytest.mark.unit
class TestMatchAndSubmit:
    EVENT = {"id": "e1", "entity_type": "table", "change_type": "updated"}

    @pytest.fixture(autouse=True)
    def _stub_task_service(self, monkeypatch):
        self.submit = AsyncMock()
        monkeypatch.setattr("framework.tasks.service.task_service.submit", self.submit)

    def _patch_subscriptions(self, monkeypatch, payloads):
        subs = [
            MagicMock(id=f"sub-{index}", name=f"hook-{index}", payload=payload)
            for index, payload in enumerate(payloads)
        ]

        async def fake_list(session):
            return subs

        monkeypatch.setattr(alerts, "list_enabled_subscriptions", fake_list)

    async def test_webhook_matched_enqueues_task(self, monkeypatch):
        self._patch_subscriptions(
            monkeypatch,
            [
                {
                    "enabled": True,
                    "destinations": [{"type": "webhook", "url": "https://example.com/hook"}],
                }
            ],
        )
        submitted = await alerts.match_and_submit(_session(), self.EVENT)
        assert submitted == 1
        self.submit.assert_awaited_once()
        kwargs = self.submit.await_args.kwargs
        assert kwargs["task_type"] == alerts.ALERT_DELIVERY_TASK_TYPE
        assert kwargs["config_snapshot"]["subscriptionId"] == "sub-0"
        assert kwargs["config_snapshot"]["event"] == self.EVENT

    async def test_filter_mismatch_skips(self, monkeypatch):
        self._patch_subscriptions(
            monkeypatch,
            [
                {
                    "filter": {"entityType": "dashboard"},
                    "destinations": [{"type": "webhook", "url": "https://x"}],
                }
            ],
        )
        assert await alerts.match_and_submit(_session(), self.EVENT) == 0
        self.submit.assert_not_awaited()

    async def test_disabled_subscription_skips(self, monkeypatch):
        self._patch_subscriptions(
            monkeypatch,
            [
                {
                    "enabled": False,
                    "destinations": [{"type": "webhook", "url": "https://x"}],
                }
            ],
        )
        assert await alerts.match_and_submit(_session(), self.EVENT) == 0

    async def test_unsupported_destination_records_failure(self, monkeypatch):
        self._patch_subscriptions(
            monkeypatch,
            [{"destinations": [{"type": "slack", "url": "https://slack"}]}],
        )
        session = _session()
        submitted = await alerts.match_and_submit(session, self.EVENT)
        assert submitted == 1
        self.submit.assert_not_awaited()
        added = session.add.call_args[0][0]
        assert added.status == "failed"
        assert added.last_error == alerts.UNSUPPORTED_MESSAGE
        assert added.destination_type == "slack"


# ========== 模板沙箱注入拒绝 ==========


@pytest.mark.unit
class TestTemplateSandbox:
    EVENT = {
        "eventType": "entityUpdated",
        "entityType": "table",
        "entityFQN": "pg.crm.public.orders",
        "userName": "admin",
        "version": "0.2",
        "evil": "pwned",
    }

    def test_render_basic_interpolation(self):
        body = '[{{ eventType }}] {{ entityType }} "{{ entityFQN }}"'
        assert (
            nts.render_template(body, self.EVENT)
            == '[entityUpdated] table "pg.crm.public.orders"'
        )

    def test_attribute_traversal_rejected(self):
        with pytest.raises(SecurityError):
            nts.render_template("{{ entityFQN.__class__.__mro__ }}", self.EVENT)

    def test_subclass_chain_rejected(self):
        with pytest.raises(SecurityError):
            nts.render_template("{{ ''.__class__.__mro__[1].__subclasses__() }}", self.EVENT)

    def test_context_whitelist_strips_unknown_fields(self):
        context = nts.build_context(self.EVENT)
        assert "evil" not in context
        assert context["entityFQN"] == "pg.crm.public.orders"

    def test_missing_fields_render_empty(self):
        assert nts.render_template("[{{ eventType }}|{{ userName }}]", {}) == "[|]"

    def test_unknown_variable_rejected(self):
        with pytest.raises(UndefinedError):
            nts.render_template("{{ ghost }}", self.EVENT)

    def test_validate_syntax_error(self):
        result = nts.validate_template("{{ unclosed")
        assert result["valid"] is False
        assert any("语法错误" in error for error in result["errors"])

    def test_validate_syntax_error_type(self):
        with pytest.raises(TemplateSyntaxError):
            sandbox = nts.sandbox()
            sandbox.parse("{{ unclosed")

    def test_validate_good_template(self):
        assert nts.validate_template(nts.DEFAULT_TEMPLATE_BODY)["valid"] is True


# ========== KPI 快照幂等与周期评估 ==========


@pytest.mark.unit
class TestDailySnapshotIdempotent:
    OVERVIEW = {"totalAssets": 42, "assetsByType": [{"name": "table", "count": 42}]}

    @pytest.fixture(autouse=True)
    def _overview(self, monkeypatch):
        async def fake_overview(session, *, tenant_id=None):
            return dict(self.OVERVIEW)

        monkeypatch.setattr(iks.insights_service, "overview", fake_overview)

    @pytest.fixture(autouse=True)
    def _tenant_ctx(self, monkeypatch):
        # web 手动触发路径：会话带租户上下文，出单份快照
        monkeypatch.setattr(
            "framework.tenant.context.TenantContext.get_tenant_id",
            staticmethod(lambda: "t1"),
        )

    async def test_first_run_creates_row(self):
        session = _session()
        result = await iks.run_daily_snapshot(session, date(2026, 9, 25))
        assert result == {"date": "2026-09-25", "totalAssets": 42}
        row = session.add.call_args[0][0]
        assert row.report_data_type == iks.ASSET_OVERVIEW_REPORT_TYPE
        assert row.data_date == date(2026, 9, 25)
        assert row.data["totalAssets"] == 42
        assert row.tenant_id == "t1"

    async def test_second_run_overwrites_same_row(self):
        existing = MagicMock(data={"totalAssets": 40})
        session = _session(first=existing)
        result = await iks.run_daily_snapshot(session, date(2026, 9, 25))
        assert result["totalAssets"] == 42
        session.add.assert_not_called()
        assert existing.data["totalAssets"] == 42

    async def test_scheduler_without_tenant_snapshots_per_tenant(self, monkeypatch):
        # 调度器路径：无租户上下文，按实体租户分布逐租户出快照（结果行显式归属租户）
        monkeypatch.setattr(
            "framework.tenant.context.TenantContext.get_tenant_id",
            staticmethod(lambda: None),
        )

        async def fake_tenant_ids(session):
            return {"ta", "tb"}

        monkeypatch.setattr(iks, "_snapshot_tenant_ids", fake_tenant_ids)
        session = _session()
        result = await iks.run_daily_snapshot(session, date(2026, 9, 25))
        assert result == {"date": "2026-09-25", "tenantCount": 2, "totalAssets": 84}
        assert session.add.call_count == 2
        tenants = {call.args[0].tenant_id for call in session.add.call_args_list}
        assert tenants == {"ta", "tb"}


@pytest.mark.unit
class TestEvaluateKpis:
    def _patch_kpis(self, monkeypatch, kpis):
        async def fake_list(repo_self, session, limit=1000):
            return kpis

        monkeypatch.setattr(iks.EntityRepository, "list_entities", fake_list)

    def _kpi(self, payload):
        return MagicMock(id="k1", fully_qualified_name="asset_growth", payload=payload)

    async def test_at_least_direction_met(self, monkeypatch):
        self._patch_kpis(
            monkeypatch,
            [self._kpi({"metric": "totalAssets", "targetValue": 100, "direction": "atLeast"})],
        )
        snapshot = MagicMock(data_date=date(2026, 9, 25), data={"totalAssets": 120})
        session = _session(first=snapshot)
        results = await iks.evaluate_kpis(session)
        assert len(results) == 1
        assert results[0]["metTarget"] is True
        assert results[0]["value"] == 120.0
        row = session.add.call_args[0][0]
        assert row.met_target is True
        assert row.detail["metric"] == "totalAssets"

    async def test_at_most_direction_unmet(self, monkeypatch):
        self._patch_kpis(
            monkeypatch,
            [self._kpi({"metric": "totalAssets", "targetValue": 100, "direction": "atMost"})],
        )
        snapshot = MagicMock(data_date=date(2026, 9, 25), data={"totalAssets": 120})
        results = await iks.evaluate_kpis(_session(first=snapshot))
        assert results[0]["metTarget"] is False

    async def test_no_snapshot_skips(self, monkeypatch):
        self._patch_kpis(monkeypatch, [self._kpi({"metric": "totalAssets"})])
        session = _session(first=None)
        assert await iks.evaluate_kpis(session) == []
        session.add.assert_not_called()

    def test_read_metric_assets_by_type_sum(self):
        assert (
            iks._read_metric({"assetsByType": [{"count": 3}, {"count": 4}]}, "assetsByType")
            == 7.0
        )

    def test_read_metric_nested_count(self):
        assert iks._read_metric({"withDescription": {"count": 6}}, "withDescription") == 6.0

    def test_read_metric_missing_zero(self):
        assert iks._read_metric({}, "totalAssets") == 0.0


# ========== incident 非法流转拒绝 ==========


def _fake_current(state):
    async def fake(session, state_id):
        return state

    return fake


@pytest.mark.unit
class TestIncidentTransitions:
    async def test_unknown_state_id_rejected(self):
        with pytest.raises(EntityNotFoundError):
            await trs.transition_incident(_session(), "ghost", "Acknowledged", {})

    async def test_skip_transition_rejected(self, monkeypatch):
        monkeypatch.setattr(trs, "_current_state", _fake_current("New"))
        with pytest.raises(ValueError, match="非法状态流转"):
            await trs.transition_incident(_session(), "sid", "Assigned", {})

    async def test_backward_transition_rejected(self, monkeypatch):
        monkeypatch.setattr(trs, "_current_state", _fake_current("Assigned"))
        with pytest.raises(ValueError, match="非法状态流转"):
            await trs.transition_incident(_session(), "sid", "New", {})

    async def test_resolved_is_terminal(self, monkeypatch):
        monkeypatch.setattr(trs, "_current_state", _fake_current("Resolved"))
        with pytest.raises(ValueError, match="终态"):
            await trs.transition_incident(_session(), "sid", "Resolved", {})

    async def test_legal_transition_appends_row(self, monkeypatch):
        monkeypatch.setattr(trs, "_current_state", _fake_current("New"))

        async def noop(session, assignee):
            return None

        async def fake_case_fqn(session, state_id):
            return "svc.db.schema.case_not_null"

        monkeypatch.setattr(trs, "_validate_assignee", noop)
        monkeypatch.setattr(trs, "_incident_case_fqn", fake_case_fqn)
        result = await trs.transition_incident(
            _session(), "sid", "Acknowledged", {"assignee": "admin"}
        )
        assert result["state"] == "Acknowledged"
        assert result["caseFQN"] == "svc.db.schema.case_not_null"

    async def test_validate_assignee_unknown_user_rejected(self):
        session = _session(scalar_one=0)
        with pytest.raises(ValueError, match="assignee 用户不存在"):
            await trs._validate_assignee(session, "ghost")

    async def test_validate_assignee_known_user_passes(self):
        session = _session(scalar_one=1)
        await trs._validate_assignee(session, "admin")

    async def test_validate_assignee_empty_skipped(self):
        await trs._validate_assignee(_session(), None)

    async def test_create_incident_requires_case_fqn(self):
        with pytest.raises(ValueError, match="caseFQN"):
            await trs.create_incident(_session(), {})

    async def test_create_incident_unknown_case_rejected(self, monkeypatch):
        async def fake_require(session, fqn):
            raise EntityNotFoundError(f"测试用例不存在: {fqn}")

        monkeypatch.setattr(trs, "require_case_by_fqn", fake_require)
        with pytest.raises(EntityNotFoundError):
            await trs.create_incident(_session(), {"caseFQN": "svc.db.ghost"})
