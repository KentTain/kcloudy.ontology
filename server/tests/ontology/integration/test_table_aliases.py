"""表别名（OM 2.0.7 aliases）集成测试（真库）

覆盖设计 §2.1：payload 透传往返（extra=allow）、GET 原样返回、
q 命中 aliases 精确通道与全文通道。itest 专用租户，用后清理。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.entities import ASSET_SPECS
from ontology.services.asset.asset_service import asset_service
from framework.entity.repository import EntityRepository
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.search.embedding_provider import set_embedding_provider
from ontology.services.search.search_service import search_service
from metadata_ingestion.services.service.service_service import service_service

TENANT = "itest-table-alias"

_MI_TABLES = {"service_entity", "service_entity_version"}

_CLEANUP_TABLES = (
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
async def catalog_engine(postgres_engine):
    register_tenant_auto_filter()

    async def _cleanup(engine):
        async with engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(
                        f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT}'"
                    )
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


@pytest.fixture(autouse=True)
def _vector_unavailable():
    """向量通道不可用（纯全文确定性环境）"""

    class _Failing:
        async def embed(self, texts):
            raise RuntimeError("测试环境向量不可用")

    set_embedding_provider(_Failing())
    yield
    set_embedding_provider(None)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _seed_table(engine, *, aliases: list[str] | None = None):
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService",
            session,
            {"name": "pg", "serviceType": "Postgres"},
        )
        database = await asset_service.create_asset(
            "database", session, {"name": "crm", "parent": "pg"}
        )
        schema = await asset_service.create_asset(
            "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
        )
        await session.commit()
        body: dict = {"name": "orders", "parent": schema.fully_qualified_name}
        if aliases is not None:
            body["aliases"] = aliases
        table = await asset_service.create_asset("table", session, body)
        await session.commit()
        return table.fully_qualified_name


@pytest.mark.integration
@pytest.mark.asyncio
class TestTableAliases:
    async def test_aliases_roundtrip_and_response(self, catalog_engine):
        """创建含 aliases 的表 → GET 原样返回；payload 平铺不经裁剪"""
        fqn = await _seed_table(
            catalog_engine, aliases=["crm.public.订单", "销售主表"]
        )
        async with _session(catalog_engine) as session:
            entity = await EntityRepository(ASSET_SPECS["table"]).get_by_fqn(
                session, fqn
            )
            assert entity is not None
            assert entity.payload["aliases"] == ["crm.public.订单", "销售主表"]
            response = entity_to_om_dict(entity, fields={"owner"})
            assert response["aliases"] == ["crm.public.订单", "销售主表"]

    async def test_search_hits_alias_exact_channel(self, catalog_engine):
        """q = 别名全串 → 精确通道命中该表"""
        fqn = await _seed_table(catalog_engine, aliases=["销售订单同步表"])
        async with _session(catalog_engine) as session:
            result = await search_service.search(
                session, "销售订单同步表", {"entityType": "table"}, limit=10, offset=0
            )
        fqns = [item["fullyQualifiedName"] for item in result["data"]]
        assert fqn in fqns

    async def test_search_hits_alias_fulltext_channel(self, catalog_engine):
        """q 为别名内的分词词项组合 → 全文通道命中该表

        jieba 语义：整词 token 与子串不对齐时不命中（与 displayName 全文
        行为一致），此处用别名 "销售订单同步表" 的稳定子词 "销售订单" 断言。
        """
        fqn = await _seed_table(catalog_engine, aliases=["销售订单同步表"])
        async with _session(catalog_engine) as session:
            result = await search_service.search(
                session, "销售订单", {"entityType": "table"}, limit=10, offset=0
            )
        fqns = [item["fullyQualifiedName"] for item in result["data"]]
        assert fqn in fqns

    async def test_no_aliases_no_regression(self, catalog_engine):
        """无别名表：q 检索行为不变（别名通道空配不炸）"""
        fqn = await _seed_table(catalog_engine)
        async with _session(catalog_engine) as session:
            result = await search_service.search(
                session, "orders", {"entityType": "table"}, limit=10, offset=0
            )
        fqns = [item["fullyQualifiedName"] for item in result["data"]]
        assert fqn in fqns
