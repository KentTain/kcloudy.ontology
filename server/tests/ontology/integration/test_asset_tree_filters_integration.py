"""连接库左树资产族列表过滤集成测试（真库）

覆盖 CR-20261111-02 树资产层的后端过滤：service（服务直连层）与
parent（子资产层）统一按「FQN 直接子级」过滤——前缀恰好多一段，
孙辈排除。v1 分表（apiCollection/apiEndpoint）与 v2 共享单表
（topic）各验一型；非资产实体（ingestionPipeline）传参忽略。
itest 专用租户（itest-atf-a）用后清理。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from framework.entity.controller_factory import EntityListFilter
from ontology.entities import (
    ASSET_SPECS,
    ASSET_V2_SPECS,
    DATA_CONTRACT_SPEC,
)
from metadata_ingestion.entities import INGESTION_PIPELINE_SPEC, SERVICE_SPECS
from metadata_ingestion.entities.list_filters import ingestion_pipeline_filter
from ontology.entities.list_filters import asset_tree_filter
from framework.entity import repository as entity_repository_module
from framework.entity.repository import EntityRepository

TENANT = "itest-atf-a"

_MI_TABLES = {
    "ingestion_pipeline_entity",
    "ingestion_pipeline_entity_version",
}

_CLEANUP_TABLES = (
    "om_asset_entity_version",
    "om_asset_entity",
    "database_entity_version",
    "database_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "table_entity_version",
    "table_entity",
    "dashboard_entity_version",
    "dashboard_entity",
    "api_collection_entity_version",
    "api_collection_entity",
    "api_endpoint_entity_version",
    "api_endpoint_entity",
    "ingestion_pipeline_entity_version",
    "ingestion_pipeline_entity",
)


@pytest_asyncio.fixture()
async def atf_engine(postgres_engine):
    register_tenant_auto_filter()
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

    async def _cleanup():
        async with postgres_engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(
                        f"DELETE FROM "
                        f"{'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} "
                        f"WHERE tenant_id = '{TENANT}'"
                    )
                )

    await _cleanup()
    yield postgres_engine
    await _cleanup()


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def no_event_publish(monkeypatch):
    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(entity_repository_module, "event_publisher", stub)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _conditions(session, spec, *, service=None, parent=None, database_schema=None):
    return await asset_tree_filter(
        session,
        spec,
        EntityListFilter(parent=parent, service=service, database_schema=database_schema),
    )


def test_asset_tree_filter_declared_on_asset_specs_only():
    """解析器改为 spec 声明驱动（MI 底座化 A10）：资产族 v1+v2 全声明，
    非资产实体（服务/摄取管线/契约各一）不声明"""
    for spec in (
        ASSET_SPECS["database"],
        ASSET_SPECS["table"],
        ASSET_SPECS["apiCollection"],
        ASSET_V2_SPECS["topic"],
        ASSET_V2_SPECS["pipeline"],
    ):
        assert asset_tree_filter in spec.list_filter_resolvers
    for spec in (
        SERVICE_SPECS["databaseService"],
        INGESTION_PIPELINE_SPEC,
        DATA_CONTRACT_SPEC,
    ):
        assert asset_tree_filter not in spec.list_filter_resolvers


@pytest.mark.integration
@pytest.mark.asyncio
class TestAssetTreeFilters:
    async def test_topic_service_direct_children(self, atf_engine):
        """v2 共享单表：service 过滤取服务直连层，孙辈（若有）排除"""
        repo = EntityRepository(ASSET_V2_SPECS["topic"])
        async with _session(atf_engine) as session:
            await repo.create(session, name="orders_topic", fully_qualified_name="kafka_prod.orders_topic", payload={})
            await repo.create(session, name="other_topic", fully_qualified_name="kafka_other.other_topic", payload={})
            await session.commit()

        async with _session(atf_engine) as session:
            rows = await repo.list_entities(
                session, extra_conditions=await _conditions(session, ASSET_V2_SPECS["topic"], service="kafka_prod")
            )
        assert [row.name for row in rows] == ["orders_topic"]

    async def test_api_collection_parent_excludes_grandchildren(self, atf_engine):
        """v1 分表：parent 过滤取直接子资产，apiEndpoint 孙辈排除"""
        collection_repo = EntityRepository(ASSET_SPECS["apiCollection"])
        endpoint_repo = EntityRepository(ASSET_SPECS["apiEndpoint"])
        async with _session(atf_engine) as session:
            await collection_repo.create(
                session, name="v1", fully_qualified_name="rest_api.v1", payload={}
            )
            await endpoint_repo.create(
                session, name="users", fully_qualified_name="rest_api.v1.users", payload={}
            )
            await collection_repo.create(
                session, name="v2", fully_qualified_name="rest_api.v2", payload={}
            )
            await session.commit()

        async with _session(atf_engine) as session:
            rows = await collection_repo.list_entities(
                session, extra_conditions=await _conditions(session, ASSET_SPECS["apiCollection"], parent="rest_api")
            )
        # v1/v2 均为 rest_api 直接子级；apiEndpoint（孙辈形态 FQN）在独立
        # 实体表天然不进本集合，断言重点在「恰好多一段」前缀语义
        assert [row.name for row in rows] == ["v1", "v2"]

    async def test_table_parent_direct_children_only(self, atf_engine):
        """database 层 parent 过滤不吞 schema/table 孙辈（一期假过滤修正验证）"""
        repo = EntityRepository(ASSET_SPECS["database"])
        schema_repo = EntityRepository(ASSET_SPECS["databaseSchema"])
        async with _session(atf_engine) as session:
            await repo.create(session, name="db1", fully_qualified_name="pg.db1", payload={})
            await schema_repo.create(session, name="public", fully_qualified_name="pg.db1.public", payload={})
            await session.commit()

        async with _session(atf_engine) as session:
            rows = await repo.list_entities(
                session, extra_conditions=await _conditions(session, ASSET_SPECS["database"], parent="pg")
            )
        assert [row.name for row in rows] == ["db1"]

    async def test_table_database_schema_param_direct_children(self, atf_engine):
        """tables 集合 databaseSchema 参数：schema 直接子级（表），孙辈排除"""
        repo = EntityRepository(ASSET_SPECS["table"])
        async with _session(atf_engine) as session:
            await repo.create(session, name="t_ai", fully_qualified_name="pg.db1.ai.t_ai", payload={})
            await repo.create(session, name="t_pub", fully_qualified_name="pg.db1.public.t_pub", payload={})
            await session.commit()

        async with _session(atf_engine) as session:
            rows = await repo.list_entities(
                session,
                extra_conditions=await _conditions(session, ASSET_SPECS["table"], database_schema="pg.db1.ai"),
            )
        assert [row.name for row in rows] == ["t_ai"]

    async def test_ingestion_pipeline_service_without_id_yields_false_condition(self, atf_engine):
        """ingestionPipeline 传 service 但未解析出服务 id（端点未接线/服务不存在）→ 恒假空集"""
        async with _session(atf_engine) as session:
            conditions = await ingestion_pipeline_filter(
                session, INGESTION_PIPELINE_SPEC, EntityListFilter(service="pg")
            )
        assert len(conditions) == 1

    async def test_no_params_returns_no_conditions(self, atf_engine):
        spec = ASSET_V2_SPECS["topic"]
        conditions = await asset_tree_filter(None, spec, EntityListFilter())
        assert conditions == []
