"""vendor 契约读面转换单元测试（C5 任务 6.1/6.2）

平台原生 payload（parameterValues dict、testDefinition 名字符串、
basicEntityReference FQN、entityType 小写）→ OM 2.x 实体契约形态
（EntityReference 富引用、列表参数、大写枚举、testPlatforms 注入）。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.controllers.quality import test_defs_controller as tdc

contract = tdc.data_quality_contract_router
from ontology.entities import TEST_CASE_SPEC

TABLE_FQN = "svc.db.public.orders"
SUITESPEC = "testSuite-spec"


def _patch_repo(monkeypatch, **rows):
    """按 spec 类型 + 关键字分派 get_by_fqn/get_by_id（table/definition/suite）"""
    from ontology.entities import (
    ASSET_SPECS,
    TEST_DEFINITION_SPEC,
    TEST_SUITE_SPEC,
)
    from metadata_ingestion.entities import SERVICE_SPECS

    fqn_map = {
        id(ASSET_SPECS["table"]): rows.get("table_by_fqn"),
        id(TEST_DEFINITION_SPEC): rows.get("definition_by_fqn"),
        id(TEST_SUITE_SPEC): rows.get("suite_by_fqn"),
        id(SERVICE_SPECS["databaseService"]): rows.get("service_by_fqn"),
    }
    id_map = {
        id(ASSET_SPECS["table"]): rows.get("table_by_id"),
        id(TEST_DEFINITION_SPEC): rows.get("definition_by_id"),
        id(TEST_SUITE_SPEC): rows.get("suite_by_id"),
    }

    async def fake_get_by_fqn(self, session, fqn, **kwargs):
        return fqn_map.get(id(self.spec))

    async def fake_get_by_id(self, session, entity_id, **kwargs):
        return id_map.get(id(self.spec))

    monkeypatch.setattr(tdc.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(tdc.EntityRepository, "get_by_id", fake_get_by_id)


@pytest.mark.unit
class TestParamValues:
    def test_dict_params_to_list(self):
        assert tdc._param_values_list({"value": 10, "columnName": "note"}) == [
            {"name": "value", "value": "10"},
            {"name": "columnName", "value": "note"},
        ]

    def test_list_params_normalized(self):
        assert tdc._param_values_list([{"name": "value", "value": 3}]) == [
            {"name": "value", "value": "3"}
        ]

    def test_none_params(self):
        assert tdc._param_values_list(None) == []


@pytest.mark.unit
class TestCaseToVendorContract:
    async def test_full_transform(self, monkeypatch):
        definition = SimpleNamespace(
            id="def-1",
            name="tableRowCountToEqual",
            fully_qualified_name="tableRowCountToEqual",
        )
        suite = SimpleNamespace(
            id="suite-1",
            name=f"{TABLE_FQN}.testSuite",
            fully_qualified_name=f"{TABLE_FQN}.testSuite",
        )
        _patch_repo(monkeypatch, definition_by_fqn=definition)
        case = SimpleNamespace(
            id="case-1",
            name="case_x",
            fully_qualified_name=f"{TABLE_FQN}.testSuite.case_x",
            version=0.1,
            deleted=False,
            payload={
                "testDefinition": "tableRowCountToEqual",
                "entityLink": f"<#E::table::{TABLE_FQN}>",
                "parameterValues": {"value": 10},
                "testCaseResultSummary": {"status": "Failed", "timestamp": "t"},
            },
        )
        body = await tdc._case_to_vendor_contract(AsyncMock(), case, suite)
        assert body["id"] == "case-1"
        assert body["entityLink"] == f"<#E::table::{TABLE_FQN}>"
        assert body["entityFQN"] == TABLE_FQN
        assert body["testDefinition"] == {
            "id": "def-1",
            "type": "testDefinition",
            "name": "tableRowCountToEqual",
            "fullyQualifiedName": "tableRowCountToEqual",
        }
        assert body["testSuite"]["id"] == "suite-1"
        assert body["parameterValues"] == [{"name": "value", "value": "10"}]
        assert body["testCaseStatus"] == "Failed"

    async def test_missing_definition_keeps_case_valid(self, monkeypatch):
        _patch_repo(monkeypatch)
        case = SimpleNamespace(
            id="case-1",
            name="case_x",
            fully_qualified_name=f"{TABLE_FQN}.testSuite.case_x",
            version=0.1,
            deleted=False,
            payload={"entityLink": f"<#E::table::{TABLE_FQN}>"},
        )
        body = await tdc._case_to_vendor_contract(AsyncMock(), case, None)
        assert "testDefinition" not in body
        assert "testSuite" not in body
        assert "testCaseStatus" not in body


@pytest.mark.unit
class TestListContractEndpoint:
    async def test_suite_scoped_list(self, monkeypatch):
        suite = SimpleNamespace(
            id="suite-1",
            name=f"{TABLE_FQN}.testSuite",
            fully_qualified_name=f"{TABLE_FQN}.testSuite",
        )
        case = SimpleNamespace(
            id="case-1",
            name="case_x",
            fully_qualified_name=f"{TABLE_FQN}.testSuite.case_x",
            version=0.1,
            deleted=False,
            payload={
                "testDefinition": "tableRowCountToEqual",
                "entityLink": f"<#E::table::{TABLE_FQN}>",
                "parameterValues": {"value": 10},
            },
        )
        _patch_repo(monkeypatch, suite_by_id=suite, definition_by_fqn=None)

        async def fake_list(session, suite_id, limit, offset, include_deleted):
            assert suite_id == "suite-1"
            return [case], 1

        monkeypatch.setattr(tdc, "_list_cases_of_suite", fake_list)
        monkeypatch.setattr(tdc, "build_paging", lambda **kw: {"total": kw["total"]})
        body = await tdc.list_test_cases_vendor_contract(
            AsyncMock(), testSuiteId="suite-1"
        )
        assert body["paging"] == {"total": 1}
        assert body["data"][0]["testSuite"]["id"] == "suite-1"

    async def test_unknown_suite_404(self, monkeypatch):
        _patch_repo(monkeypatch)
        with pytest.raises(HTTPException) as exc_info:
            await tdc.list_test_cases_vendor_contract(
                AsyncMock(), testSuiteId="ghost"
            )
        assert exc_info.value.status_code == 404


@pytest.mark.unit
class TestSuiteContractEndpoint:
    async def test_basic_ref_enriched_to_table(self, monkeypatch):
        table = SimpleNamespace(
            id="t1", name="orders", fully_qualified_name=TABLE_FQN
        )
        suite = SimpleNamespace(
            id="suite-1",
            name=f"{TABLE_FQN}.testSuite",
            fully_qualified_name=f"{TABLE_FQN}.testSuite",
            version=0.1,
            deleted=False,
            payload={"basicEntityReference": TABLE_FQN},
        )
        _patch_repo(monkeypatch, table_by_fqn=table, suite_by_id=suite)
        body = await tdc.get_test_suite_vendor_contract("suite-1", AsyncMock())
        assert body["basic"] is True
        assert body["basicEntityReference"] == {
            "id": "t1",
            "type": "table",
            "name": "orders",
            "fullyQualifiedName": TABLE_FQN,
        }

    async def test_missing_suite_404(self, monkeypatch):
        _patch_repo(monkeypatch)
        with pytest.raises(HTTPException):
            await tdc.get_test_suite_vendor_contract("ghost", AsyncMock())


@pytest.mark.unit
class TestDefinitionContractEndpoint:
    async def test_table_definition_platforms_injected(self, monkeypatch):
        definition = SimpleNamespace(
            id="def-1",
            name="tableRowCountToEqual",
            fully_qualified_name="tableRowCountToEqual",
            version=0.1,
            deleted=False,
            payload={
                "entityType": "table",
                "name": "tableRowCountToEqual",
                "displayName": "Table Row Count",
                "parameterDefinition": [],
            },
        )
        _patch_repo(monkeypatch, definition_by_id=definition)
        body = await tdc.get_test_definition_vendor_contract("def-1", AsyncMock())
        assert body["entityType"] == "TABLE"
        assert body["testPlatforms"] == ["OpenMetadata"]
        assert "supportedDataTypes" not in body
        assert body["displayName"] == "Table Row Count"

    async def test_column_definition_supported_types_injected(self, monkeypatch):
        definition = SimpleNamespace(
            id="def-2",
            name="columnValuesToBeNotNull",
            fully_qualified_name="columnValuesToBeNotNull",
            version=0.1,
            deleted=False,
            payload={"entityType": "column", "name": "columnValuesToBeNotNull"},
        )
        _patch_repo(monkeypatch, definition_by_id=definition)
        body = await tdc.get_test_definition_vendor_contract("def-2", AsyncMock())
        assert body["entityType"] == "COLUMN"
        assert "VARCHAR" in body["supportedDataTypes"]
        assert "BIGINT" in body["supportedDataTypes"]

    async def test_missing_definition_404(self, monkeypatch):
        _patch_repo(monkeypatch)
        with pytest.raises(HTTPException):
            await tdc.get_test_definition_vendor_contract("ghost", AsyncMock())

    async def test_definition_by_name_contract(self, monkeypatch):
        """vendor validator builder 走 get_by_name 取定义（name 路由契约形态）"""
        definition = SimpleNamespace(
            id="def-1",
            name="tableRowCountToEqual",
            fully_qualified_name="tableRowCountToEqual",
            version=0.1,
            deleted=False,
            payload={"entityType": "table", "name": "tableRowCountToEqual"},
        )
        _patch_repo(monkeypatch, definition_by_fqn=definition)
        body = await tdc.get_test_definition_by_name_vendor_contract(
            "tableRowCountToEqual", AsyncMock()
        )
        assert body["entityType"] == "TABLE"
        assert body["testPlatforms"] == ["OpenMetadata"]


@pytest.mark.asyncio
class TestDateHistogramRowsTermMapping:
    """date_histogram term 字段映射回归（2026-11-09 监视轮）

    _DATE_HISTOGRAM_SOURCES 的 term 过滤此前存 OM 字段名（testCaseStatus/
    testCaseResolutionStatusType），getattr(模型, OM 名) 必炸 → dataQuality
    看板聚合 500×6（AttributeError: no attribute 'testCaseStatus'）。
    映射改为 OM 名→模型列名字典后，terms 过滤按列名构造。
    """

    @staticmethod
    def _buckets():
        return [
            {"aggType": "date_histogram", "field": "timestamp"},
            {"aggType": "cardinality", "bucketName": "newIncidents",
             "field": "testCase.fullyQualifiedName"},
        ]

    @staticmethod
    def _session_with_capture(captured):
        from types import SimpleNamespace

        async def fake_execute(stmt):
            captured["stmt"] = stmt
            row = SimpleNamespace(
                day=SimpleNamespace(timestamp=lambda tz=None: 0.0), cnt=3
            )
            return SimpleNamespace(all=lambda: [row])

        return SimpleNamespace(execute=fake_execute)

    async def test_case_status_term_maps_to_status_column(self):
        from ontology.controllers.quality import om_alias_controller as alias
        from ontology.models.quality import OmTestCaseResult

        assert not hasattr(OmTestCaseResult, "testCaseStatus")
        captured = {}
        rows = await alias._date_histogram_rows(
            self._session_with_capture(captured), self._buckets(), "testCaseResult",
            terms={"testCaseStatus": "Failed"}, rng=(1793548800000, 1794239999999),
        )
        assert "Failed" in str(captured["stmt"].compile().params)
        assert "om_test_case_result.status" in str(captured["stmt"])
        assert rows == [{"key": 0, "newIncidents": 3}]

    async def test_incident_status_term_maps_to_state_column(self):
        from ontology.controllers.quality import om_alias_controller as alias
        from ontology.models.quality import OmIncidentStatus

        assert not hasattr(OmIncidentStatus, "testCaseResolutionStatusType")
        captured = {}
        rows = await alias._date_histogram_rows(
            self._session_with_capture(captured), self._buckets(),
            "testCaseResolutionStatus",
            terms={"testCaseResolutionStatusType": "New"}, rng=None,
        )
        assert "New" in str(captured["stmt"].compile().params)
        assert "om_incident_status.state" in str(captured["stmt"])
        assert rows == [{"key": 0, "newIncidents": 3}]
