"""metric 健康度 rollup 单元测试（observability 聚合，CR-20261119-01）"""

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.common.exceptions import EntityValidationError
from ontology.models.glossary import GlossaryTermEntity
from ontology.models.metric import MetricEntity
from ontology.models.quality import (
    OmIncidentStatus,
    OmTestDefinitionEntity,
    TestCaseEntity,
)
from ontology.services.metric.metric_observability_service import (
    metric_observability_service,
)

_MS = lambda dt: int(dt.timestamp() * 1000)  # noqa: E731


def _metric() -> MetricEntity:
    entity = MetricEntity(
        name="gmv", fully_qualified_name="gmv", tenant_id="t1", payload={}
    )
    entity.id = "m1"
    entity.version = Decimal("0.1")
    return entity


def _table(fqn: str, asset_id: str) -> GlossaryTermEntity:
    entity = GlossaryTermEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={}
    )
    entity.id = asset_id
    entity.version = Decimal("0.1")
    return entity


def _case(fqn: str, table_fqn: str, definition_fqn: str | None = None) -> TestCaseEntity:
    payload = {"entityLink": f"<#E::table::{table_fqn}>"}
    if definition_fqn:
        payload["testDefinition"] = {"fullyQualifiedName": definition_fqn}
    entity = TestCaseEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = f"case-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _definition(fqn: str, dimension: str | None) -> OmTestDefinitionEntity:
    payload = {"dataQualityDimension": dimension} if dimension else {}
    entity = OmTestDefinitionEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = f"def-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _incident(state_id: str, case_fqn: str, state: str) -> OmIncidentStatus:
    row = OmIncidentStatus(
        state_id=state_id, case_fqn=case_fqn, state=state, tenant_id="t1"
    )
    row.id = f"inc-{state_id}"
    row.created_at = datetime(2026, 11, 19, 9, 0, tzinfo=timezone.utc)
    return row


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    return session


class _SequenceExecute:
    def __init__(self, results):
        self._results = list(results)
        self.await_count = 0

    async def __call__(self, *_args, **_kwargs):
        self.await_count += 1
        return self._results.pop(0)


def _rows_result(rows):
    result = MagicMock()
    result.all.return_value = rows
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = None
    return result


def _scalar_result(value):
    result = MagicMock()
    result.scalar.return_value = value
    return result


@pytest.mark.unit
class TestMetricObservability:
    async def test_no_linked_assets_unknown_with_reason(self):
        session = _session()
        session.execute = _SequenceExecute([_scalar_result(0), _rows_result([])])

        result = await metric_observability_service.build(session, _metric())

        assert result["health"] == "Unknown"
        assert result["reasonCode"] == "NoLinkedAssets"
        assert result["upstreamAssetCount"] == 0
        assert "score" not in result
        assert result["statusCounts"]["terminal"] == 0
        assert session.execute.await_count == 2  # 仅边计数 + 边扫描两次查询

    async def test_cap_exceeded_rejected_before_scan(self):
        session = _session()
        session.execute = _SequenceExecute([_scalar_result(1001)])

        with pytest.raises(EntityValidationError):
            await metric_observability_service.build(session, _metric())
        assert session.execute.await_count == 1  # 超限即停，不进资产扫描

    async def test_downstream_only_no_upstream_reason(self):
        session = _session()
        session.execute = _SequenceExecute(
            [
                _scalar_result(1),
                _rows_result([("dashboard", "a3")]),
                _rows_result([_table("bi.board", "a3")]),
                _rows_result([]),  # 上游直连：无
                _rows_result(["a3"]),  # 下游直连：看板
            ]
        )

        result = await metric_observability_service.build(session, _metric())

        assert result["health"] == "Unknown"
        assert result["reasonCode"] == "NoUpstreamTables"
        assert result["linkedAssets"] and result["incidents"] == []

    async def test_upstream_without_terminal_results_unknown(self):
        session = _session()
        session.execute = _SequenceExecute(
            [
                _scalar_result(1),
                _rows_result([("table", "a1")]),
                _rows_result([_table("wh.orders", "a1")]),
                _rows_result(["a1"]),
                _rows_result([]),
                _rows_result([]),  # 上游 Table 无质量用例
            ]
        )

        result = await metric_observability_service.build(session, _metric())

        assert result["health"] == "Unknown"
        assert result["reasonCode"] == "NoTerminalResults"
        assert "score" not in result
        assert result["tests"] == []
        assert result["evaluatedAssetCount"] == 0

    async def test_rollup_score_dimensions_and_incidents(self):
        dt = datetime(2026, 11, 19, 10, 0, tzinfo=timezone.utc)
        t1, t2, d3 = _table("wh.orders", "a1"), _table("wh.refunds", "a2"), _table("bi.board", "a3")
        row_fqn, not_null_fqn = "ts.gmv.rowCount", "ts.gmv.notNull"
        case_row = _case(row_fqn, "wh.orders", "def.rowCountMatch")
        case_null = _case(not_null_fqn, "wh.orders", None)  # 定义缺失 → NoDimension
        definition = _definition("def.rowCountMatch", "Completeness")
        session = _session()
        # rowCount 用例 Failed（结果表为准）+ notNull 用例 Success → 50 分 Degraded
        session.execute = _SequenceExecute(
            [
                _scalar_result(3),
                _rows_result([("table", "a1"), ("table", "a2"), ("dashboard", "a3")]),
                _rows_result([t1, t2]),
                _rows_result([d3]),
                _rows_result(["a1"]),
                _rows_result(["a3"]),
                _rows_result([case_row, case_null]),
                _rows_result([definition]),
                _rows_result([(row_fqn, "Failed", dt), (not_null_fqn, "Success", dt)]),
                _rows_result([_incident("i1", row_fqn, "New"), _incident("i2", row_fqn, "Resolved")]),
            ]
        )
        result = await metric_observability_service.build(session, _metric())

        assert result["health"] == "Degraded"
        assert result["reasonCode"] == "Degraded"
        assert result["score"] == 50.0
        counts = result["statusCounts"]
        assert (counts["passed"], counts["failed"], counts["terminal"]) == (1, 1, 2)
        dimensions = {row["dimension"]: row for row in result["dimensions"]}
        assert dimensions["Completeness"]["failed"] == 1
        assert dimensions["NoDimension"]["passed"] == 1
        assets = result["assets"]
        assert len(assets) == 1 and assets[0]["asset"]["id"] == "a1"
        assert assets[0]["health"] == "Degraded" and assets[0]["score"] == 50.0
        assert result["sourceCoverage"]["testedTables"] == 1
        assert result["sourceCoverage"]["upstreamTables"] == 1
        assert result["evaluatedAssetCount"] == 1
        assert result["latestRunTime"] == _MS(dt)
        assert len(result["linkedAssets"]) == 3
        assert [incident["status"] for incident in result["incidents"]] == ["New"]

    async def test_healthy_band_and_resolved_incident_excluded(self):
        dt = datetime(2026, 11, 19, 10, 0, tzinfo=timezone.utc)
        case_fqn = "ts.gmv.notNull"
        t1 = _table("wh.orders", "a1")
        session = _session()
        session.execute = _SequenceExecute(
            [
                _scalar_result(1),
                _rows_result([("table", "a1")]),
                _rows_result([t1]),
                _rows_result(["a1"]),
                _rows_result([]),
                _rows_result([_case(case_fqn, "wh.orders", "def.notNull")]),
                _rows_result([_definition("def.notNull", "Completeness")]),
                _rows_result([(case_fqn, "Success", dt)]),
                _rows_result([_incident("i1", case_fqn, "Resolved")]),
            ]
        )

        result = await metric_observability_service.build(session, _metric())

        assert result["health"] == "Healthy"
        assert result["score"] == 100.0
        assert result["incidents"] == []
        assert result["dimensions"][0]["dimension"] == "Completeness"
        assert result["tests"][0]["status"] == "Success"
