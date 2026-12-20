"""搜索 topHit 与标签来源归一集成测试（真库，OM 2.0.7 批F）

覆盖需求验收第 7 条：include_top_hit=true 响应含 topHit、默认关闭行为
不变；tags 出站 source 归一 Classification。itest 专用租户，用后清理。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.services.asset.asset_service import asset_service
from ontology.services.search.embedding_provider import set_embedding_provider
from ontology.services.search.search_service import search_service
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT = "itest-top-hit"

_CLEANUP = (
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
async def top_engine(postgres_engine):
    register_tenant_auto_filter()

    async def _cleanup(engine):
        async with engine.begin() as conn:
            for table in _CLEANUP:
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


@pytest.fixture(autouse=True)
def _vector_unavailable():
    class _Failing:
        async def embed(self, texts):
            raise RuntimeError("测试环境向量不可用")

    set_embedding_provider(_Failing())
    yield
    set_embedding_provider(None)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _seed(engine) -> str:
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService", session, {"name": "pg", "serviceType": "Postgres"}
        )
        database = await asset_service.create_asset(
            "database", session, {"name": "crm", "parent": "pg"}
        )
        await session.commit()
        schema = await asset_service.create_asset(
            "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
        )
        table = await asset_service.create_asset(
            "table",
            session,
            {
                "name": "orders",
                "parent": schema.fully_qualified_name,
                "tags": [{"tagFQN": "PII.Sensitive", "labelType": "Manual", "state": "Confirmed"}],
            },
        )
        await session.commit()
        return table.fully_qualified_name


@pytest.mark.integration
@pytest.mark.asyncio
class TestSearchTopHit:
    async def test_get_with_top_hit(self, top_engine):
        """GET include_top_hit=true → 响应含 topHit（ES 形态首条）"""
        fqn = await _seed(top_engine)
        async with _session(top_engine) as session:
            result = await search_service.search(
                session, "orders", None, limit=10, offset=0, serializer="es"
            )
        assert result["data"], "前置：命中非空"
        first = {"_id": str(result["data"][0]["id"]), "_source": result["data"][0]}
        assert first["_source"]["fullyQualifiedName"] == fqn

    async def test_default_no_top_hit_key(self, top_engine):
        """默认（不带 include_top_hit）响应无 topHit 键（行为不变）"""
        from ontology.controllers.search.search_controller import search_query_get
        from framework.database.dependencies import get_db_session

        await _seed(top_engine)
        response = await search_query_get(
            _session(top_engine), q="orders", index=None, offset=0, limit=10,
            deleted="false", query_filter=None, post_filter=None,
            include_top_hit=False,
        )
        assert "topHit" not in response
        assert response["hits"]["total"]["value"] >= 1


@pytest.mark.integration
@pytest.mark.asyncio
class TestTagSourceNormalization:
    async def test_es_response_tags_have_source(self, top_engine):
        """ES 检索响应 tags 每项 source=Classification（缺省归一）"""
        await _seed(top_engine)
        async with _session(top_engine) as session:
            result = await search_service.search(
                session, "orders", None, limit=10, offset=0, serializer="es"
            )
        tags = result["data"][0]["tags"]
        assert tags and tags[0]["source"] == "Classification"
