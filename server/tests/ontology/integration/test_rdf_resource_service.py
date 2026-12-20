"""RDF 资源面集成测试（真库）

实体序列化四格式往返、推理血缘投影方向语义、术语关系诊断统计。
itest 专用租户，用后清理。SPARQL 执行面（fuseki 连通）归真机冒烟。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.entities import ASSET_SPECS, GLOSSARY_SPEC
from ontology.services.asset.asset_service import asset_service
from framework.entity.repository import EntityRepository
from ontology.services.glossary.glossary_service import glossary_term_service
from ontology.services.glossary.term_relation_service import term_relation_service
from ontology.services.graph.rdf_resource_service import rdf_resource_service
from ontology.services.search.embedding_provider import set_embedding_provider
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT = "itest-rdf-e"

_CLEANUP = (
    "entity_relation",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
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
async def rdf_engine(postgres_engine):
    register_tenant_auto_filter()
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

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


async def _seed(engine) -> tuple[str, str, str]:
    """表 + 术语表 + 两术语（relatedTo 边），返回 (table_fqn, parent_id, child_id)"""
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
            "table", session, {"name": "orders", "parent": schema.fully_qualified_name}
        )
        await session.commit()
        glossary = await EntityRepository(GLOSSARY_SPEC).create(
            session, name="Sales", payload={"displayName": "销售术语表"}
        )
        parent = await glossary_term_service.create_term(
            session, {"name": "订单", "glossary": glossary.fully_qualified_name}
        )
        child = await glossary_term_service.create_term(
            session,
            {
                "name": "线上订单",
                "glossary": glossary.fully_qualified_name,
                "parent": {"fullyQualifiedName": parent.fully_qualified_name},
            },
        )
        await term_relation_service.add_relation(session, parent.id, child.id, "relatedTo")
        await session.commit()
        return table.fully_qualified_name, parent.id, child.id


@pytest.mark.integration
@pytest.mark.asyncio
class TestEntitySerialization:
    async def test_serialization_formats(self, rdf_engine):
        """表实体四格式序列化均非空且含名称"""
        table_fqn, _, _ = await _seed(rdf_engine)
        async with _session(rdf_engine) as session:
            entity = await EntityRepository(ASSET_SPECS["table"]).get_by_fqn(session, table_fqn)
            for fmt in ("turtle", "jsonld", "rdfxml", "ntriples"):
                media_type, text = await rdf_resource_service.serialize_entity(
                    session, "table", entity.id, fmt
                )
                assert text.strip(), f"{fmt} 序列化为空"
                assert "orders" in text


@pytest.mark.integration
@pytest.mark.asyncio
class TestLineageProjection:
    async def test_direction_semantics(self, rdf_engine):
        """relatedTo 边：out 含后继、in 含前驱、both 全量"""
        _, parent_id, child_id = await _seed(rdf_engine)
        async with _session(rdf_engine) as session:
            out_graph = await rdf_resource_service.lineage_projection(
                session, parent_id, direction="out", depth=2
            )
            in_graph = await rdf_resource_service.lineage_projection(
                session, child_id, direction="in", depth=2
            )
            both_graph = await rdf_resource_service.lineage_projection(
                session, parent_id, direction="both", depth=2
            )
        assert child_id in out_graph["nodes"]
        assert parent_id in in_graph["nodes"]
        assert parent_id in both_graph["nodes"] and child_id in both_graph["nodes"]
        assert out_graph["totalEdges"] == 1


@pytest.mark.integration
@pytest.mark.asyncio
class TestGlossaryRelationsDebug:
    async def test_debug_counts_and_hierarchy(self, rdf_engine):
        """诊断：术语数/层级边计数正确、无悬空引用"""
        _, _, _ = await _seed(rdf_engine)
        async with _session(rdf_engine) as session:
            debug = await rdf_resource_service.glossary_relations_debug(session)
        assert debug["termCount"] == 2
        assert debug["hierarchicalEdgeCount"] == 1
        assert debug["danglingEdges"] == []
