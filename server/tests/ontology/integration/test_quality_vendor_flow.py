"""sqlite 源质量用例 vendor TestSuiteWorkflow 全链集成（C5 任务 6.3）

进程内 uvicorn 承载本体 OM API（IAMAuthMiddleware PAT 认证 + /dataQuality
契约读面 + testCaseResult 回写端点 + failedRowsSample 别名）；POST
/testCases/{id}/execute 经控制器类型分派走 vendored TestSuiteWorkflow 进程内
执行：套件/用例/定义读取面按 OM 2.x 契约形态回读（vendor 模型 extra=forbid
严格校验），validator 真连 sqlite 文件源执行，结果经 metadata-rest sink POST
testCaseResult 回写，put_result 副作用链（incident/状态摘要）随写入事务生效。
postgres 内置路径回归由 test_quality_execution_integration.py 承载。
itest 专用租户（itest-qv）用后清理。
"""

import asyncio
import sqlite3
import uuid
from decimal import Decimal
from unittest.mock import AsyncMock

import httpx
import pytest
import pytest_asyncio
import uvicorn
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from iam.middlewares.iam_auth_middleware import IAMAuthMiddleware
from iam.services import pat_service
from ontology.entities import TEST_CASE_SPEC, TEST_DEFINITION_SPEC, TEST_SUITE_SPEC
from ontology.models.asset import DatabaseEntity, DatabaseSchemaEntity, TableEntity
from ontology.models.quality import TestCaseEntity, TestSuiteEntity
from metadata_ingestion.models.service import ServiceEntity
from ontology.models.quality import (
    OmIncidentStatus,
    OmTestCaseResult,
    OmTestDefinitionEntity,
)
from framework.entity.repository import EntityRepository

register_tenant_auto_filter()
register_tenant_events()

TENANT = "itest-qv"
SVC = "itest-qv-svc"
DB_NAME = "db"
SCHEMA_NAME = "public"
TABLE_NAME = "alpha"
TABLE_FQN = f"{SVC}.{DB_NAME}.{SCHEMA_NAME}.{TABLE_NAME}"
SUITE_FQN = f"{TABLE_FQN}.testSuite"
DEF_NAME = "tableRowCountToEqual"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "om_test_case_result",
    "om_incident_status",
    "om_dimension_result",
    "om_sample_data",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
    "om_test_definition_version",
    "om_test_definition",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)

_IAM_CLEANUP_TABLES = ("audit_log", "task_background_log", "pats", "users")


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_side_channel(monkeypatch):
    """实体写入副作用通道桩化（事件发布/嵌入/图谱投影），断言只看目录与结果落库"""
    from ontology.listeners.services.queue import (
        graph_projection_consumer as projection_module,
    )
    from ontology.services.search import embedding_service as embedding_module
    from framework.entity import repository as repository_module

    publisher = AsyncMock()
    publisher.publish = AsyncMock()
    monkeypatch.setattr(repository_module, "event_publisher", publisher)
    monkeypatch.setattr(embedding_module, "submit_embedding_task", AsyncMock())
    monkeypatch.setattr(projection_module, "submit_graph_projection_task", AsyncMock())


@pytest_asyncio.fixture()
async def qv_engine(postgres_engine, init_redis, integration_settings):
    async def _cleanup():
        async with postgres_engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE '{TENANT}%'")
                )
            for table in _IAM_CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM iam.{table} WHERE tenant_id LIKE '{TENANT}%'")
                )

    await _cleanup()
    from framework.database.core.engine_pool import init_default_engine

    init_default_engine(integration_settings.sqlalchemy.url)
    yield postgres_engine
    await _cleanup()
    from framework.database.core.engine_pool import get_engine_pool

    await get_engine_pool().close()


def _start_server(app: FastAPI):
    config = uvicorn.Config(app, host="127.0.0.1", port=0, loop="asyncio", log_level="warning")
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    serve_task = asyncio.create_task(server.serve())
    return server, serve_task


async def _wait_started(server, serve_task):
    for _ in range(200):
        if server.started:
            break
        await asyncio.sleep(0.05)
    assert server.started, "ontology uvicorn 启动失败"
    port = server.servers[0].sockets[0].getsockname()[1]
    return f"http://127.0.0.1:{port}"


@pytest_asyncio.fixture()
async def om_app(qv_engine):
    """本体 OM API 应用：IAM 中间件 + OntologyModule 全路由（契约读面/回写端点在位）"""
    import metadata_ingestion.entities  # noqa: F401  生产依赖序 mi 先行
    from metadata_ingestion.module import MetadataIngestionModule
    from ontology.module import OntologyModule

    app = FastAPI()
    app.add_middleware(IAMAuthMiddleware)

    for module in (MetadataIngestionModule(), OntologyModule()):
        for router, prefix, tags in module.get_routers():
            app.include_router(router, prefix=prefix, tags=tags)

    server, serve_task = _start_server(app)
    base = await _wait_started(server, serve_task)
    yield base
    server.should_exit = True
    await serve_task


@pytest_asyncio.fixture()
async def sqlite_source(tmp_path):
    """sqlite 文件源：alpha 表 7 行（vendor validator 真连执行的数据面）"""
    db_path = tmp_path / "qv_source.db"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("CREATE TABLE alpha (id INTEGER PRIMARY KEY, note TEXT)")
        conn.executemany(
            "INSERT INTO alpha (id, note) VALUES (?, ?)",
            [(i, f"n{i}") for i in range(1, 8)],
        )
        conn.commit()
    finally:
        conn.close()
    return str(db_path)


async def _seed_bot_token(engine) -> str:
    async with _session(engine) as session:
        bot = await pat_service.create_bot(
            session, username=f"{TENANT}-bot", nickname="质量机器人"
        )
        _, token = await pat_service.issue_pat(session, user_id=bot.id, name="质量令牌")
        await session.commit()
        return token


async def _seed_catalog(engine, sqlite_path: str, token: str) -> dict:
    """服务/库/schema/定义/套件/用例种子；table payload.testSuite 引用由 execute 前置装配回填"""
    from ontology.services.quality import quality_service

    async with _session(engine) as session:
        service = ServiceEntity(
            name=SVC,
            fully_qualified_name=SVC,
            entity_type="databaseService",
            version=Decimal("0.1"),
            tenant_id=TENANT,
            payload={
                "serviceType": "SQLite",
                "connection": {
                    "config": {"type": "SQLite", "databaseMode": sqlite_path, "botPat": token}
                },
            },
        )
        database = DatabaseEntity(
            name=DB_NAME,
            fully_qualified_name=f"{SVC}.{DB_NAME}",
            version=Decimal("0.1"),
            tenant_id=TENANT,
            payload={},
        )
        schema = DatabaseSchemaEntity(
            name=SCHEMA_NAME,
            fully_qualified_name=f"{SVC}.{DB_NAME}.{SCHEMA_NAME}",
            version=Decimal("0.1"),
            tenant_id=TENANT,
            payload={"database": {"id": "", "type": "database", "name": DB_NAME}},
        )
        session.add_all([service, database, schema])
        await session.flush()
        schema.payload = {
            "database": {"id": str(database.id), "type": "database", "name": DB_NAME}
        }
        session.add(
            OmTestDefinitionEntity(
                name=DEF_NAME,
                fully_qualified_name=DEF_NAME,
                version=Decimal("0.1"),
                tenant_id=TENANT,
                payload={
                    "entityType": "table",
                    "name": DEF_NAME,
                    "displayName": "Table Row Count",
                    "parameterDefinition": [],
                },
            )
        )
        await session.flush()
        session.add(
            TableEntity(
                name=TABLE_NAME,
                fully_qualified_name=TABLE_FQN,
                version=Decimal("0.1"),
                tenant_id=TENANT,
                payload={
                    "columns": [
                        {"name": "id", "dataType": "BIGINT"},
                        {"name": "note", "dataType": "VARCHAR"},
                    ],
                    "database": {
                        "id": str(database.id),
                        "type": "database",
                        "name": DB_NAME,
                    },
                    "databaseSchema": {
                        "id": str(schema.id),
                        "type": "databaseSchema",
                        "name": SCHEMA_NAME,
                    },
                    "serviceType": "SQLite",
                },
            )
        )
        await session.commit()

    async with _session(engine) as session:
        await quality_service.quality_service.create_basic_test_suite(
            session, {"name": SUITE_FQN, "basicEntityReference": TABLE_FQN}
        )
        for case_name, expected in (("row_count_ok", "7"), ("row_count_mismatch", "10")):
            await EntityRepository(TEST_CASE_SPEC).create(
                session,
                name=case_name,
                fully_qualified_name=f"{SUITE_FQN}.{case_name}",
                payload={
                    "testDefinition": DEF_NAME,
                    "entityLink": f"<#E::table::{TABLE_FQN}>",
                    "parameterValues": {"value": expected},
                },
            )
        await session.commit()
        suite = await EntityRepository(TEST_SUITE_SPEC).get_by_fqn(session, SUITE_FQN)
        definition = await EntityRepository(TEST_DEFINITION_SPEC).get_by_fqn(
            session, DEF_NAME
        )
        cases = (await session.execute(select(TestCaseEntity))).scalars().all()
    return {
        "suite_id": str(suite.id),
        "definition_id": str(definition.id),
        "case_ids": {c.name: str(c.id) for c in cases},
    }


@pytest.mark.integration
@pytest.mark.asyncio
class TestSqliteVendorQualityFlow:
    async def test_execute_dispatches_vendor_workflow_and_writes_results(
        self, qv_engine, om_app, sqlite_source, monkeypatch
    ):
        """execute 分派 vendor 链：validator 真连 sqlite 执行，结果/副作用链落库"""
        from metadata.generated.schema.tests.testCase import TestCase as VendorTestCase

        token = await _seed_bot_token(qv_engine)
        seed = await _seed_catalog(qv_engine, sqlite_source, token)
        suite_id = seed["suite_id"]
        case_ids = seed["case_ids"]
        monkeypatch.setenv("INGESTION_HOST_PORT", f"{om_app}/ontology/api")
        headers = {"Authorization": f"Bearer {token}"}

        async with httpx.AsyncClient(base_url=om_app, timeout=120) as client:
            # vendor TestSuiteWorkflow 为套件级执行：任一用例 execute 即跑套件全用例
            resp = await client.post(
                f"/ontology/api/v1/testCases/{case_ids['row_count_mismatch']}/execute",
                headers=headers,
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()["data"]
            assert body["executedBy"] == "ontology-vendor-runner"
            assert body["runner"] == "TestSuiteWorkflow"
            assert body["connector"] == "sqlite"
            assert body["failed"] == 0, body["failures"]

            # 结果落库：套件全用例（Failed 建开放 incident + 状态摘要；Success 无 incident）
            async with _session(qv_engine) as session:
                rows = (await session.execute(select(OmTestCaseResult))).scalars().all()
                by_case = {row.case_fqn: row for row in rows}
                assert set(by_case) == {
                    f"{SUITE_FQN}.row_count_ok",
                    f"{SUITE_FQN}.row_count_mismatch",
                }
                assert by_case[f"{SUITE_FQN}.row_count_ok"].status == "Success"
                failed_row = by_case[f"{SUITE_FQN}.row_count_mismatch"]
                assert failed_row.status == "Failed"
                assert failed_row.result_data.get("incidentId")
                incident_id = failed_row.result_data["incidentId"]

                states = (await session.execute(select(OmIncidentStatus))).scalars().all()
                assert [s.state for s in states] == ["New"]

                mismatch = await session.get(TestCaseEntity, case_ids["row_count_mismatch"])
                assert mismatch.payload["testCaseResultSummary"]["status"] == "Failed"
                ok_case = await session.get(TestCaseEntity, case_ids["row_count_ok"])
                assert ok_case.payload["testCaseResultSummary"]["status"] == "Success"

                # 前置装配回填：table payload.testSuite 引用（vendor 源拾取依据）
                table = (
                    await session.execute(
                        select(TableEntity).where(
                            TableEntity.fully_qualified_name == TABLE_FQN
                        )
                    )
                ).scalars().one()
                assert table.payload["testSuite"]["id"] == suite_id

            # 契约读面回读（vendor TestCase 模型严格校验通过即 6.1 读取面真验）
            list_resp = await client.get(
                "/ontology/api/v1/dataQuality/testCases",
                params={"testSuiteId": suite_id},
                headers=headers,
            )
            assert list_resp.status_code == 200, list_resp.text
            payloads = list_resp.json()["data"]
            assert len(payloads) == 2
            for payload in payloads:
                model = VendorTestCase.model_validate(payload)
                assert model.entityLink.root == f"<#E::table::{TABLE_FQN}>"
            status_by_name = {p["name"]: p.get("testCaseStatus") for p in payloads}
            assert status_by_name["row_count_mismatch"] == "Failed"
            assert status_by_name["row_count_ok"] == "Success"

            # 再次执行：新 timestamp 结果追加，开放 incident 复用不新开
            resp2 = await client.post(
                f"/ontology/api/v1/testCases/{case_ids['row_count_ok']}/execute",
                headers=headers,
            )
            assert resp2.status_code == 200, resp2.text
            assert resp2.json()["data"]["failed"] == 0
            async with _session(qv_engine) as session:
                ok_rows = (
                    await session.execute(
                        select(OmTestCaseResult).where(
                            OmTestCaseResult.case_fqn == f"{SUITE_FQN}.row_count_ok"
                        )
                    )
                ).scalars().all()
                assert len(ok_rows) == 2
                assert all(row.status == "Success" for row in ok_rows)
                states = (
                    await session.execute(select(OmIncidentStatus))
                ).scalars().all()
                assert [s.state for s in states] == ["New"], "复用语义：不新开 incident"

            # ok 用例补执行：Success 落库且不产生新 incident（负样本对照）
            resp2 = await client.post(
                f"/ontology/api/v1/testCases/{case_ids['row_count_ok']}/execute",
                headers=headers,
            )
            assert resp2.status_code == 200, resp2.text
            assert resp2.json()["data"]["failed"] == 0
            async with _session(qv_engine) as session:
                ok_rows = (
                    await session.execute(
                        select(OmTestCaseResult).where(
                            OmTestCaseResult.case_fqn == f"{SUITE_FQN}.row_count_ok"
                        )
                    )
                ).scalars().all()
                assert ok_rows
                assert all(row.status == "Success" for row in ok_rows)
                states = (
                    await session.execute(select(OmIncidentStatus))
                ).scalars().all()
                assert [s.state for s in states] == ["New"], "Success 执行不应产生新 incident"

            # 契约读面回读（vendor TestCase 模型严格校验通过即 6.1 读取面真验）
            list_resp = await client.get(
                "/ontology/api/v1/dataQuality/testCases",
                params={"testSuiteId": suite_id},
                headers=headers,
            )
            assert list_resp.status_code == 200, list_resp.text
            payloads = list_resp.json()["data"]
            assert len(payloads) == 2
            for payload in payloads:
                model = VendorTestCase.model_validate(payload)
                assert model.entityLink.root == f"<#E::table::{TABLE_FQN}>"
            status_by_name = {p["name"]: p.get("testCaseStatus") for p in payloads}
            assert status_by_name["row_count_mismatch"] == "Failed"
            assert status_by_name["row_count_ok"] == "Success"

    async def test_missing_pat_returns_400_with_hint(
        self, qv_engine, om_app, sqlite_source, monkeypatch
    ):
        """服务未配置 botPat：execute 400 + 指引（禁 no-auth 假成功）"""
        token = await _seed_bot_token(qv_engine)
        seed = await _seed_catalog(qv_engine, sqlite_source, token)
        monkeypatch.setenv("INGESTION_HOST_PORT", f"{om_app}/ontology/api")

        async with _session(qv_engine) as session:
            service = (
                await session.execute(
                    select(ServiceEntity).where(ServiceEntity.fully_qualified_name == SVC)
                )
            ).scalars().one()
            # JSONB 原地 pop 不被 ORM 追踪：整体重建 payload 使删除落库
            config = dict(service.payload["connection"]["config"])
            config.pop("botPat", None)
            service.payload = {
                **service.payload,
                "connection": {**service.payload["connection"], "config": config},
            }
            await session.commit()

        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(base_url=om_app, timeout=60) as client:
            resp = await client.post(
                f"/ontology/api/v1/testCases/{seed['case_ids']['row_count_ok']}/execute",
                headers=headers,
            )
        assert resp.status_code == 400, resp.text
        assert "bot PAT" in resp.json()["detail"]
