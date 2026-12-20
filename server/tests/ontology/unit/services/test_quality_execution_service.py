"""C4 内置执行器单元测试（2.5，桩连接）：validator 映射与参数化 SQL、
执行链（通过/失败样本/不支持类型/连接不可达）、execute 控制器租户开关门控
"""

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import EntityNotFoundError
from ontology.controllers.quality import quality_controller as qc
from ontology.services.quality import quality_execution_service as qes
from ontology.services.quality import test_result_service as trs
from ontology.services.entity.feature_flags import FeatureDisabledError

TS = datetime(2026, 9, 27, 8, 0, tzinfo=UTC)


class _Record(tuple):
    """asyncpg Record 桩：索引取值 + keys()"""

    def keys(self):
        return self._keys

    def __new__(cls, values, keys):
        record = super().__new__(cls, values)
        record._keys = keys
        return record


class _FakeConn:
    def __init__(self, rows=None, failure_rows=None):
        self.rows = rows or []
        self.failure_rows = failure_rows or []
        self.queries: list[tuple] = []
        self.closed = False

    async def fetch(self, sql, *params):
        self.queries.append((sql, params))
        if "LIMIT" in sql:
            return self.failure_rows
        return self.rows

    async def close(self):
        self.closed = True


def _case(payload: dict) -> MagicMock:
    case = MagicMock()
    case.id = "case-1"
    case.fully_qualified_name = "suite.case_x"
    case.payload = payload
    return case


TABLE_FQN = "svc.db.public.orders"
CASE_PAYLOAD = {
    "testDefinition": "tableRowCountToEqual",
    "entityLink": f"<#E::table::{TABLE_FQN}>",
    "parameterValues": {"value": 10},
}
SERVICE_PAYLOAD = {
    "serviceType": "Postgres",
    "connection": {
        "config": {
            "type": "Postgres",
            "hostPort": "pg:5432",
            "username": "u",
            "password": "p",
            "database": "src",
        }
    },
}


def _stub_env(monkeypatch, *, case=None, service_payload=None, conn=None):
    case = case or _case(CASE_PAYLOAD)
    table = MagicMock()
    service = MagicMock()
    service.payload = service_payload if service_payload is not None else SERVICE_PAYLOAD
    monkeypatch.setattr(qes, "_require_case", AsyncMock(return_value=case))
    monkeypatch.setattr(qes, "_get_table", AsyncMock(return_value=table))
    monkeypatch.setattr(
        qes, "_get_database_service", AsyncMock(return_value=service)
    )
    monkeypatch.setattr(qes, "_connect_pg", AsyncMock(return_value=conn or _FakeConn()))
    sample_put = AsyncMock()
    monkeypatch.setattr(qes.sample_data_store, "put", sample_put)
    put_result = AsyncMock(return_value={"id": "r1", "status": "Success"})
    monkeypatch.setattr(trs, "put_result", put_result)
    return case, sample_put, put_result


@pytest.mark.unit
class TestValidatorMapping:
    def test_unsupported_definition_rejected(self):
        with pytest.raises(qes.ExecutionUnsupportedError, match="不支持的定义类型"):
            qes.build_validator("columnValueMeanToBeBetween", {}, TABLE_FQN)

    def test_not_null_plan_uses_quoted_identifier_and_bound_values(self):
        plan = qes.build_validator(
            "columnValuesToBeNotNull", {"columnName": "note"}, TABLE_FQN
        )
        assert '"note" IS NULL' in plan.sql
        assert '"public"."orders"' in plan.sql
        assert plan.params == []

    def test_invalid_identifier_rejected(self):
        with pytest.raises(qes.ExecutionUnsupportedError, match="非法 identifier"):
            qes.build_validator(
                "columnValuesToBeNotNull", {"columnName": "a; drop table"}, TABLE_FQN
            )

    def test_regex_value_is_bound_parameter(self):
        plan = qes.build_validator(
            "columnValuesToMatchRegex", {"columnName": "code", "regex": "^A.*"}, TABLE_FQN
        )
        assert '"code" ~ $1' in plan.sql
        assert plan.params == ["^A.*"]

    def test_in_set_values_are_bound_parameters(self):
        plan = qes.build_validator(
            "columnValuesToBeInSet",
            {"columnName": "status", "allowedValues": ["a", "b"]},
            TABLE_FQN,
        )
        assert '::text NOT IN ($1, $2)' in plan.sql
        assert plan.params == ["a", "b"]
        assert plan.failure_params == ["a", "b"]

    def test_supported_families_have_plans(self):
        cases = [
            ("tableRowCountToEqual", {"value": 1}),
            ("tableRowCountToBeBetween", {"minValue": 1}),
            ("tableColumnCountToEqual", {"columnCount": 3}),
            ("tableColumnCountToBeBetween", {"minColumnCount": 1, "maxColumnCount": 9}),
            ("tableColumnNameToExist", {"columnName": "id"}),
            ("tableColumnToMatchSet", {"columnNames": ["id"]}),
            ("columnValuesMissingCount", {"columnName": "note", "missingValues": ["-"]}),
            ("columnValuesToBeUnique", {"columnName": "id"}),
            ("columnValuesToBeBetween", {"columnName": "n", "minValue": 0, "maxValue": 1}),
            ("columnValueMinToBeBetween", {"columnName": "n", "minValue": 0}),
            ("columnValueMaxToBeBetween", {"columnName": "n", "maxValue": 9}),
            ("columnValuesToNotMatchRegex", {"columnName": "code", "regex": "^x"}),
            ("columnValuesToBeNotInSet", {"columnName": "s", "forbiddenValues": ["bad"]}),
        ]
        for name, params in cases:
            plan = qes.build_validator(name, params, TABLE_FQN)
            assert plan.sql, name


@pytest.mark.unit
class TestExecuteFlow:
    async def test_success_path_no_sample(self, monkeypatch):
        conn = _FakeConn(rows=[_Record((10,), ["count"])])
        case, sample_put, put_result = _stub_env(monkeypatch, conn=conn)

        result = await qes.execute_test_case(AsyncMock(), case.id, timestamp=TS)

        assert result["status"] == "Success"
        assert result["executedBy"] == qes.EXECUTOR_NAME
        body = put_result.await_args.args[2]
        assert body["testCaseStatus"] == "Success"
        assert body["testResultValue"] == [{"name": "rowCount", "value": "10"}]
        assert "sampleData" not in body
        assert "passedRows" not in body
        sample_put.assert_not_awaited()
        assert conn.closed

    async def test_failed_not_null_writes_sample_and_side_effect_chain(self, monkeypatch):
        conn = _FakeConn(
            rows=[_Record((10, 3), ["total", "failed"])],
            failure_rows=[_Record((1, None), ["id", "note"])],
        )
        case, sample_put, put_result = _stub_env(
            monkeypatch,
            case=_case(
                {
                    "testDefinition": "columnValuesToBeNotNull",
                    "entityLink": f"<#E::table::{TABLE_FQN}>",
                    "parameterValues": {"columnName": "note"},
                }
            ),
            conn=conn,
        )

        session = AsyncMock()
        await qes.execute_test_case(session, case.id, timestamp=TS)

        body = put_result.await_args.args[2]
        assert body["testCaseStatus"] == "Failed"
        assert body["testResultValue"] == [{"name": "nullCount", "value": "3"}]
        assert body["passedRows"] == 7
        assert body["failedRows"] == 3
        assert body["passedRowsPercentage"] == 70.0
        assert body["failedRowsPercentage"] == 30.0
        assert body["sampleData"] == {"columns": ["id", "note"], "rows": [[1, None]]}
        sample_put.assert_awaited_once_with(
            session, "testCase", "suite.case_x", body["sampleData"]
        )

    async def test_missing_entity_link_rejected(self, monkeypatch):
        case, _put, _pr = _stub_env(
            monkeypatch, case=_case({"testDefinition": "tableRowCountToEqual"})
        )
        with pytest.raises(qes.ExecutionUnsupportedError, match="entityLink"):
            await qes.execute_test_case(AsyncMock(), case.id)

    async def test_non_table_entity_link_rejected(self, monkeypatch):
        case, _put, _pr = _stub_env(
            monkeypatch,
            case=_case(
                {
                    "testDefinition": "tableRowCountToEqual",
                    "entityLink": "<#E::topic::svc.mq.events>",
                }
            ),
        )
        with pytest.raises(qes.ExecutionUnsupportedError, match="仅支持 table"):
            await qes.execute_test_case(AsyncMock(), case.id)

    async def test_unsupported_service_type_rejected_before_connect(self, monkeypatch):
        conn_factory = AsyncMock()
        case, _put, _pr = _stub_env(
            monkeypatch, service_payload={"serviceType": "Mysql", "connection": {}}
        )
        monkeypatch.setattr(qes, "_connect_pg", conn_factory)
        with pytest.raises(qes.ExecutionUnsupportedError, match="不支持的服务类型"):
            await qes.execute_test_case(AsyncMock(), case.id)
        conn_factory.assert_not_awaited()

    async def test_missing_table_404(self, monkeypatch):
        monkeypatch.setattr(qes, "_require_case", AsyncMock(return_value=_case(CASE_PAYLOAD)))
        monkeypatch.setattr(qes, "_get_table", AsyncMock(return_value=None))
        with pytest.raises(EntityNotFoundError, match="table 不存在"):
            await qes.execute_test_case(AsyncMock(), "case-1")

    async def test_missing_service_404(self, monkeypatch):
        monkeypatch.setattr(qes, "_require_case", AsyncMock(return_value=_case(CASE_PAYLOAD)))
        monkeypatch.setattr(qes, "_get_table", AsyncMock(return_value=MagicMock()))
        monkeypatch.setattr(qes, "_get_database_service", AsyncMock(return_value=None))
        with pytest.raises(EntityNotFoundError, match="databaseService 不存在"):
            await qes.execute_test_case(AsyncMock(), "case-1")

    async def test_connection_failure_maps_to_value_error(self, monkeypatch):
        async def _refused(*args, **kwargs):
            raise OSError("refused")

        monkeypatch.setattr(qes.asyncpg, "connect", _refused)
        with pytest.raises(ValueError, match="源库连接失败"):
            await qes._connect_pg({"hostPort": "pg:5432", "database": "d"})

    async def test_connection_config_parsed(self, monkeypatch):
        connect = AsyncMock()
        monkeypatch.setattr(qes.asyncpg, "connect", connect)
        await qes._connect_pg(
            {
                "hostPort": "pg.example:5433",
                "username": "u",
                "password": "p",
                "database": "src",
                "authType": {
                    "usernamePassword": {"username": "au", "password": "ap"}
                },
            }
        )
        kwargs = connect.await_args.kwargs
        assert kwargs["host"] == "pg.example"
        assert kwargs["port"] == 5433
        assert kwargs["user"] == "au"
        assert kwargs["password"] == "ap"
        assert kwargs["server_settings"] == {
            "statement_timeout": str(qes.STATEMENT_TIMEOUT_MS)
        }

    async def test_auth_type_password_preferred_fallback_top_level(self, monkeypatch):
        connect = AsyncMock()
        monkeypatch.setattr(qes.asyncpg, "connect", connect)
        await qes._connect_pg(
            {"hostPort": "pg", "username": "u", "password": "p", "database": "d"}
        )
        assert connect.await_args.kwargs["user"] == "u"


@pytest.mark.unit
class TestExecuteController:
    @staticmethod
    def _target_stub(service_type: str):
        from types import SimpleNamespace

        return SimpleNamespace(
            service_type=service_type,
            table_fqn="svc.db.public.orders",
            service=SimpleNamespace(payload={"serviceType": service_type.upper()}),
        )

    def _resolve_stub(self, monkeypatch, service_type: str):
        resolve = AsyncMock(return_value=self._target_stub(service_type))
        monkeypatch.setattr(qc.qvr, "resolve_execution_target", resolve)
        return resolve

    async def test_flag_disabled_maps_403(self, monkeypatch):
        async def _deny(session, key):
            raise FeatureDisabledError("功能未启用")

        monkeypatch.setattr(qc, "require_flag", _deny)
        with pytest.raises(HTTPException) as exc_info:
            await qc.execute_test_case("case-1", session=AsyncMock())
        assert exc_info.value.status_code == 403

    async def test_success_returns_result_payload(self, monkeypatch):
        monkeypatch.setattr(qc, "require_flag", AsyncMock())
        self._resolve_stub(monkeypatch, "postgres")
        execute = AsyncMock(
            return_value={"id": "r1", "status": "Success", "executedBy": "x"}
        )
        monkeypatch.setattr(qc.qes, "execute_test_case", execute)
        session = AsyncMock()
        response = await qc.execute_test_case("case-1", session=session)
        body = json.loads(response.body)
        assert body["code"] == 200
        assert body["msg"] == "OK"
        assert body["data"]["executedBy"] == "x"
        session.commit.assert_awaited_once()

    async def test_unsupported_maps_400(self, monkeypatch):
        monkeypatch.setattr(qc, "require_flag", AsyncMock())
        self._resolve_stub(monkeypatch, "postgres")

        async def _bad(session, entity_id):
            raise qes.ExecutionUnsupportedError("不支持的定义类型")

        monkeypatch.setattr(qc.qes, "execute_test_case", _bad)
        with pytest.raises(HTTPException) as exc_info:
            await qc.execute_test_case("case-1", session=AsyncMock())
        assert exc_info.value.status_code == 400

    async def test_missing_case_maps_404(self, monkeypatch):
        monkeypatch.setattr(qc, "require_flag", AsyncMock())

        async def _missing(session, entity_id):
            raise EntityNotFoundError("测试用例不存在: case-1")

        monkeypatch.setattr(qc.qvr, "resolve_execution_target", _missing)
        with pytest.raises(HTTPException) as exc_info:
            await qc.execute_test_case("case-1", session=AsyncMock())
        assert exc_info.value.status_code == 404

    # —— C5 6.1 分派语义：非 postgres → vendor 链，postgres → 内置零改动 ——

    async def test_non_postgres_dispatches_to_vendor_runner(self, monkeypatch):
        monkeypatch.setattr(qc, "require_flag", AsyncMock())
        self._resolve_stub(monkeypatch, "sqlite")
        builtin = AsyncMock()
        monkeypatch.setattr(qc.qes, "execute_test_case", builtin)
        ensure = AsyncMock(return_value={"id": "s1", "type": "testSuite", "name": "x"})
        monkeypatch.setattr(qc.qvr, "ensure_suite_linkage", ensure)
        from framework.clients import metadata_ingestion_client as mic

        vendor = AsyncMock(return_value={"executedBy": "ontology-vendor-runner"})
        monkeypatch.setattr(
            mic.MetadataIngestionClient, "run_test_suite_workflow", vendor
        )
        session = AsyncMock()

        response = await qc.execute_test_case("case-1", session=session)
        body = json.loads(response.body)

        assert body["data"]["executedBy"] == "ontology-vendor-runner"
        builtin.assert_not_awaited()
        ensure.assert_awaited_once()
        # 前置装配先落库（vendor sink 经 HTTP 回读），vendor 执行后再收口
        assert session.commit.await_count == 2

    async def test_missing_connector_dependency_maps_400_with_hint(self, monkeypatch):
        from metadata_ingestion.connector_registry import MissingDependencyError

        monkeypatch.setattr(qc, "require_flag", AsyncMock())
        self._resolve_stub(monkeypatch, "clickhouse")
        monkeypatch.setattr(qc.qvr, "ensure_suite_linkage", AsyncMock())

        from framework.clients import metadata_ingestion_client as mic

        async def _missing_connector(self, **kwargs):
            connector = kwargs["connector"]
            raise MissingDependencyError(
                f"连接器 {connector} 缺少依赖: clickhouse_connect；"
                f"安装: uv sync --group metadata-ingestion-{connector}"
            )

        monkeypatch.setattr(
            mic.MetadataIngestionClient, "run_test_suite_workflow", _missing_connector
        )
        with pytest.raises(HTTPException) as exc_info:
            await qc.execute_test_case("case-1", session=AsyncMock())
        assert exc_info.value.status_code == 400
        assert "uv sync --group metadata-ingestion-clickhouse" in exc_info.value.detail

    async def test_missing_bot_pat_maps_400_with_guidance(self, monkeypatch):
        from metadata_ingestion.services.workflow_config_builder import WorkflowConfigError

        monkeypatch.setattr(qc, "require_flag", AsyncMock())
        self._resolve_stub(monkeypatch, "mysql")
        monkeypatch.setattr(qc.qvr, "ensure_suite_linkage", AsyncMock())

        from framework.clients import metadata_ingestion_client as mic

        async def _no_pat(self, **kwargs):
            raise WorkflowConfigError(
                "未配置 bot PAT：请在服务账号页签发 PAT，并填入所属服务的 connection.botPat"
            )

        monkeypatch.setattr(
            mic.MetadataIngestionClient, "run_test_suite_workflow", _no_pat
        )
        with pytest.raises(HTTPException) as exc_info:
            await qc.execute_test_case("case-1", session=AsyncMock())
        assert exc_info.value.status_code == 400
        assert "PAT" in exc_info.value.detail
