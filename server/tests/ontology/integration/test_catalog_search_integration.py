"""目录与搜索集成测试（真库）

覆盖 specs/ontology-catalog 场景：中文检索命中、结构化过滤叠加与分面收敛、
空结果、向量降级纯全文、检索租户隔离。itest 专用租户，用后清理。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.services.asset.asset_service import asset_service
from ontology.services.classification.classification_service import tag_service
from ontology.services.search.embedding_provider import set_embedding_provider
from ontology.services.search.search_service import search_service
from metadata_ingestion.services.service.service_service import service_service
from ontology.services.classification.tag_application_service import tag_application_service

TENANT_A = "itest-cat-a"
TENANT_B = "itest-cat-b"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
    "classification_entity_version",
    "classification_entity",
    "tag_entity_version",
    "tag_entity",
    "entity_embedding",
    "entity_relation",
)


@pytest_asyncio.fixture()
async def catalog_engine(postgres_engine):
    register_tenant_auto_filter()

    async def _cleanup(engine):
        async with engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(
                        f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id IN ('{TENANT_A}', '{TENANT_B}')"
                    )
                )

    await _cleanup(postgres_engine)
    yield postgres_engine
    await _cleanup(postgres_engine)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()
    set_embedding_provider(None)


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(er, "event_publisher", stub)


@pytest.fixture(autouse=True)
def _vector_unavailable():
    """向量通道统一不可用（降级为纯全文的确定性环境）"""

    class _Failing:
        async def embed(self, texts):
            raise RuntimeError("测试环境向量不可用")

    set_embedding_provider(_Failing())
    yield
    set_embedding_provider(None)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _seed_catalog(engine):
    """租户 A：服务/库/Schema/两表（其一挂 PII.Sensitive 标签）"""
    async with _session(engine) as session:
        from framework.entity.repository import EntityRepository
        from ontology.entities import CLASSIFICATION_SPEC

        cls_repo = EntityRepository(CLASSIFICATION_SPEC)
        await cls_repo.create(session, name="PII", payload={"mutuallyExclusive": False})
        await tag_service.create_tag(session, {"name": "Sensitive", "classification": "PII"})
        await session.commit()

    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService",
            session,
            {"name": "pg", "serviceType": "Postgres"},
        )
        await session.commit()
    async with _session(engine) as session:
        database = await asset_service.create_asset(
            "database", session, {"name": "crm", "parent": "pg"}
        )
        await session.commit()
        return database.fully_qualified_name


async def _create_tables(engine, schema_fqn: str):
    async with _session(engine) as session:
        orders = await asset_service.create_asset(
            "table",
            session,
            {
                "name": "orders",
                "parent": schema_fqn,
                "displayName": "客户订单表",
                "description": "存储客户提交的订单主数据",
                "columns": [{"name": "id", "dataType": "BIGINT"}],
            },
        )
        customers = await asset_service.create_asset(
            "table",
            session,
            {"name": "customers", "parent": schema_fqn, "displayName": "客户表"},
        )
        await session.commit()
        return orders, customers


@pytest.mark.integration
@pytest.mark.asyncio
class TestCatalogSearchIntegration:
    async def test_chinese_fulltext_search_hits(self, catalog_engine):
        """中文关键词检索：jieba 全文命中订单表"""
        database_fqn = await _seed_catalog(catalog_engine)
        async with _session(catalog_engine) as session:
            schema = await asset_service.create_asset(
                "databaseSchema", session, {"name": "public", "parent": database_fqn}
            )
            await session.commit()
            schema_fqn = schema.fully_qualified_name
        orders, _ = await _create_tables(catalog_engine, schema_fqn)

        async with _session(catalog_engine) as session:
            result = await search_service.search(
                session, "客户订单", {"entityType": "table"}, limit=10, offset=0
            )
        fqns = [item["fullyQualifiedName"] for item in result["data"]]
        assert orders.fully_qualified_name in fqns

    async def test_filter_stack_with_tag(self, catalog_engine):
        """过滤叠加：entityType + tag 同时命中仅返回挂标签的表，分面同步收敛"""
        database_fqn = await _seed_catalog(catalog_engine)
        async with _session(catalog_engine) as session:
            schema = await asset_service.create_asset(
                "databaseSchema", session, {"name": "public", "parent": database_fqn}
            )
            await session.commit()
            schema_fqn = schema.fully_qualified_name
        orders, customers = await _create_tables(catalog_engine, schema_fqn)

        async with _session(catalog_engine) as session:
            await tag_application_service.apply_tag(
                session, "tables", orders.fully_qualified_name, "PII.Sensitive"
            )
            await session.commit()

        async with _session(catalog_engine) as session:
            result = await search_service.search(
                session,
                "客户",
                {"entityType": "table", "tag": "PII.Sensitive"},
                limit=10,
                offset=0,
            )
        fqns = [item["fullyQualifiedName"] for item in result["data"]]
        assert orders.fully_qualified_name in fqns
        assert customers.fully_qualified_name not in fqns

        facets = await search_service.facets(
            _session(catalog_engine), {"entityType": "table", "tag": "PII.Sensitive"}
        )
        table_facet = next(f for f in facets["entityType"] if f["name"] == "table")
        assert table_facet["count"] == 1

    async def test_empty_result_returns_zero_facets(self, catalog_engine):
        await _seed_catalog(catalog_engine)
        async with _session(catalog_engine) as session:
            result = await search_service.search(
                session, "绝不存在的关键词xyzq", {"entityType": "table"}, limit=10, offset=0
            )
        assert result["data"] == []
        assert result["total"] == 0

        facets = await search_service.facets(
            _session(catalog_engine), {"entityType": "table"}
        )
        assert facets["entityType"] == []

    async def test_tenant_isolation_in_search(self, catalog_engine):
        """租户隔离：A/B 各建同名表，A 检索只见 A 的"""
        database_fqn = await _seed_catalog(catalog_engine)
        async with _session(catalog_engine) as session:
            schema = await asset_service.create_asset(
                "databaseSchema", session, {"name": "public", "parent": database_fqn}
            )
            await session.commit()
            schema_fqn = schema.fully_qualified_name
        orders_a, _ = await _create_tables(catalog_engine, schema_fqn)

        TenantContext.set_tenant_id(TENANT_B)
        async with _session(catalog_engine) as session:
            await service_service.create_service(
                "databaseService", session, {"name": "pg", "serviceType": "Postgres"}
            )
            await session.commit()
        async with _session(catalog_engine) as session:
            database_b = await asset_service.create_asset(
                "database", session, {"name": "crm", "parent": "pg"}
            )
            await session.commit()
        async with _session(catalog_engine) as session:
            schema_b = await asset_service.create_asset(
                "databaseSchema", session, {"name": "public", "parent": database_b.fully_qualified_name}
            )
            await session.commit()
        async with _session(catalog_engine) as session:
            orders_b = await asset_service.create_asset(
                "table",
                session,
                {"name": "orders", "parent": schema_b.fully_qualified_name, "displayName": "客户订单表"},
            )
            await session.commit()

        async with _session(catalog_engine) as session:
            result = await search_service.search(
                session, "订单", {"entityType": "table"}, limit=10, offset=0
            )
        ids = [item["id"] for item in result["data"]]
        assert orders_b.id in ids
        assert orders_a.id not in ids

    async def test_es_aggregations_service_type_via_service_ref(self, catalog_engine):
        """Alon 探索树契约：子实体 serviceType 按服务引用反规范化（数据库树多级下钻）

        database/databaseSchema/table 实体 payload 不带 serviceType 键，桶与
        过滤须经 payload.service 引用回查服务实体（OM ES 文档口径）。
        """
        database_fqn = await _seed_catalog(catalog_engine)
        async with _session(catalog_engine) as session:
            schema = await asset_service.create_asset(
                "databaseSchema", session, {"name": "public", "parent": database_fqn}
            )
            await session.commit()
            schema_fqn = schema.fully_qualified_name
        await _create_tables(catalog_engine, schema_fqn)

        async with _session(catalog_engine) as session:
            aggregations = await search_service.es_aggregations(session, None, index="database")
        assert aggregations["serviceType"]["buckets"] == [{"key": "Postgres", "doc_count": 1}]

        async with _session(catalog_engine) as session:
            filtered = await search_service.es_aggregations(
                session,
                {"query": {"bool": {"must": [{"term": {"serviceType": "Postgres"}}]}}},
                index="dataAsset",
            )
        service_buckets = {
            bucket["key"] for bucket in filtered["service.displayName.keyword"]["buckets"]
        }
        assert "pg" in service_buckets
        entity_types = {bucket["key"] for bucket in filtered["entityType"]["buckets"]}
        assert {"database", "databaseSchema", "table", "databaseService"} <= entity_types
