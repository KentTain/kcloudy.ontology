"""OpenLineage 事件接收集成测试（真库，三期 7.3）

覆盖：单事件转写落血缘边、重复事件幂等、映射失败跳过明细、
批量逐事件独立事务（部分失败隔离）、跨租户隔离。
itest 专用租户（itest-ol-*）用后清理。
"""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.asset.asset_service import asset_service
from ontology.services.lineage.lineage_service import LINEAGE_RELATION, lineage_service
from ontology.services.lineage.openlineage_service import (
    ingest_openlineage_batch,
    ingest_openlineage_event,
)
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-ol-a"
TENANT_B = "itest-ol-b"

_SQL_TABLES = (
    "entity_relation",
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
async def ol_engine(postgres_engine):
    register_tenant_auto_filter()
    async with postgres_engine.begin() as conn:
        for table in _SQL_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE 'itest-ol%'")
            )
    yield postgres_engine
    async with postgres_engine.begin() as conn:
        for table in _SQL_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE 'itest-ol%'")
            )


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(er, "event_publisher", stub)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _lineage_edge_count(engine) -> int:
    # 实体列形态计数：纯聚合 select_from 不进 column_descriptions，租户自动过滤
    # （with_loader_criteria）不生效会数进他租户血缘边（如零值租户种子边）
    async with _session(engine) as session:
        return int(
            (
                await session.execute(
                    select(func.count(EntityRelationEdge.id)).where(
                        EntityRelationEdge.relation == LINEAGE_RELATION
                    )
                )
            ).scalar_one()
        )


def _event(job: str, inputs: list[str], outputs: list[str]) -> dict:
    return {
        "job": {"name": job},
        "inputs": [{"namespace": "pg.crm.public", "name": name} for name in inputs],
        "outputs": [{"namespace": "pg.crm.public", "name": name} for name in outputs],
    }


@pytest.mark.integration
@pytest.mark.asyncio
class TestOpenLineageIntegration:
    async def _seed_two_tables(self, engine):
        async with _session(engine) as session:
            await service_service.create_service(
                "databaseService", session, {"name": "pg", "serviceType": "Postgres"}
            )
            await session.commit()
        async with _session(engine) as session:
            database = await asset_service.create_asset(
                "database", session, {"name": "crm", "parent": "pg"}
            )
            await session.commit()
        async with _session(engine) as session:
            schema = await asset_service.create_asset(
                "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
            )
            await session.commit()
        async with _session(engine) as session:
            customers = await asset_service.create_asset(
                "table", session, {"name": "customers", "parent": schema.fully_qualified_name}
            )
            await session.commit()
        async with _session(engine) as session:
            orders = await asset_service.create_asset(
                "table", session, {"name": "orders", "parent": schema.fully_qualified_name}
            )
            await session.commit()
        return customers, orders

    async def test_single_event_creates_lineage_edge(self, ol_engine):
        """customers → orders 输入输出对转写为血缘边（edge_json 带 job 标记）"""
        customers, orders = await self._seed_two_tables(ol_engine)
        async with _session(ol_engine) as session:
            outcome = await ingest_openlineage_event(
                session, _event("daily_etl", ["customers"], ["orders"])
            )
            await session.commit()

        assert outcome["job"] == "daily_etl"
        assert outcome["skipped"] == []
        assert outcome["edges"] == [
            {
                "from": customers.fully_qualified_name,
                "to": orders.fully_qualified_name,
                "edgeId": outcome["edges"][0]["edgeId"],
            }
        ]
        async with _session(ol_engine) as session:
            edge = (
                await session.execute(
                    select(EntityRelationEdge).where(
                        EntityRelationEdge.relation == LINEAGE_RELATION
                    )
                )
            ).scalars().one()
        assert str(edge.from_id) == str(customers.id)
        assert str(edge.to_id) == str(orders.id)
        assert edge.edge_json.get("description") == "openlineage:daily_etl"
        assert edge.edge_json.get("source") == "OpenLineage"

    async def test_reingest_same_event_is_idempotent(self, ol_engine):
        """重复事件不重复建边（幂等 upsert 返回同一条边）"""
        await self._seed_two_tables(ol_engine)
        async with _session(ol_engine) as session:
            first = await ingest_openlineage_event(
                session, _event("daily_etl", ["customers"], ["orders"])
            )
            await session.commit()
            second = await ingest_openlineage_event(
                session, _event("daily_etl", ["customers"], ["orders"])
            )
            await session.commit()

        assert first["edges"][0]["edgeId"] == second["edges"][0]["edgeId"]
        assert await _lineage_edge_count(ol_engine) == 1

    async def test_mapping_failure_skipped_with_detail(self, ol_engine):
        """无法映射的 dataset 记入 skipped 明细，不产生孤儿边"""
        await self._seed_two_tables(ol_engine)
        async with _session(ol_engine) as session:
            outcome = await ingest_openlineage_event(
                session, _event("ghost_job", ["no_such_table"], ["orders"])
            )
            await session.commit()

        assert outcome["edges"] == []
        assert len(outcome["skipped"]) == 1
        assert outcome["skipped"][0]["dataset"]["name"] == "no_such_table"
        assert outcome["skipped"][0]["reason"]
        assert await _lineage_edge_count(ol_engine) == 0

    async def test_batch_partial_failure_isolated(self, ol_engine):
        """批量：合法事件与自环事件混合，逐事件独立事务，部分失败不回滚整批"""
        await self._seed_two_tables(ol_engine)

        @asynccontextmanager
        async def session_factory():
            session = _session(ol_engine)
            try:
                yield session
            finally:
                await session.close()

        report = await ingest_openlineage_batch(
            session_factory,
            [
                _event("daily_etl", ["customers"], ["orders"]),
                _event("self_loop", ["orders"], ["orders"]),
            ],
        )
        assert report["total"] == 2
        assert report["succeeded"] == 1
        assert report["failed"] == 1
        assert report["results"][0]["ok"] is True
        assert report["results"][0]["edges"]
        assert report["results"][1]["ok"] is False
        assert "自环" in report["results"][1]["error"]
        # 合法事件已独立提交落库
        assert await _lineage_edge_count(ol_engine) == 1

    async def test_cross_tenant_isolation(self, ol_engine):
        """跨租户：B 租户上下文无法解析 A 租户 dataset，全部跳过不建边"""
        await self._seed_two_tables(ol_engine)
        TenantContext.set_tenant_id(TENANT_B)
        try:
            async with _session(ol_engine) as session:
                outcome = await ingest_openlineage_event(
                    session, _event("cross_tenant", ["customers"], ["orders"])
                )
                await session.commit()
        finally:
            TenantContext.set_tenant_id(TENANT_A)

        assert outcome["edges"] == []
        assert len(outcome["skipped"]) == 2
        assert await _lineage_edge_count(ol_engine) == 0

    async def test_lineage_graph_query_reflects_ingested_edge(self, ol_engine):
        """转写后的边可经血缘图查询读回（downstream 方向）"""
        await self._seed_two_tables(ol_engine)
        async with _session(ol_engine) as session:
            await ingest_openlineage_event(
                session, _event("daily_etl", ["customers"], ["orders"])
            )
            await session.commit()
            graph = await lineage_service.get_lineage(
                session,
                collection="tables",
                ref="pg.crm.public.customers",
                direction="downstream",
            )

        node_fqns = {node["fullyQualifiedName"] for node in graph["nodes"]}
        assert "pg.crm.public.customers" in node_fqns
        assert "pg.crm.public.orders" in node_fqns
        assert len(graph["edges"]) == 1
