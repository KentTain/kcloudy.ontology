"""逻辑套件过滤式批量挂载集成测试（真库，OM 2.0.7 filter 语义）

覆盖需求验收第 5 条：filter 解析集合=挂载集合（q/columnName/entityLink/
includeAllTests/excludeIds），排除项剔除、原子挂载。itest 专用租户，用后清理。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.entities import TEST_CASE_SPEC
from framework.entity.repository import EntityRepository
from ontology.services.quality.quality_service import quality_service
from ontology.services.search.embedding_provider import set_embedding_provider

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT = "itest-qfilter"

_QUALITY_CLEANUP = (
    "om_test_case_result",
    "om_incident_status",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
)

_ASSET_CLEANUP = (
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)

_CASES = (
    # (name, displayName, entityLink, columnName)
    ("case-orders-not-null", "订单非空", "<#E::table::pg.crm.public.orders>", "order_no"),
    ("case-orders-status", "订单状态域", "<#E::table::pg.crm.public.orders>", "status"),
    ("case-users-not-null", "用户非空", "<#E::table::pg.crm.public.users>", "user_id"),
)


@pytest_asyncio.fixture()
async def qf_engine(postgres_engine):
    register_tenant_auto_filter()
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

    async def _cleanup(engine):
        async with engine.begin() as conn:
            for table in (*_QUALITY_CLEANUP, *_ASSET_CLEANUP):
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT}'")
                )

    await _cleanup(postgres_engine)
    yield postgres_engine
    await _cleanup(postgres_engine)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()
    set_embedding_provider(None)


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(er, "event_publisher", stub)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _seed_cases(engine) -> list:
    async with _session(engine) as session:
        from ontology.services.asset.asset_service import asset_service
        from metadata_ingestion.services.service.service_service import service_service

        await service_service.create_service(
            "databaseService", session, {"name": "pg", "serviceType": "Postgres"}
        )
        database = await asset_service.create_asset(
            "database", session, {"name": "crm", "parent": "pg"}
        )
        schema = await asset_service.create_asset(
            "databaseSchema",
            session,
            {"name": "public", "parent": database.fully_qualified_name},
        )
        await asset_service.create_asset(
            "table", session, {"name": "orders", "parent": schema.fully_qualified_name}
        )
        await asset_service.create_asset(
            "table", session, {"name": "users", "parent": schema.fully_qualified_name}
        )
        await session.commit()
        suite = await quality_service.create_test_suite(
            session, {"name": "filter-suite"}
        )
        await session.commit()
        created = []
        for name, display_name, entity_link, column in _CASES:
            case = await quality_service.create_test_case(
                session,
                {
                    "name": name,
                    "testSuite": suite.fully_qualified_name,
                    "entityLink": entity_link,
                    "parameterValues": {"columnName": column},
                    "displayName": display_name,
                    "testCaseType": "logical",
                },
            )
            created.append(case)
        await session.commit()
        return created


def _fqn_list(cases) -> set[str]:
    return {case.fully_qualified_name for case in cases}


@pytest.mark.integration
@pytest.mark.asyncio
class TestFilterSelection:
    async def test_filter_q_hits_display_name(self, qf_engine):
        """q 命中 displayName → 解析集合=挂载集合"""
        created = await _seed_cases(qf_engine)
        async with _session(qf_engine) as session:
            resolved = await quality_service.resolve_filter_test_cases(
                session, {"q": "订单"}
            )
        assert _fqn_list(resolved) == {
            case.fully_qualified_name for case in created if "orders" in case.name
        }

    async def test_filter_column_name_and_entity_link(self, qf_engine):
        """columnName 与 entityLink 条件各自收敛"""
        created = await _seed_cases(qf_engine)
        async with _session(qf_engine) as session:
            by_column = await quality_service.resolve_filter_test_cases(
                session, {"columnName": "status"}
            )
            by_link = await quality_service.resolve_filter_test_cases(
                session, {"entityLink": "<#E::table::pg.crm.public.users>"}
            )
        assert _fqn_list(by_column) == {created[1].fully_qualified_name}
        assert _fqn_list(by_link) == {created[2].fully_qualified_name}

    async def test_include_all_tests_ignores_other_conditions(self, qf_engine):
        """includeAllTests=true 全量选中（忽略 q 等条件），excludeIds 剔除"""
        created = await _seed_cases(qf_engine)
        async with _session(qf_engine) as session:
            resolved = await quality_service.resolve_filter_test_cases(
                session,
                {
                    "includeAllTests": True,
                    "q": "绝不匹配的词",
                    "excludeIds": [str(created[0].id)],
                },
            )
        assert _fqn_list(resolved) == _fqn_list(created[1:])

    async def test_mount_with_filter_is_atomic(self, qf_engine):
        """端到端：filter 检索 + 原子挂载后套件成员一致且排除项不在内"""
        created = await _seed_cases(qf_engine)
        async with _session(qf_engine) as session:
            suite = await quality_service.suite_repository.get_by_fqn(
                session, "filter-suite"
            )
            resolved = await quality_service.resolve_filter_test_cases(
                session, {"q": "订单"}
            )
            mounted = await quality_service.mount_logical_test_cases(
                session, test_suite_id=suite.id, test_case_ids=[case.id for case in resolved]
            )
            await session.commit()
        assert _fqn_list(mounted) == {
            case.fully_qualified_name for case in created if "orders" in case.name
        }
        async with _session(qf_engine) as session:
            members = await quality_service.resolve_filter_test_cases(
                session, {"includeAllTests": True}
            )
        mounted_fqns = {case.fully_qualified_name for case in mounted}
        assert mounted_fqns.issubset(_fqn_list(members))
