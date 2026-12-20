"""dataContract 契约面集成测试（真库，C8 组2）

覆盖：读取三端点（entity/search/数据产品挂接）、结果读时聚合与外部上报、
草稿校验拒绝、租户隔离、itest 租户用后零残留。
"""

from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.controllers.contract import data_contract_controller as dcc
from ontology.entities import DATA_PRODUCT_SPEC, TEST_CASE_SPEC, TEST_SUITE_SPEC
from ontology.models.contract import DataContractEntity
from ontology.services.quality import test_result_service as trs
from ontology.services.contract.contract_service import contract_service
from framework.entity.repository import EntityRepository
from ontology.services.asset.asset_service import asset_service
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-dc-a"
TENANT_B = "itest-dc-b"

FIXED_TS = 1727568000000  # 2024-09-29 钉值，避免时区窗

_SQL_TABLES = (
    "om_data_contract_entity_version",
    "om_data_contract_entity",
    "om_incident_status",
    "om_test_case_result",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
    "data_product_entity_version",
    "data_product_entity",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)


@pytest_asyncio.fixture()
async def dc_engine(postgres_engine):
    register_tenant_auto_filter()
    # 生产由 engine_pool 注册；测试引擎直建需补注册 before_insert 租户自动填充
    register_tenant_events()
    for tenant in (TENANT_A, TENANT_B):
        await _cleanup(postgres_engine, tenant)
    yield postgres_engine
    for tenant in (TENANT_A, TENANT_B):
        await _cleanup(postgres_engine, tenant)


async def _cleanup(engine, tenant: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(engine) as session:
        for table in _SQL_TABLES:
            await session.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{tenant}'")
            )
        await session.commit()


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    class _Stub:
        async def publish(self, *args, **kwargs):
            return None

    monkeypatch.setattr(er, "event_publisher", _Stub())


def _session(engine):
    from sqlalchemy.ext.asyncio import AsyncSession

    return AsyncSession(engine, expire_on_commit=False)


async def _seed_table(engine) -> str:
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService", session, {"name": "pg-dc", "serviceType": "Postgres"}
        )
        await session.commit()
    async with _session(engine) as session:
        database = await asset_service.create_asset(
            "database", session, {"name": "crm-dc", "parent": "pg-dc"}
        )
        await session.commit()
    async with _session(engine) as session:
        schema = await asset_service.create_asset(
            "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
        )
        await session.commit()
    async with _session(engine) as session:
        table = await asset_service.create_asset(
            "table",
            session,
            {
                "name": "orders",
                "parent": schema.fully_qualified_name,
                "columns": [{"name": "order_id"}, {"name": "amount"}],
            },
        )
        await session.commit()
        return table.fully_qualified_name


async def _create_contract(engine, entity_fqn: str, name: str = "orders-contract", **extra):
    async with _session(engine) as session:
        contract = await contract_service.create_contract(
            session,
            {
                "name": name,
                "entity": {"type": "table", "fullyQualifiedName": entity_fqn},
                **extra,
            },
        )
        await session.commit()
        return contract


async def _seed_suite_with_cases(engine, table_fqn: str):
    """logical 套件 + 两用例（一成一败），结果钉 FIXED_TS"""
    async with _session(engine) as session:
        suite = await EntityRepository(TEST_SUITE_SPEC).create(
            session, name="orders-suite", payload={}
        )
        await session.commit()
        suite_fqn = suite.fully_qualified_name
    case_fqns = []
    for index, (name, status) in enumerate(
        [("row-count", "Success"), ("null-check", "Failed")]
    ):
        async with _session(engine) as session:
            case = await EntityRepository(TEST_CASE_SPEC).create(
                session,
                name=name,
                payload={"testSuite": {"fullyQualifiedName": suite_fqn}},
                fully_qualified_name=f"{table_fqn}.{name}",
            )
            await session.commit()
            case_fqns.append(case.fully_qualified_name)
        async with _session(engine) as session:
            await trs.put_result(
                session,
                case.fully_qualified_name,
                {"timestamp": FIXED_TS + index, "testCaseStatus": status},
            )
            await session.commit()
    return suite_fqn, case_fqns


@pytest.mark.integration
@pytest.mark.asyncio
class TestContractReadFace:
    async def test_entity_endpoint_lists_contract(self, dc_engine):
        table_fqn = await _seed_table(dc_engine)
        await _create_contract(dc_engine, table_fqn)
        async with _session(dc_engine) as session:
            entities, total = await contract_service.list_by_entity(session, table_fqn)
        assert total == 1
        assert entities[0].fully_qualified_name == f"{table_fqn}.orders-contract"
        async with _session(dc_engine) as session:
            other, other_total = await contract_service.list_by_entity(session, "svc.other")
        assert other == [] and other_total == 0

    async def test_entity_endpoint_requires_fqn(self, dc_engine):
        async with _session(dc_engine) as session:
            with pytest.raises(HTTPException) as error:
                await dcc.get_contracts_by_entity(session, entity_fqn=None)
        assert error.value.status_code == 400

    async def test_search_by_name_substring(self, dc_engine):
        table_fqn = await _seed_table(dc_engine)
        await _create_contract(dc_engine, table_fqn, name="orders-contract")
        await _create_contract(dc_engine, table_fqn, name="freshness-contract")
        async with _session(dc_engine) as session:
            hits, total = await contract_service.search(session, "orders")
        assert total == 1
        assert hits[0].name == "orders-contract"

    async def test_product_contract_found_and_missing(self, dc_engine):
        async with _session(dc_engine) as session:
            product = await EntityRepository(DATA_PRODUCT_SPEC).create(
                session, name="core-dp", payload={}
            )
            await session.commit()
            product_id = product.id
        table_fqn = await _seed_table(dc_engine)
        async with _session(dc_engine) as session:
            await contract_service.create_contract(
                session,
                {
                    "name": "dp-contract",
                    "entity": {"type": "dataProduct", "id": str(product_id)},
                },
            )
            await session.commit()
        async with _session(dc_engine) as session:
            contract = await contract_service.contract_for_data_product(
                session, str(product_id)
            )
        assert contract.name == "dp-contract"
        async with _session(dc_engine) as session:
            with pytest.raises(EntityNotFoundError):
                await dcc.get_product_contract("ghost-product", session)


@pytest.mark.integration
@pytest.mark.asyncio
class TestContractResults:
    async def test_aggregation_reflects_failure(self, dc_engine):
        table_fqn = await _seed_table(dc_engine)
        suite_fqn, _ = await _seed_suite_with_cases(dc_engine, table_fqn)
        contract = await _create_contract(
            dc_engine, table_fqn, testSuite={"fullyQualifiedName": suite_fqn}
        )
        async with _session(dc_engine) as session:
            summary = await contract_service.aggregate_results(session, contract)
        assert summary["contractExecutionStatus"] == "Failed"
        assert summary["latestDataContractResult"]["percent"] == 50.0
        assert summary["latestResult"]["status"] == "Failed"

    async def test_no_bound_suite_yields_empty(self, dc_engine):
        table_fqn = await _seed_table(dc_engine)
        contract = await _create_contract(dc_engine, table_fqn)
        async with _session(dc_engine) as session:
            assert await contract_service.aggregate_results(session, contract) is None

    async def test_put_result_writes_latest_result(self, dc_engine):
        table_fqn = await _seed_table(dc_engine)
        contract = await _create_contract(dc_engine, table_fqn)
        async with _session(dc_engine) as session:
            await contract_service.put_result(
                session,
                contract.id,
                {
                    "id": "res-1",
                    "contractExecutionStatus": "Failed",
                    "timestamp": FIXED_TS,
                    "result": "1/2 checks failed",
                },
            )
            await session.commit()
        async with _session(dc_engine) as session:
            row = await contract_service.repository.get_by_id(session, contract.id)
        assert row.payload["latestResult"]["status"] == "Failed"
        assert row.payload["latestResult"]["message"] == "1/2 checks failed"
        assert Decimal("0.2") == row.version


@pytest.mark.integration
@pytest.mark.asyncio
class TestContractValidation:
    async def test_rejects_unknown_suite(self, dc_engine):
        table_fqn = await _seed_table(dc_engine)
        async with _session(dc_engine) as session:
            errors = await contract_service.validate_draft(
                session,
                {
                    "entity": {"type": "table", "fullyQualifiedName": table_fqn},
                    "testSuite": {"fullyQualifiedName": "ghost.suite"},
                },
            )
        assert any("testSuite" in error for error in errors)

    async def test_saved_contract_without_suite_passes(self, dc_engine):
        table_fqn = await _seed_table(dc_engine)
        contract = await _create_contract(dc_engine, table_fqn)
        async with _session(dc_engine) as session:
            fresh = await contract_service.repository.get_by_id(session, contract.id)
            errors = await contract_service.validate_draft(session, fresh.payload)
        assert errors == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestTenantIsolation:
    async def test_cross_tenant_read_invisible(self, dc_engine):
        table_fqn = await _seed_table(dc_engine)
        contract = await _create_contract(dc_engine, table_fqn)
        TenantContext.set_tenant_id(TENANT_B)
        async with _session(dc_engine) as session:
            assert await contract_service.repository.get_by_id(session, contract.id) is None
        TenantContext.set_tenant_id(TENANT_A)
        async with _session(dc_engine) as session:
            row = await contract_service.repository.get_by_id(session, contract.id)
        assert row is not None


@pytest.mark.integration
@pytest.mark.asyncio
class TestZeroResidue:
    async def test_no_leftover_rows(self, dc_engine):
        from sqlalchemy.ext.asyncio import AsyncSession

        async with AsyncSession(dc_engine) as session:
            for table in ("om_data_contract_entity", "om_data_contract_entity_version"):
                rows = (
                    await session.execute(
                        text(
                            f"SELECT count(*) FROM ontology.{table} "
                            f"WHERE tenant_id LIKE 'itest-dc%'"
                        )
                    )
                ).scalar_one()
                assert rows == 0
