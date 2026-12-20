"""质量定义域单元测试（P4 任务 5.1/5.2）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from types import SimpleNamespace

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
import ontology.entities  # noqa: F401
from ontology.common.exceptions import EntityNotFoundError
from ontology.controllers.quality.quality_controller import router as quality_extra_router
from ontology.models.asset import TableEntity
from ontology.models.quality import TestCaseEntity, TestSuiteEntity
from ontology.services.quality import quality_service as qs
from ontology.services.quality import test_result_service as trs
from ontology.services.quality.quality_service import parse_entity_link, quality_service


def _suite(fqn="sales_quality") -> TestSuiteEntity:
    entity = TestSuiteEntity(name=fqn, fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = "suite-1"
    entity.version = Decimal("0.1")
    return entity


def _table(fqn="pg.crm.public.orders") -> TableEntity:
    entity = TableEntity(name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = "table-1"
    entity.version = Decimal("0.1")
    return entity


def _case_entity(name="case_a", payload=None) -> TestCaseEntity:
    entity = TestCaseEntity(
        name=name,
        fully_qualified_name=f"sales_quality.{name}",
        tenant_id="t1",
        version=Decimal("0.1"),
        payload=payload or {},
    )
    entity.id = f"id-{name}"
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def fqn_index(monkeypatch):
    index: dict[str, object] = {"sales_quality": _suite(), "pg.crm.public.orders": _table()}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    monkeypatch.setattr(qs.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    return index


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestQualitySpecs:
    def test_specs_registered(self):
        from ontology.registry import get_spec_by_collection

        assert get_spec_by_collection("testSuites").entity_type == "testSuite"
        assert get_spec_by_collection("testCases").entity_type == "testCase"


@pytest.mark.unit
class TestParseEntityLink:
    def test_valid_link(self):
        entity_type, fqn = parse_entity_link("<#E::table::pg.crm.public.orders>")
        assert entity_type == "table"
        assert fqn == "pg.crm.public.orders"

    def test_invalid_link_rejected(self):
        with pytest.raises(EntityNotFoundError):
            parse_entity_link("pg.crm.public.orders")


@pytest.mark.unit
class TestCreateTestCase:
    async def test_case_fqn_derived_from_entity_link(self, fqn_index):
        """上游 setFullyQualifiedName 语义：case fqn = {entityLink 表 fqn}.{case 名}
        （套件引用保留在 payload，不进 fqn——OM 逻辑套件按成员边挂载）"""
        session = _session()
        case = await quality_service.create_test_case(
            session,
            {
                "name": "not_null_id",
                "testSuite": "sales_quality",
                "entityLink": "<#E::table::pg.crm.public.orders>",
                "parameterValues": {"threshold": 100},
            },
        )
        assert case.fully_qualified_name == "pg.crm.public.orders.not_null_id"
        assert case.payload["parameterValues"]["threshold"] == 100
        assert case.payload["entityLink"] == "<#E::table::pg.crm.public.orders>"

    async def test_vendor_put_upsert_updates_existing_case(self, fqn_index, monkeypatch):
        """vendor create_or_update（PUT /dataQuality/testCases）：同 FQN 复跑走更新"""
        existing = _case_entity("not_null_id")
        existing.fully_qualified_name = "pg.crm.public.orders.not_null_id"
        fqn_index["pg.crm.public.orders.not_null_id"] = existing
        update = AsyncMock(return_value=existing)
        monkeypatch.setattr(qs.EntityRepository, "update_entity", update)
        session = _session()
        case = await quality_service.upsert_test_case(
            session,
            {
                "name": "not_null_id",
                "entityLink": "<#E::table::pg.crm.public.orders>",
                "parameterValues": {"threshold": 5},
            },
        )
        assert case is existing
        update.assert_awaited_once()
        assert update.await_args.kwargs["payload"]["parameterValues"]["threshold"] == 5

    async def test_vendor_put_without_suite_creates_basic_suite(self, fqn_index):
        """vendor CreateTestCaseRequest 无 testSuite 字段：按 entityLink 隐式
        get-or-create basic 套件（上游 getOrCreateTestSuite 语义）"""
        session = _session()
        case = await quality_service.upsert_test_case(
            session,
            {
                "name": "not_null_id",
                "entityLink": "<#E::table::pg.crm.public.orders>",
                "parameterValues": {"threshold": 1},
            },
        )
        assert case.fully_qualified_name == "pg.crm.public.orders.not_null_id"
        assert case.payload["testSuite"]["fullyQualifiedName"] == "pg.crm.public.orders.testSuite"

    async def test_vendor_put_hydrates_test_definition_fqn(self, fqn_index):
        """vendor 发 testDefinition=fqn 串：服务端解析为 EntityReference 引用"""
        from ontology.entities import TEST_DEFINITION_SPEC

        definition = SimpleNamespace(
            id="td-1", fully_qualified_name="columnValuesToBeNotNull"
        )
        fqn_index["columnValuesToBeNotNull"] = definition
        session = _session()
        case = await quality_service.upsert_test_case(
            session,
            {
                "name": "not_null_id",
                "entityLink": "<#E::table::pg.crm.public.orders>",
                "testDefinition": "columnValuesToBeNotNull",
            },
        )
        assert case.payload["testDefinition"] == {
            "id": "td-1",
            "type": "testDefinition",
            "fullyQualifiedName": "columnValuesToBeNotNull",
        }
        del fqn_index["columnValuesToBeNotNull"]
        assert TEST_DEFINITION_SPEC.entity_type == "testDefinition"

    async def test_vendor_put_unknown_test_definition_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError, match="测试定义不存在"):
            await quality_service.upsert_test_case(
                session,
                {
                    "name": "x",
                    "entityLink": "<#E::table::pg.crm.public.orders>",
                    "testDefinition": "ghost_definition",
                },
            )

    async def test_missing_suite_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await quality_service.create_test_case(
                session, {"name": "x", "testSuite": "ghost_suite"}
            )

    async def test_missing_target_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await quality_service.create_test_case(
                session,
                {
                    "name": "x",
                    "testSuite": "sales_quality",
                    "entityLink": "<#E::table::pg.crm.public.ghost>",
                },
            )

    async def test_suite_requires_name(self):
        session = _session()
        with pytest.raises(ValueError):
            await quality_service.create_test_suite(session, {})


@pytest.mark.unit
class TestBasicTestSuite:
    async def test_missing_reference_rejected(self):
        session = _session()
        with pytest.raises(ValueError, match="basicEntityReference"):
            await quality_service.create_basic_test_suite(session, {})

    async def test_missing_target_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await quality_service.create_basic_test_suite(
                session, {"basicEntityReference": "pg.crm.public.ghost"}
            )

    async def test_fqn_derived_with_default_name(self, fqn_index):
        session = _session()
        suite = await quality_service.create_basic_test_suite(
            session, {"basicEntityReference": "pg.crm.public.orders"}
        )
        assert suite.fully_qualified_name == "pg.crm.public.orders.testSuite"
        assert suite.name == "orders.testSuite"
        assert suite.payload["basicEntityReference"] == "pg.crm.public.orders"

    async def test_idempotent_returns_existing(self, fqn_index):
        session = _session()
        existing = _suite("pg.crm.public.orders.testSuite")
        fqn_index["pg.crm.public.orders.testSuite"] = existing
        suite = await quality_service.create_basic_test_suite(
            session, {"basicEntityReference": "pg.crm.public.orders"}
        )
        assert suite is existing
        session.add.assert_not_called()


@pytest.mark.unit
class TestLogicalMount:
    @pytest.fixture()
    def mount_env(self, monkeypatch):
        suite = _suite()
        cases = [_case_entity("case_a"), _case_entity("case_b")]
        ids = {"suite-1": suite, "id-case_a": cases[0], "id-case_b": cases[1]}

        async def fake_require_by_id(self, session, entity_id):
            if entity_id not in ids:
                raise EntityNotFoundError(f"实体不存在: {entity_id}")
            return ids[entity_id]

        update = AsyncMock(return_value="updated")
        monkeypatch.setattr(qs.EntityRepository, "require_by_id", fake_require_by_id)
        monkeypatch.setattr(qs.EntityRepository, "update_entity", update)
        return {"cases": cases, "update": update}

    async def test_mount_writes_membership(self, mount_env):
        update = mount_env["update"]
        result = await quality_service.mount_logical_test_cases(
            _session(), "suite-1", ["id-case_a", "id-case_b"]
        )
        assert result == mount_env["cases"]
        assert update.await_count == 2
        first = update.await_args_list[0].kwargs["payload"]
        assert first["testSuite"] == {
            "id": "suite-1",
            "type": "testSuite",
            "fullyQualifiedName": "sales_quality",
        }

    async def test_mount_missing_case_atomic_no_writes(self, mount_env):
        update = mount_env["update"]
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await quality_service.mount_logical_test_cases(
                session, "suite-1", ["id-case_a", "id-ghost"]
            )
        update.assert_not_awaited()

    async def test_mount_requires_ids(self, mount_env):
        with pytest.raises(ValueError, match="testCaseIds"):
            await quality_service.mount_logical_test_cases(_session(), "suite-1", [])


@pytest.mark.unit
class TestLogicalUnmount:
    @pytest.fixture()
    def unmount_env(self, monkeypatch):
        suite = _suite()
        env: dict = {"case": None, "update": None}

        async def fake_require_by_id(self, session, entity_id):
            if entity_id == "suite-1":
                return suite
            if entity_id == "id-case":
                return env["case"]
            raise EntityNotFoundError(f"实体不存在: {entity_id}")

        update = AsyncMock(return_value="updated")
        monkeypatch.setattr(qs.EntityRepository, "require_by_id", fake_require_by_id)
        monkeypatch.setattr(qs.EntityRepository, "update_entity", update)
        env["update"] = update
        return env

    async def test_unmounted_case_rejected(self, unmount_env):
        unmount_env["case"] = _case_entity(
            "case_x", {"testSuite": {"fullyQualifiedName": "other_suite"}}
        )
        with pytest.raises(EntityNotFoundError, match="未挂载"):
            await quality_service.unmount_logical_test_case(_session(), "suite-1", "id-case")
        unmount_env["update"].assert_not_awaited()

    async def test_fallback_to_basic_suite_with_entity_link(self, unmount_env):
        unmount_env["case"] = _case_entity(
            "case_x",
            {
                "entityLink": "<#E::table::pg.crm.public.orders>",
                "testSuite": {"fullyQualifiedName": "sales_quality"},
            },
        )
        await quality_service.unmount_logical_test_case(_session(), "suite-1", "id-case")
        payload = unmount_env["update"].await_args.kwargs["payload"]
        assert payload["testSuite"]["fullyQualifiedName"] == "pg.crm.public.orders.testSuite"
        assert payload["entityLink"] == "<#E::table::pg.crm.public.orders>"

    async def test_without_entity_link_removes_membership(self, unmount_env):
        unmount_env["case"] = _case_entity(
            "case_x", {"testSuite": {"fullyQualifiedName": "sales_quality"}}
        )
        await quality_service.unmount_logical_test_case(_session(), "suite-1", "id-case")
        payload = unmount_env["update"].await_args.kwargs["payload"]
        assert "testSuite" not in payload


@pytest.mark.unit
class TestExecutionSummary:
    @staticmethod
    def _scalar_result(rows):
        scalars = MagicMock()
        scalars.all.return_value = rows
        result = MagicMock()
        result.scalars.return_value = scalars
        return result

    @staticmethod
    def _row_result(rows):
        result = MagicMock()
        result.all.return_value = rows
        return result

    async def test_empty_members_all_zero(self):
        session = _session()
        session.execute = AsyncMock(side_effect=[self._scalar_result([])])
        summary = await trs.execution_summary(session, _suite())
        assert summary == {
            "success": 0,
            "failed": 0,
            "aborted": 0,
            "queued": 0,
            "total": 0,
        }

    async def test_latest_status_counts_unknown_ignored(self):
        session = _session()
        session.execute = AsyncMock(
            side_effect=[
                self._scalar_result(["s.c1", "s.c2", "s.c3", "s.c4", "s.c5"]),
                self._row_result([
                    SimpleNamespace(case_fqn="s.c1", ts="t1"),
                    SimpleNamespace(case_fqn="s.c2", ts="t2"),
                    SimpleNamespace(case_fqn="s.c3", ts="t3"),
                    SimpleNamespace(case_fqn="s.c4", ts="t4"),
                ]),
                self._row_result([
                    ("s.c1", "Success"),
                    ("s.c2", "Failed"),
                    ("s.c3", "Aborted"),
                    ("s.c4", "Bogus"),
                ]),
            ]
        )
        summary = await trs.execution_summary(session, _suite())
        assert summary == {
            "success": 1,
            "failed": 1,
            "aborted": 1,
            "queued": 0,
            "total": 5,
        }


@pytest.mark.unit
class TestProfilerConfig:
    def test_enabled_semantics(self):
        from ontology.services.quality.profiler_service import _profiler_enabled

        table = MagicMock()
        table.payload = {}
        assert _profiler_enabled(table) is False
        table.payload = {"tableProfilerConfig": {}}
        assert _profiler_enabled(table) is False
        table.payload = {"tableProfilerConfig": {"enabled": True}}
        assert _profiler_enabled(table) is True
        table.payload = {"tableProfilerConfig": {"enabled": False}}
        assert _profiler_enabled(table) is False


@pytest.mark.unit
class TestExecuteEndpoint:
    def _client(self, session):
        app = FastAPI()
        app.include_router(quality_extra_router, prefix="/ontology/api/v1")
        session.info = {}
        app.dependency_overrides[get_db_session] = lambda: session
        return TestClient(app)

    @staticmethod
    def _resolve_postgres(monkeypatch):
        from ontology.controllers.quality import quality_controller as qc

        resolve = AsyncMock(
            return_value=SimpleNamespace(service_type="postgres")
        )
        monkeypatch.setattr(qc.qvr, "resolve_execution_target", resolve)
        return resolve

    def test_execute_returns_executor_result(self, monkeypatch):
        from ontology.controllers.quality import quality_controller as qc

        execute = AsyncMock(
            return_value={"id": "r1", "status": "Success", "executedBy": "builtin"}
        )
        self._resolve_postgres(monkeypatch)
        monkeypatch.setattr(qc.qes, "execute_test_case", execute)
        session = AsyncMock()
        with self._client(session) as client:
            response = client.post("/ontology/api/v1/testCases/case-1/execute")
        assert response.status_code == 200
        assert response.json()["data"]["status"] == "Success"

    def test_execute_unsupported_definition_maps_400(self, monkeypatch):
        from ontology.controllers.quality import quality_controller as qc
        from ontology.services.quality.quality_execution_service import ExecutionUnsupportedError

        async def _unsupported(session, entity_id):
            raise ExecutionUnsupportedError("内置执行器不支持的定义类型: xxx")

        self._resolve_postgres(monkeypatch)
        monkeypatch.setattr(qc.qes, "execute_test_case", _unsupported)
        with self._client(AsyncMock()) as client:
            response = client.post("/ontology/api/v1/testCases/case-1/execute")
        assert response.status_code == 400

    def test_execute_missing_case_maps_404(self, monkeypatch):
        from ontology.controllers.quality import quality_controller as qc

        async def _missing(session, entity_id):
            raise EntityNotFoundError(f"测试用例不存在: {entity_id}")

        monkeypatch.setattr(qc.qvr, "resolve_execution_target", _missing)
        with self._client(AsyncMock()) as client:
            response = client.post("/ontology/api/v1/testCases/case-1/execute")
        assert response.status_code == 404
