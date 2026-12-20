"""C4 结果副作用单元测试（1.4）：全字段提取回读 / Failed 建·复用 incident /
Success 清样本收口 / 状态摘要直更不递增版本 / failedRowsSample Failed 门控
"""

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from ontology.controllers.entity import asset_data_plane_controller as adpc
from ontology.models.quality import OmIncidentStatus
from ontology.services.quality import test_result_service as trs

TS = datetime(2026, 9, 27, 8, 0, tzinfo=UTC)


class _FakeRepo:
    def __init__(self, entity):
        self._entity = entity

    async def get_by_fqn(self, session, fqn, **kwargs):
        return self._entity


def _case(payload=None):
    case = MagicMock()
    case.id = "case-1"
    case.fully_qualified_name = "svc.db.schema.case_x"
    case.payload = payload if payload is not None else {}
    case.version = Decimal("0.1")
    return case


def _session(*, first=None):
    session = AsyncMock()
    session.add = MagicMock()
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestExtractAndReadback:
    def test_full_fields_extracted(self):
        body = {
            "timestamp": TS.isoformat(),
            "testCaseStatus": "Failed",
            "result": "3 nulls found",
            "sampleData": {"columns": ["id"], "rows": [[None]]},
            "testResultValue": [{"name": "nullCount", "value": "3"}],
            "passedRows": 7,
            "failedRows": 3,
            "passedRowsPercentage": 70.0,
            "failedRowsPercentage": 30.0,
            "maxBound": 100,
            "minBound": 0,
            "incidentId": None,  # None 值不入 result_data
        }
        data = trs._extract_result_data(body)
        assert data["testResultValue"] == body["testResultValue"]
        assert data["passedRows"] == 7
        assert data["failedRowsPercentage"] == 30.0
        assert data["maxBound"] == 100
        assert data["sampleData"]["rows"] == [[None]]
        assert "incidentId" not in data
        assert "timestamp" not in data

    def test_legacy_result_data_preserved(self):
        data = trs._extract_result_data({"resultData": {"rows": 100}})
        assert data == {"resultData": {"rows": 100}}

    def test_readback_spreads_fields_and_om_keys(self):
        row = MagicMock()
        row.id = "r1"
        row.case_fqn = "svc.db.schema.case_x"
        row.timestamp = TS
        row.status = "Failed"
        row.tester = "executor"
        row.result_data = {"testResultValue": [{"name": "nullCount", "value": "3"}]}
        result = trs._result_to_dict(row)
        assert result["testCaseFQN"] == "svc.db.schema.case_x"
        assert result["caseFQN"] == "svc.db.schema.case_x"
        assert result["testCaseStatus"] == "Failed"
        assert result["status"] == "Failed"
        assert result["testResultValue"] == [{"name": "nullCount", "value": "3"}]


@pytest.mark.unit
class TestPutResultSideEffects:
    async def _run_put(self, monkeypatch, *, status, open_state_id, existing=None):
        monkeypatch.setattr(trs, "require_case_by_fqn", AsyncMock(return_value=_case()))
        monkeypatch.setattr(
            trs, "_open_incident_state_id", AsyncMock(return_value=open_state_id)
        )
        sync = AsyncMock()
        monkeypatch.setattr(trs, "_sync_case_summary", sync)
        session = _session(first=existing)
        result = await trs.put_result(
            session, "svc.db.schema.case_x", {"testCaseStatus": status, "failedRows": 3}
        )
        return session, result, sync

    async def test_invalid_status_rejected(self, monkeypatch):
        monkeypatch.setattr(trs, "require_case_by_fqn", AsyncMock(return_value=_case()))
        with pytest.raises(ValueError, match="非法结果状态"):
            await trs.put_result(_session(), "svc.db.schema.case_x", {"status": "Bogus"})

    async def test_failed_creates_new_incident_and_backfills(self, monkeypatch):
        session, result, _sync = await self._run_put(
            monkeypatch, status="Failed", open_state_id=None
        )
        added = [call.args[0] for call in session.add.call_args_list]
        incidents = [a for a in added if isinstance(a, OmIncidentStatus)]
        assert len(incidents) == 1
        assert incidents[0].state == "New"
        assert result["incidentId"] == str(incidents[0].state_id)

    async def test_failed_reuses_open_incident(self, monkeypatch):
        session, result, _sync = await self._run_put(
            monkeypatch, status="Failed", open_state_id="sid-open"
        )
        added = [call.args[0] for call in session.add.call_args_list]
        assert not any(isinstance(a, OmIncidentStatus) for a in added)
        assert result["incidentId"] == "sid-open"

    async def test_success_clears_sample_and_resolves_open(self, monkeypatch):
        session, result, _sync = await self._run_put(
            monkeypatch, status="Success", open_state_id="sid-open"
        )
        added = [call.args[0] for call in session.add.call_args_list]
        resolved = [a for a in added if isinstance(a, OmIncidentStatus)]
        assert len(resolved) == 1
        assert resolved[0].state == "Resolved"
        assert "incidentId" not in result

    async def test_success_without_open_incident_no_resolve_row(self, monkeypatch):
        session, _result, _sync = await self._run_put(
            monkeypatch, status="Success", open_state_id=None
        )
        added = [call.args[0] for call in session.add.call_args_list]
        assert not any(isinstance(a, OmIncidentStatus) for a in added)

    async def test_upsert_overwrite_keeps_same_row_id(self, monkeypatch):
        existing = MagicMock()
        existing.id = "row-1"
        existing.status = "Success"
        session, result, _sync = await self._run_put(
            monkeypatch, status="Failed", open_state_id=None, existing=existing
        )
        assert result["id"] == "row-1"
        assert result["status"] == "Failed"


@pytest.mark.unit
class TestCaseSummarySync:
    async def test_summary_written_without_version_bump(self, monkeypatch):
        case = _case(payload={"name": "case_x"})
        monkeypatch.setattr(trs, "EntityRepository", lambda spec: _FakeRepo(case))
        session = AsyncMock()
        await trs._sync_case_summary(session, case.fully_qualified_name, "Failed", TS)
        assert case.payload["testCaseResultSummary"]["status"] == "Failed"
        assert case.payload["testCaseResultSummary"]["timestamp"] == TS.isoformat()
        assert str(case.version) == "0.1"
        session.flush.assert_awaited_once()

    async def test_missing_case_skipped(self, monkeypatch):
        monkeypatch.setattr(trs, "EntityRepository", lambda spec: _FakeRepo(None))
        session = AsyncMock()
        await trs._sync_case_summary(session, "svc.db.ghost", "Failed", TS)
        session.flush.assert_not_awaited()


@pytest.mark.unit
class TestFailedRowsSampleGate:
    async def _call(self, monkeypatch, latest):
        entity = _case()
        repo = MagicMock()
        repo.require_by_id = AsyncMock(return_value=entity)
        monkeypatch.setattr(adpc, "_test_case_repo", repo)
        monkeypatch.setattr(trs, "latest_result", AsyncMock(return_value=latest))
        put = AsyncMock()
        monkeypatch.setattr(adpc.sample_data_store, "put", put)
        return put, await adpc.put_failed_rows_sample("case-1", {"rows": []}, AsyncMock())

    async def test_gate_rejects_when_no_result(self, monkeypatch):
        with pytest.raises(HTTPException) as exc_info:
            await self._call(monkeypatch, None)
        assert exc_info.value.status_code == 400

    async def test_gate_rejects_when_success(self, monkeypatch):
        with pytest.raises(HTTPException) as exc_info:
            await self._call(monkeypatch, {"status": "Success"})
        assert exc_info.value.status_code == 400

    async def test_gate_passes_when_failed(self, monkeypatch):
        put, body = await self._call(monkeypatch, {"status": "Failed"})
        put.assert_awaited_once()
        assert body == {"rows": []}
