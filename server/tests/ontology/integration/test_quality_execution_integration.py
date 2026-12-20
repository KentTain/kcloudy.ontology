"""C4 质量执行态集成测试（真库，任务组 1-5）

覆盖：结果全字段回读、Failed 建/复用 incident、Success 清样本收口、
payload 状态摘要同步（不递增版本）、failedRowsSample Failed 门控、
execute 内置执行器真库源路径、logical/basic 套件挂摘、executionSummary、
profiler 批次产出。
itest 专用租户（itest-qcx-*）用后清理。
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.models.asset import OmAssetEntity
from ontology.models.quality import TestCaseEntity as CaseEntityModel
from ontology.models.quality import TestSuiteEntity
from ontology.models.quality import OmIncidentStatus, OmTestCaseResult
from ontology.services.quality import test_result_service as trs
from ontology.services.entity.data_plane_store import sample_data_store

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-qcx-a"
TENANT_B = "itest-qcx-b"

_SQL_TABLES = (
    "om_test_case_result",
    "om_incident_status",
    "om_dimension_result",
    "om_sample_data",
    "om_profile",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
    "om_asset_entity_version",
    "om_asset_entity",
)


@pytest_asyncio.fixture()
async def qcx_engine(postgres_engine):
    register_tenant_auto_filter()
    # 生产由 engine_pool 注册；测试引擎直建需补注册 before_insert 租户自动填充
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()
    async with postgres_engine.begin() as conn:
        for table in _SQL_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE 'itest-qcx%'")
            )
    yield postgres_engine
    async with postgres_engine.begin() as conn:
        for table in _SQL_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE 'itest-qcx%'")
            )


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    stub = AsyncMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(er, "event_publisher", stub)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


CASE_FQN = "svc.db.schema.case_not_null"


async def _create_case(engine, fqn: str = CASE_FQN, payload: dict | None = None):
    async with _session(engine) as session:
        case = CaseEntityModel(
            name=fqn.rsplit(".", 1)[-1],
            fully_qualified_name=fqn,
            tenant_id=TENANT_A,
            version=Decimal("0.1"),
            payload=payload or {},
        )
        session.add(case)
        await session.commit()
        return case


@pytest.mark.integration
@pytest.mark.asyncio
class TestResultFullFieldsAndSideEffects:
    async def test_full_fields_roundtrip(self, qcx_engine):
        """全字段落库与回读：OM CreateTestCaseResult 全字段 + testCaseFQN"""
        await _create_case(qcx_engine)
        session = _session(qcx_engine)
        body = {
            "timestamp": datetime(2026, 9, 27, 8, 0, tzinfo=UTC),
            "testCaseStatus": "Failed",
            "result": "3 null values found in column",
            "testResultValue": [{"name": "nullCount", "value": "3"}],
            "passedRows": 7,
            "failedRows": 3,
            "passedRowsPercentage": 70.0,
            "failedRowsPercentage": 30.0,
            "maxBound": 0,
            "minBound": 0,
            "sampleData": {"columns": ["id"], "rows": [[None]]},
        }
        put = await trs.put_result(session, CASE_FQN, body)
        await session.commit()

        latest = await trs.latest_result(session, CASE_FQN)
        assert latest["testCaseFQN"] == CASE_FQN
        assert latest["testCaseStatus"] == "Failed"
        assert latest["result"] == body["result"]
        assert latest["testResultValue"] == body["testResultValue"]
        assert latest["passedRows"] == 7
        assert latest["failedRows"] == 3
        assert latest["passedRowsPercentage"] == 70.0
        assert latest["failedRowsPercentage"] == 30.0
        assert latest["sampleData"] == body["sampleData"]
        assert put["id"] == latest["id"]

    async def test_failed_creates_incident_then_reuses(self, qcx_engine):
        """Failed 自动建 New incident 回填 incidentId；再次 Failed 复用同一开放 incident"""
        await _create_case(qcx_engine)
        session = _session(qcx_engine)
        first = await trs.put_result(
            session,
            CASE_FQN,
            {"timestamp": datetime(2026, 9, 27, 8, 0, tzinfo=UTC), "testCaseStatus": "Failed"},
        )
        await session.commit()
        assert first["incidentId"]

        second = await trs.put_result(
            session,
            CASE_FQN,
            {"timestamp": datetime(2026, 9, 27, 9, 0, tzinfo=UTC), "testCaseStatus": "Failed"},
        )
        await session.commit()
        assert second["incidentId"] == first["incidentId"]

        rows = (
            await session.execute(
                select(OmIncidentStatus).order_by(OmIncidentStatus.created_at.asc())
            )
        ).scalars().all()
        # 复用语义：不新产行，两次结果回指同一 stateId
        assert [row.state for row in rows] == ["New"]
        assert rows[0].state_id == first["incidentId"] == second["incidentId"]

    async def test_success_clears_sample_and_resolves_incident(self, qcx_engine):
        """Success 清失败样本（om_sample_data）+ 开放 incident 自动 Resolved"""
        await _create_case(qcx_engine)
        session = _session(qcx_engine)
        await sample_data_store.put(
            session, "testCase", CASE_FQN, {"columns": ["id"], "rows": [[None]]}
        )
        failed = await trs.put_result(
            session,
            CASE_FQN,
            {"timestamp": datetime(2026, 9, 27, 8, 0, tzinfo=UTC), "testCaseStatus": "Failed"},
        )
        await session.commit()
        record = await sample_data_store.get(session, "testCase", CASE_FQN)
        assert record is not None

        await trs.put_result(
            session,
            CASE_FQN,
            {"timestamp": datetime(2026, 9, 27, 9, 0, tzinfo=UTC), "testCaseStatus": "Success"},
        )
        await session.commit()
        assert await sample_data_store.get(session, "testCase", CASE_FQN) is None
        states = (
            await session.execute(
                select(OmIncidentStatus)
                .where(OmIncidentStatus.state_id == failed["incidentId"])
                .order_by(OmIncidentStatus.created_at.asc())
            )
        ).scalars().all()
        assert [row.state for row in states] == ["New", "Resolved"]

    async def test_summary_synced_without_version_bump(self, qcx_engine):
        """payload 最新状态摘要同步且用例实体版本不变"""
        case = await _create_case(qcx_engine)
        session = _session(qcx_engine)
        await trs.put_result(
            session,
            CASE_FQN,
            {
                "timestamp": datetime(2026, 9, 27, 8, 0, tzinfo=UTC),
                "testCaseStatus": "Failed",
            },
        )
        await session.commit()

        refreshed = (
            await session.execute(
                select(CaseEntityModel).where(CaseEntityModel.id == case.id)
            )
        ).scalars().one()
        assert refreshed.payload["testCaseResultSummary"]["status"] == "Failed"
        assert refreshed.version == Decimal("0.1")
        # 副作用不得产生新版本快照（直插用例本无版本行，同步后仍为 0）
        from ontology.models.quality import TestCaseEntityVersion

        versions = (
            await session.execute(
                select(TestCaseEntityVersion).where(TestCaseEntityVersion.entity_id == case.id)
            )
        ).scalars().all()
        assert len(versions) == 0

    async def test_invalid_status_400(self, qcx_engine):
        """非法状态值拒绝（ValueError → 控制器 400）"""
        await _create_case(qcx_engine)
        session = _session(qcx_engine)
        with pytest.raises(ValueError, match="非法结果状态"):
            await trs.put_result(session, CASE_FQN, {"testCaseStatus": "Bogus"})

    async def test_dimension_results_stored(self, qcx_engine):
        """body.dimensionResults 独立维度结果表存储"""
        await _create_case(qcx_engine)
        session = _session(qcx_engine)
        await trs.put_result(
            session,
            CASE_FQN,
            {
                "timestamp": datetime(2026, 9, 27, 8, 0, tzinfo=UTC),
                "testCaseStatus": "Success",
                "dimensionResults": [
                    {"dimension": "completeness", "score": 0.9},
                    {"name": "freshness", "score": 0.5},
                ],
            },
        )
        await session.commit()
        from ontology.models.quality import OmDimensionResult

        rows = (await session.execute(select(OmDimensionResult))).scalars().all()
        assert {row.dimension for row in rows} == {"completeness", "freshness"}
        assert rows[0].result_data == {}

    async def test_cross_tenant_case_rejected(self, qcx_engine):
        """跨租户用例写入拒绝（EntityNotFoundError 语义不回归）"""
        await _create_case(qcx_engine)
        TenantContext.set_tenant_id(TENANT_B)
        session = _session(qcx_engine)
        with pytest.raises(Exception, match="测试用例不存在"):
            await trs.put_result(
                session, CASE_FQN, {"testCaseStatus": "Success"}
            )


@pytest.mark.integration
@pytest.mark.asyncio
class TestFailedRowsSampleGate:
    async def test_gate_rejects_then_accepts_after_failed(self, qcx_engine):
        """门控：最新结果缺失/Success 时 400；Failed 后放行"""
        from fastapi import HTTPException

        from ontology.controllers.entity.asset_data_plane_controller import (
            put_failed_rows_sample,
        )

        case = await _create_case(qcx_engine)

        session = _session(qcx_engine)
        with pytest.raises(HTTPException) as exc_info:
            await put_failed_rows_sample(str(case.id), {"columns": [], "rows": []}, session)
        assert exc_info.value.status_code == 400

        await trs.put_result(
            session,
            CASE_FQN,
            {"timestamp": datetime(2026, 9, 27, 8, 0, tzinfo=UTC), "testCaseStatus": "Success"},
        )
        await session.commit()
        with pytest.raises(HTTPException) as exc_info:
            await put_failed_rows_sample(str(case.id), {"columns": [], "rows": []}, session)
        assert exc_info.value.status_code == 400

        await trs.put_result(
            session,
            CASE_FQN,
            {"timestamp": datetime(2026, 9, 27, 9, 0, tzinfo=UTC), "testCaseStatus": "Failed"},
        )
        await session.commit()
        body = await put_failed_rows_sample(
            str(case.id), {"columns": ["id"], "rows": [[None]]}, session
        )
        await session.commit()
        assert body["rows"] == [[None]]
        record = await sample_data_store.get(session, "testCase", CASE_FQN)
        assert record is not None

        # 最新结果翻 Success 后样本自动清理
        await trs.put_result(
            session,
            CASE_FQN,
            {"timestamp": datetime(2026, 9, 27, 10, 0, tzinfo=UTC), "testCaseStatus": "Success"},
        )
        await session.commit()
        assert await sample_data_store.get(session, "testCase", CASE_FQN) is None


# ------------------------------------------------------------------
# 2.x execute 内置执行器（真库源：开发库独立 schema 建演示表）
# ------------------------------------------------------------------

SOURCE_SCHEMA = "itest_qcx_src"
SOURCE_TABLE = "orders"
TABLE_FQN = f"qcx-src.db.{SOURCE_SCHEMA}.{SOURCE_TABLE}"


def _pg_conn_config(settings) -> dict:
    """从 sqlalchemy.url 反解 asyncpg 直连配置（测试源库 = 开发库）"""
    rest = settings.sqlalchemy.url.split("://", 1)[1]
    user_pass, _, host_db = rest.partition("@")
    user, _, password = user_pass.partition(":")
    host_port, _, database = host_db.partition("/")
    return {
        "hostPort": host_port,
        "username": user,
        "password": password,
        "database": database,
    }


@pytest_asyncio.fixture()
async def qcx_source(qcx_engine, integration_settings):
    """源库演示表：7 行 note，3 行 NULL；用后 DROP SCHEMA CASCADE"""
    async with qcx_engine.begin() as conn:
        await conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SOURCE_SCHEMA}"))
        await conn.execute(
            text(
                f"CREATE TABLE IF NOT EXISTS {SOURCE_SCHEMA}.{SOURCE_TABLE} "
                "(id int PRIMARY KEY, note text)"
            )
        )
        await conn.execute(
            text(
                f"INSERT INTO {SOURCE_SCHEMA}.{SOURCE_TABLE} (id, note) "
                "SELECT g, CASE WHEN g % 2 = 0 THEN NULL ELSE 'ok' END "
                f"FROM generate_series(1, 7) g "
                f"ON CONFLICT DO NOTHING"
            )
        )
    yield _pg_conn_config(integration_settings)
    async with qcx_engine.begin() as conn:
        await conn.execute(text(f"DROP SCHEMA IF EXISTS {SOURCE_SCHEMA} CASCADE"))


async def _create_service_and_table(engine, conn_config: dict, table_payload: dict | None = None):
    from ontology.models.asset import TableEntity
    from metadata_ingestion.models.service import ServiceEntity

    async with _session(engine) as session:
        session.add(
            ServiceEntity(
                name="qcx-src",
                fully_qualified_name="qcx-src",
                entity_type="databaseService",
                version=Decimal("0.1"),
                tenant_id=TENANT_A,
                payload={
                    "serviceType": "Postgres",
                    "connection": {"config": {"type": "Postgres", **conn_config}},
                },
            )
        )
        session.add(
            TableEntity(
                name=SOURCE_TABLE,
                fully_qualified_name=TABLE_FQN,
                version=Decimal("0.1"),
                tenant_id=TENANT_A,
                payload=table_payload or {},
            )
        )
        await session.commit()


@pytest.mark.integration
@pytest.mark.asyncio
class TestBuiltinExecutor:
    async def test_not_null_failure_produces_sample_and_incident(
        self, qcx_engine, qcx_source
    ):
        """非空校验 3 行 NULL：Failed + nullCount + 失败样本 + New incident + 摘要"""
        from ontology.models.quality import TestCaseEntityVersion

        from ontology.services.quality import quality_execution_service as qes

        await _create_service_and_table(qcx_engine, qcx_source)
        case_fqn = "qcx-suite.exec_not_null"
        case = await _create_case(
            qcx_engine,
            case_fqn,
            {
                "testDefinition": "columnValuesToBeNotNull",
                "entityLink": f"<#E::table::{TABLE_FQN}>",
                "parameterValues": {"columnName": "note"},
            },
        )
        session = _session(qcx_engine)
        result = await qes.execute_test_case(session, str(case.id))
        await session.commit()

        assert result["testCaseStatus"] == "Failed"
        assert result["testResultValue"] == [{"name": "nullCount", "value": "3"}]
        assert result["passedRows"] == 4
        assert result["failedRows"] == 3
        assert result["passedRowsPercentage"] == 57.1
        assert result["failedRowsPercentage"] == 42.9
        assert result["incidentId"]
        assert result["sampleData"]["rows"] and len(result["sampleData"]["rows"]) == 3

        record = await sample_data_store.get(session, "testCase", case_fqn)
        assert record is not None and len(record.rows["rows"]) == 3
        states = (
            await session.execute(
                select(OmIncidentStatus).where(
                    OmIncidentStatus.state_id == result["incidentId"]
                )
            )
        ).scalars().all()
        assert [row.state for row in states] == ["New"]

        refreshed = (
            await session.execute(
                select(CaseEntityModel).where(CaseEntityModel.id == case.id)
            )
        ).scalars().one()
        assert refreshed.payload["testCaseResultSummary"]["status"] == "Failed"
        versions = (
            await session.execute(
                select(TestCaseEntityVersion).where(
                    TestCaseEntityVersion.entity_id == case.id
                )
            )
        ).scalars().all()
        assert len(versions) == 0

    async def test_row_count_success_no_incident(self, qcx_engine, qcx_source):
        """行数相等通过：Success、无 incident、无失败样本"""
        from ontology.services.quality import quality_execution_service as qes

        await _create_service_and_table(qcx_engine, qcx_source)
        case = await _create_case(
            qcx_engine,
            "qcx-suite.exec_row_count",
            {
                "testDefinition": "tableRowCountToEqual",
                "entityLink": f"<#E::table::{TABLE_FQN}>",
                "parameterValues": {"value": 7},
            },
        )
        session = _session(qcx_engine)
        result = await qes.execute_test_case(session, str(case.id))
        await session.commit()

        assert result["testCaseStatus"] == "Success"
        assert result["testResultValue"] == [{"name": "rowCount", "value": "7"}]
        assert "incidentId" not in result and "sampleData" not in result
        states = (await session.execute(select(OmIncidentStatus))).scalars().all()
        assert states == []

    async def test_same_timestamp_overwrites(self, qcx_engine, qcx_source):
        """同 timestamp 重复执行：同结果行覆盖（upsert）"""
        from ontology.services.quality import quality_execution_service as qes

        await _create_service_and_table(qcx_engine, qcx_source)
        case = await _create_case(
            qcx_engine,
            "qcx-suite.exec_row_count",
            {
                "testDefinition": "tableRowCountToEqual",
                "entityLink": f"<#E::table::{TABLE_FQN}>",
                "parameterValues": {"value": 7},
            },
        )
        fixed = datetime(2026, 9, 27, 8, 0, tzinfo=UTC)
        session = _session(qcx_engine)
        first = await qes.execute_test_case(session, str(case.id), timestamp=fixed)
        second = await qes.execute_test_case(session, str(case.id), timestamp=fixed)
        await session.commit()

        assert first["id"] == second["id"]
        rows = (
            await session.execute(
                select(OmTestCaseResult).where(OmTestCaseResult.case_fqn == case.fully_qualified_name)
            )
        ).scalars().all()
        assert len(rows) == 1


# ------------------------------------------------------------------
# 3.x logical/basic 套件变体（design D3 双形态）
# ------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestSuiteVariants:
    async def _create_logical_suite(self, engine, name: str):
        from ontology.services.quality.quality_service import quality_service

        async with _session(engine) as session:
            suite = await quality_service.create_test_suite(session, {"name": name})
            await session.commit()
            return suite

    async def _create_case(
        self, engine, suite_fqn: str, name: str, extra: dict | None = None
    ):
        from ontology.services.quality.quality_service import quality_service

        async with _session(engine) as session:
            case = await quality_service.create_test_case(
                session, {"name": name, "testSuite": suite_fqn, **(extra or {})}
            )
            await session.commit()
            return case

    async def _list_cases(self, engine, test_suite_id: str | None):
        from ontology.controllers.quality.test_defs_controller import list_test_cases

        async with _session(engine) as session:
            return await list_test_cases(
                session,
                testSuiteId=test_suite_id,
                limit=10,
                offset=0,
                after=None,
                include=None,
                fields=None,
            )

    async def test_basic_suite_idempotent(self, qcx_engine, qcx_source):
        """basic 套件同表两次创建幂等返回同一套件（FQN={实体FQN}.testSuite）"""
        from ontology.services.quality.quality_service import quality_service

        await _create_service_and_table(qcx_engine, qcx_source)
        body = {"basicEntityReference": TABLE_FQN}
        async with _session(qcx_engine) as session:
            first = await quality_service.create_basic_test_suite(session, dict(body))
            await session.commit()
        async with _session(qcx_engine) as session:
            second = await quality_service.create_basic_test_suite(session, dict(body))
            await session.commit()

        assert second.id == first.id
        assert second.fully_qualified_name == f"{TABLE_FQN}.testSuite"
        async with _session(qcx_engine) as session:
            rows = (await session.execute(select(TestSuiteEntity))).scalars().all()
        assert len(rows) == 1

    async def test_logical_mount_unmount_flow(self, qcx_engine):
        """bulk 挂 2 摘 1：目标套件 2→1、原套件清空、重复摘除 404"""
        from ontology.services.quality.quality_service import quality_service

        suite_a = await self._create_logical_suite(qcx_engine, "qcx_logical_a")
        suite_b = await self._create_logical_suite(qcx_engine, "qcx_logical_b")
        case1 = await self._create_case(qcx_engine, suite_a.fully_qualified_name, "c1")
        case2 = await self._create_case(qcx_engine, suite_a.fully_qualified_name, "c2")

        async with _session(qcx_engine) as session:
            mounted = await quality_service.mount_logical_test_cases(
                session, str(suite_b.id), [str(case1.id), str(case2.id)]
            )
            await session.commit()
        assert len(mounted) == 2

        body = await self._list_cases(qcx_engine, str(suite_b.id))
        assert {c["fullyQualifiedName"] for c in body["data"]} == {
            case1.fully_qualified_name,
            case2.fully_qualified_name,
        }
        # payload.testSuite 覆盖语义：挂载后原套件成员清空
        body = await self._list_cases(qcx_engine, str(suite_a.id))
        assert body["data"] == []

        async with _session(qcx_engine) as session:
            await quality_service.unmount_logical_test_case(
                session, str(suite_b.id), str(case2.id)
            )
            await session.commit()

        body = await self._list_cases(qcx_engine, str(suite_b.id))
        assert [c["fullyQualifiedName"] for c in body["data"]] == [
            case1.fully_qualified_name
        ]

        with pytest.raises(EntityNotFoundError, match="未挂载"):
            async with _session(qcx_engine) as session:
                await quality_service.unmount_logical_test_case(
                    session, str(suite_b.id), str(case2.id)
                )

    async def test_basic_suite_aggregates_by_entity_link(self, qcx_engine, qcx_source):
        """basic 套件列用例按 entityLink 匹配聚合（D3 双形态 basic 分支）"""
        from ontology.services.quality.quality_service import quality_service

        await _create_service_and_table(qcx_engine, qcx_source)
        async with _session(qcx_engine) as session:
            suite = await quality_service.create_basic_test_suite(
                session, {"basicEntityReference": TABLE_FQN}
            )
            await session.commit()
        case1 = await self._create_case(
            qcx_engine,
            f"{TABLE_FQN}.testSuite",
            "c1",
            {"entityLink": f"<#E::table::{TABLE_FQN}>"},
        )
        case2 = await self._create_case(
            qcx_engine,
            f"{TABLE_FQN}.testSuite",
            "c2",
            {"entityLink": f"<#E::table::{TABLE_FQN}>"},
        )

        body = await self._list_cases(qcx_engine, str(suite.id))
        assert {c["fullyQualifiedName"] for c in body["data"]} == {
            case1.fully_qualified_name,
            case2.fully_qualified_name,
        }

    async def test_cross_tenant_suite_hidden(self, qcx_engine):
        """跨租户：B 租户查询 A 租户套件成员 → 404 不泄露"""
        from fastapi import HTTPException

        suite = await self._create_logical_suite(qcx_engine, "qcx_logical_hidden")
        TenantContext.set_tenant_id(TENANT_B)
        try:
            with pytest.raises(HTTPException) as exc_info:
                await self._list_cases(qcx_engine, str(suite.id))
            assert exc_info.value.status_code == 404
        finally:
            TenantContext.set_tenant_id(TENANT_A)


# ------------------------------------------------------------------
# 4.x executionSummary 读时聚合（design D4）
# ------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestExecutionSummary:
    async def _put_result(self, engine, case_fqn: str, ts: datetime, status: str):
        async with _session(engine) as session:
            await trs.put_result(
                session, case_fqn, {"timestamp": ts, "testCaseStatus": status}
            )
            await session.commit()

    async def _summary(self, engine, suite_id: str) -> dict:
        from ontology.controllers.quality.test_defs_controller import get_execution_summary

        async with _session(engine) as session:
            response = await get_execution_summary(testSuiteId=suite_id, session=session)
        return json.loads(response.body)["data"]

    async def test_summary_counts_latest_results(self, qcx_engine):
        """3 用例最新结果 Success/Failed/无 → total=3 success=1 failed=1 其余 0"""
        suite = await TestSuiteVariants()._create_logical_suite(qcx_engine, "qcx_sum_a")
        c1 = await TestSuiteVariants()._create_case(
            qcx_engine, suite.fully_qualified_name, "c1"
        )
        c2 = await TestSuiteVariants()._create_case(
            qcx_engine, suite.fully_qualified_name, "c2"
        )
        await TestSuiteVariants()._create_case(
            qcx_engine, suite.fully_qualified_name, "c3"
        )
        ts = datetime(2026, 9, 27, 8, 0, tzinfo=UTC)
        await self._put_result(qcx_engine, c1.fully_qualified_name, ts, "Success")
        await self._put_result(qcx_engine, c2.fully_qualified_name, ts, "Failed")

        summary = await self._summary(qcx_engine, str(suite.id))
        assert summary == {
            "success": 1,
            "failed": 1,
            "aborted": 0,
            "queued": 0,
            "total": 3,
        }

    async def test_summary_empty_suite_all_zero(self, qcx_engine):
        """空套件五计数全零"""
        suite = await TestSuiteVariants()._create_logical_suite(
            qcx_engine, "qcx_sum_empty"
        )
        summary = await self._summary(qcx_engine, str(suite.id))
        assert summary == {
            "success": 0,
            "failed": 0,
            "aborted": 0,
            "queued": 0,
            "total": 0,
        }

    async def test_summary_same_timestamp_overwrite_wins(self, qcx_engine):
        """同 timestamp 重写结果后聚合取覆盖值"""
        suite = await TestSuiteVariants()._create_logical_suite(qcx_engine, "qcx_sum_ov")
        case = await TestSuiteVariants()._create_case(
            qcx_engine, suite.fully_qualified_name, "c1"
        )
        ts = datetime(2026, 9, 27, 8, 0, tzinfo=UTC)
        await self._put_result(qcx_engine, case.fully_qualified_name, ts, "Failed")
        await self._put_result(qcx_engine, case.fully_qualified_name, ts, "Success")

        summary = await self._summary(qcx_engine, str(suite.id))
        assert summary["success"] == 1
        assert summary["failed"] == 0
        assert summary["total"] == 1

    async def test_summary_basic_suite_by_entity_link(self, qcx_engine, qcx_source):
        """basic 套件摘要按 entityLink 聚合成员（D4 双形态 basic 分支）"""
        from ontology.services.quality.quality_service import quality_service

        await _create_service_and_table(qcx_engine, qcx_source)
        async with _session(qcx_engine) as session:
            suite = await quality_service.create_basic_test_suite(
                session, {"basicEntityReference": TABLE_FQN}
            )
            await session.commit()
        c1 = await TestSuiteVariants()._create_case(
            qcx_engine,
            f"{TABLE_FQN}.testSuite",
            "c1",
            {"entityLink": f"<#E::table::{TABLE_FQN}>"},
        )
        await TestSuiteVariants()._create_case(
            qcx_engine,
            f"{TABLE_FQN}.testSuite",
            "c2",
            {"entityLink": f"<#E::table::{TABLE_FQN}>"},
        )
        await self._put_result(
            qcx_engine,
            c1.fully_qualified_name,
            datetime(2026, 9, 27, 8, 0, tzinfo=UTC),
            "Failed",
        )

        summary = await self._summary(qcx_engine, str(suite.id))
        assert summary == {
            "success": 0,
            "failed": 1,
            "aborted": 0,
            "queued": 0,
            "total": 2,
        }


# ------------------------------------------------------------------
# 5.x profiler 周期调度（design D2/D6）
# ------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
class TestProfiler:
    async def _run_profiling(self, engine) -> dict:
        from ontology.services.quality.profiler_service import run_profiling

        async with _session(engine) as session:
            result = await run_profiling(session)
            await session.commit()
        return result

    async def _profiles(self, engine):
        from ontology.models.entity_data_plane import OmProfile

        async with _session(engine) as session:
            return list(
                (await session.execute(select(OmProfile))).scalars().all()
            )

    async def test_enabled_table_profiled(self, qcx_engine, qcx_source):
        """启用配置表产出 table 级+逐列 column 级记录，profiled_at 批次统一且实体版本不变"""
        from ontology.models.asset import TableEntity
        from ontology.models.quality import TestCaseEntityVersion  # noqa: F401

        await _create_service_and_table(
            qcx_engine, qcx_source, {"tableProfilerConfig": {"enabled": True}}
        )
        result = await self._run_profiling(qcx_engine)
        assert result["enabled"] == 1 and result["profiled"] == 1

        profiles = await self._profiles(qcx_engine)
        table_rows = [p for p in profiles if p.profile_type == "table"]
        column_rows = [p for p in profiles if p.profile_type == "column"]
        assert len(table_rows) == 1 and len(column_rows) == 2
        assert table_rows[0].metrics == {"rowCount": 7, "columnCount": 2}
        assert {p.column_name for p in column_rows} == {"id", "note"}
        by_column = {p.column_name: p.metrics for p in column_rows}
        # B4 增量：数值列直方图 + 低基数列 valueCounts（频次并列时顺序不定，按值排序断言）
        id_metrics = by_column["id"]
        assert id_metrics["nullCount"] == 0
        assert id_metrics["distinctCount"] == 7
        assert id_metrics["min"] == 1 and id_metrics["max"] == 7
        assert id_metrics["histogram"]["min"] == 1.0 and id_metrics["histogram"]["max"] == 7.0
        assert len(id_metrics["histogram"]["intervals"]) == 10
        # id 值 1-7 各一次；value==max 落 N+1 桶并入末桶（右闭），频次合计 7
        assert id_metrics["histogram"]["frequencies"] == [1, 1, 0, 1, 0, 1, 1, 0, 1, 1]
        assert sorted(item["value"] for item in id_metrics["valueCounts"]) == [1, 2, 3, 4, 5, 6, 7]
        assert all(item["count"] == 1 for item in id_metrics["valueCounts"])
        assert by_column["note"]["nullCount"] == 3
        assert by_column["note"]["distinctCount"] == 1
        assert by_column["note"]["min"] == "ok" and by_column["note"]["max"] == "ok"
        assert by_column["note"]["valueCounts"] == [{"value": "ok", "count": 4}]
        assert "histogram" not in by_column["note"]  # 文本列不分桶
        # 批次 profiled_at 统一（幂等查询窗口口径）
        assert len({p.profiled_at for p in profiles}) == 1

        async with _session(qcx_engine) as session:
            table = (
                await session.execute(
                    select(TableEntity).where(TableEntity.fully_qualified_name == TABLE_FQN)
                )
            ).scalars().one()
            assert table.version == Decimal("0.1")

    async def test_unconfigured_table_not_profiled(self, qcx_engine, qcx_source):
        """未配置 tableProfilerConfig 的表不参与调度"""
        await _create_service_and_table(qcx_engine, qcx_source)
        result = await self._run_profiling(qcx_engine)
        assert result["enabled"] == 0
        assert result["profiled"] == 0
        assert await self._profiles(qcx_engine) == []

    async def test_unreachable_connection_does_not_interrupt(self, qcx_engine, qcx_source):
        """单表连接不可达记日志跳过，其余表画像正常产出"""
        from ontology.models.asset import TableEntity
        from metadata_ingestion.models.service import ServiceEntity

        await _create_service_and_table(
            qcx_engine, qcx_source, {"tableProfilerConfig": {"enabled": True}}
        )
        async with _session(qcx_engine) as session:
            session.add(
                ServiceEntity(
                    name="qcx-bad",
                    fully_qualified_name="qcx-bad",
                    entity_type="databaseService",
                    version=Decimal("0.1"),
                    tenant_id=TENANT_A,
                    payload={
                        "serviceType": "Postgres",
                        "connection": {
                            "config": {
                                "type": "Postgres",
                                "hostPort": "127.0.0.1:59999",
                                "username": "nobody",
                                "password": "nothing",
                                "database": "nowhere",
                            }
                        },
                    },
                )
            )
            session.add(
                TableEntity(
                    name="ghost",
                    fully_qualified_name="qcx-bad.db.itest_qcx_src.ghost",
                    version=Decimal("0.1"),
                    tenant_id=TENANT_A,
                    payload={"tableProfilerConfig": {"enabled": True}},
                )
            )
            await session.commit()

        result = await self._run_profiling(qcx_engine)
        assert result["enabled"] == 2
        assert result["profiled"] == 1
        assert result["skipped"] == 1

        profiles = await self._profiles(qcx_engine)
        assert {p.fqn for p in profiles} == {TABLE_FQN}
