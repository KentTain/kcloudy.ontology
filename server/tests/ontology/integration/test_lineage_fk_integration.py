"""FK→血缘候选集成测试（真库）：派生→批量确认→图可见→幂等重跑→标注清理→重确认

itest 租户用后清理；候选派生只读 table_entity payload，不触 AGE 图。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.asset.asset_service import asset_service
from ontology.services.lineage.fk_candidate_service import fk_candidate_service
from ontology.services.lineage.lineage_service import lineage_service
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-lg-fk"

_SQL_TABLES = (
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
    "entity_relation",
)


@pytest_asyncio.fixture()
async def lg_engine(postgres_engine):
    register_tenant_auto_filter()

    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

    async def _cleanup(engine):
        async with engine.begin() as conn:
            for table in _SQL_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT_A}'")
                )

    await _cleanup(postgres_engine)
    yield postgres_engine
    await _cleanup(postgres_engine)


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


async def _seed_fk_tables(engine):
    """pg.crm.public 三表：customers / orders（FK customer_id→customers.id）/ selfref（自引用 FK）"""
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService", session, {"name": "pg", "serviceType": "Postgres"}
        )
        await session.commit()
    async with _session(engine) as session:
        database = await asset_service.create_asset("database", session, {"name": "crm", "parent": "pg"})
        await session.commit()
    async with _session(engine) as session:
        schema = await asset_service.create_asset(
            "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
        )
        await session.commit()

    constraints = {
        "orders": [
            {
                "constraintType": "FOREIGN_KEY",
                "columns": [f"{schema.fully_qualified_name}.orders.customer_id"],
                "referredColumns": [f"{schema.fully_qualified_name}.customers.id"],
            }
        ],
        "selfref": [
            {
                "constraintType": "FOREIGN_KEY",
                "columns": [f"{schema.fully_qualified_name}.selfref.parent_id"],
                "referredColumns": [f"{schema.fully_qualified_name}.selfref.parent_id"],
            }
        ],
    }
    tables = []
    for name in ("customers", "orders", "selfref"):
        async with _session(engine) as session:
            table = await asset_service.create_asset(
                "table", session, {"name": name, "parent": schema.fully_qualified_name}
            )
            if name in constraints:
                table.payload = {**table.payload, "tableConstraints": constraints[name]}
            await session.commit()
            tables.append(table)
    return tables


@pytest.mark.integration
@pytest.mark.asyncio
class TestFkLineageIntegration:
    async def test_fk_candidate_full_chain(self, lg_engine):
        customers, orders, selfref = await _seed_fk_tables(lg_engine)

        # 1) 派生：new=1（customers→orders）+ invalid=1（自引用）
        async with _session(lg_engine) as session:
            derived = await fk_candidate_service.list_candidates(session, "pg")
        assert derived["summary"] == {"new": 1, "linked": 0, "invalid": 1}
        candidate = derived["candidates"][0]
        assert candidate["key"] == f"{customers.fully_qualified_name}|{orders.fully_qualified_name}"
        assert candidate["status"] == "new"

        pair = [
            {"fromFqn": customers.fully_qualified_name, "toFqn": orders.fully_qualified_name}
        ]

        # 2) 批量确认：created
        async with _session(lg_engine) as session:
            confirm = await fk_candidate_service.confirm_candidates(session, pair)
            await session.commit()
        assert confirm["summary"] == {"created": 1, "merged": 0, "error": 0}

        # 3) 落库断言：relation=lineage、方向 from=被引用表、标注完整
        async with _session(lg_engine) as session:
            edges = list(
                (
                    await session.execute(
                        select(EntityRelationEdge).where(
                            EntityRelationEdge.relation == "lineage"
                        )
                    )
                ).scalars().all()
            )
        assert len(edges) == 1
        edge = edges[0]
        assert edge.from_id == str(customers.id)
        assert edge.to_id == str(orders.id)
        assert edge.edge_json["source"] == "Manual"
        assert edge.edge_json["fkConstraint"]["referredColumns"] == [
            f"{customers.fully_qualified_name}.id"
        ]
        assert edge.edge_json["fkConstraint"]["constraintColumns"] == [
            f"{orders.fully_qualified_name}.customer_id"
        ]

        # 4) 幂等重确认：merged 不重复建边
        async with _session(lg_engine) as session:
            again = await fk_candidate_service.confirm_candidates(session, pair)
            await session.commit()
        assert again["summary"] == {"created": 0, "merged": 1, "error": 0}
        async with _session(lg_engine) as session:
            edges = list(
                (
                    await session.execute(
                        select(EntityRelationEdge).where(
                            EntityRelationEdge.relation == "lineage"
                        )
                    )
                ).scalars().all()
            )
        assert len(edges) == 1

        # 5) 图可见：get_lineage 下游含 orders，edgeJson 透出 fkConstraint
        async with _session(lg_engine) as session:
            graph = await lineage_service.get_lineage(
                session,
                collection="tables",
                ref=customers.fully_qualified_name,
                direction="downstream",
            )
        assert orders.fully_qualified_name in {n["fullyQualifiedName"] for n in graph["nodes"]}
        assert graph["edges"][0]["edgeJson"]["fkConstraint"]["derivedAt"] > 0

        # 6) 手工边隔离：无标注纯 Manual 边不被 FK 清理误伤
        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session,
                from_collection="tables",
                from_ref=customers.fully_qualified_name,
                to_collection="tables",
                to_ref=selfref.fully_qualified_name,
                description="手工登记",
            )
            await session.commit()
        async with _session(lg_engine) as session:
            removed = await fk_candidate_service.remove_fk_edges(session, "pg")
            await session.commit()
        assert removed == {"removed": 1}
        async with _session(lg_engine) as session:
            remaining = list(
                (
                    await session.execute(
                        select(EntityRelationEdge).where(
                            EntityRelationEdge.relation == "lineage"
                        )
                    )
                ).scalars().all()
            )
        assert len(remaining) == 1
        assert remaining[0].to_id == str(selfref.id)
        assert "fkConstraint" not in remaining[0].edge_json

        # 7) 清理后重确认（重跑闭环）：created 回到起点
        async with _session(lg_engine) as session:
            rerun = await fk_candidate_service.confirm_candidates(session, pair)
            await session.commit()
        assert rerun["summary"] == {"created": 1, "merged": 0, "error": 0}
