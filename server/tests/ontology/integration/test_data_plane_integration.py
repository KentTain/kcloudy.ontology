"""数据面集成测试（真库，tasks 7.2）

覆盖：样本写入→查询→替换→删除链路、画像 latest/时间窗查询与跨租户隔离、
实体硬删级联清理（主表行/版本快照/关联边/om_sample_data）。
测试租户专用 itest-dp-a/b，用例后按租户清理全部涉及的 ontology 表。
"""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tasks.enums import TaskStatus
from framework.tasks.store_protocol import TaskRecord
from framework.tenant.context import TenantContext
from ontology.entities import ASSET_SPECS, ASSET_V2_SPECS
from framework.entity import repository as entity_repository_module
from ontology.services.entity.data_plane_store import profile_store, sample_data_store
from ontology.services.entity.entity_edge_service import RELATION_USAGE, entity_edge_service
from framework.entity.repository import EntityRepository

TENANT_A = "itest-dp-a"
TENANT_B = "itest-dp-b"

TABLE_FQN = "svc.db.schema.itest_dp_sample"
PROFILE_FQN = "svc.db.schema.itest_dp_profile"
SHARED_FQN = "svc.db.schema.itest_dp_shared"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "om_profile",
    "om_sample_data",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "om_asset_entity_version",
    "om_asset_entity",
    "entity_relation",
)


@pytest_asyncio.fixture()
async def dp_engine(postgres_engine):
    register_tenant_auto_filter()

    async def _cleanup(engine):
        async with engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id IN ('{TENANT_A}', '{TENANT_B}')")
                )

    await _cleanup(postgres_engine)
    yield postgres_engine
    await _cleanup(postgres_engine)


@pytest.fixture(autouse=True)
def _tenant_a():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def no_event_publish(monkeypatch):
    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(entity_repository_module, "event_publisher", stub)


@pytest.fixture()
def hard_delete_consumer(monkeypatch, dp_engine):
    """硬删消费者绑定测试引擎（get_task_session 依赖全局引擎池，测试未初始化）"""
    from ontology.services.entity import entity_hard_delete_service as hds

    @asynccontextmanager
    async def _fake_task_session():
        async with _session(dp_engine) as session:
            yield session

    monkeypatch.setattr(hds, "get_task_session", _fake_task_session)
    return hds.EntityHardDeleteTaskConsumer()


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


def _table_repo() -> EntityRepository:
    return EntityRepository(ASSET_SPECS["table"])


async def _create_table(engine, fqn: str, name: str):
    async with _session(engine) as session:
        entity = await _table_repo().create(
            session,
            name=name,
            payload={"columns": [{"name": "id", "dataType": "INT"}]},
            fully_qualified_name=fqn,
        )
        await session.commit()
        return entity.id


@pytest.mark.integration
@pytest.mark.asyncio
class TestSampleDataRoundTrip:
    async def test_put_get_replace_delete(self, dp_engine):
        await _create_table(dp_engine, TABLE_FQN, "itest_dp_sample")

        rows = {"columns": [{"name": "id"}], "rows": [[1], [2]]}
        async with _session(dp_engine) as session:
            record = await sample_data_store.put(session, "table", TABLE_FQN, rows)
            await session.commit()
            assert record.sample_row_count == 2

        async with _session(dp_engine) as session:
            record = await sample_data_store.get(session, "table", TABLE_FQN)
            assert record is not None
            assert record.rows == rows
            assert record.sample_row_count == 2

        # 整体替换语义：行数随新 body 变化
        async with _session(dp_engine) as session:
            await sample_data_store.put(session, "table", TABLE_FQN, {"rows": [[9]]})
            await session.commit()

        async with _session(dp_engine) as session:
            record = await sample_data_store.get(session, "table", TABLE_FQN)
            assert record.sample_row_count == 1

        async with _session(dp_engine) as session:
            assert await sample_data_store.delete(session, "table", TABLE_FQN) is True
            await session.commit()

        async with _session(dp_engine) as session:
            assert await sample_data_store.get(session, "table", TABLE_FQN) is None
            assert await sample_data_store.delete(session, "table", TABLE_FQN) is False


@pytest.mark.integration
@pytest.mark.asyncio
class TestProfileWindow:
    async def test_latest_and_time_window(self, dp_engine):
        base = datetime.now(timezone.utc).replace(microsecond=0)
        times = [base - timedelta(hours=1), base, base + timedelta(hours=1)]
        async with _session(dp_engine) as session:
            for index, at in enumerate(times):
                await profile_store.add(
                    session,
                    profile_type="table",
                    fqn=PROFILE_FQN,
                    profiled_at=at,
                    metrics={"rowCount": index},
                )
            await profile_store.add(
                session,
                profile_type="column",
                fqn=PROFILE_FQN,
                column_name="amount",
                profiled_at=base + timedelta(hours=2),
                metrics={"nullCount": 0},
            )
            await session.commit()

        async with _session(dp_engine) as session:
            latest = await profile_store.latest(session, profile_type="table", fqn=PROFILE_FQN)
            assert latest.metrics == {"rowCount": 2}

            column_latest = await profile_store.latest(
                session, profile_type="column", fqn=PROFILE_FQN, column_name="amount"
            )
            assert column_latest.metrics == {"nullCount": 0}

            rows = await profile_store.list_window(
                session,
                profile_type="table",
                fqn=PROFILE_FQN,
                start=base,
                end=base + timedelta(hours=1),
            )
            assert [r.metrics["rowCount"] for r in rows] == [1, 2]  # 时间升序 + 闭区间

            column_rows = await profile_store.list_window(
                session, profile_type="column", fqn=PROFILE_FQN, column_name="amount"
            )
            assert len(column_rows) == 1

    async def test_tenant_isolation_on_shared_fqn(self, dp_engine):
        base = datetime.now(timezone.utc).replace(microsecond=0)
        async with _session(dp_engine) as session:
            await profile_store.add(
                session,
                profile_type="table",
                fqn=SHARED_FQN,
                profiled_at=base,
                metrics={"rowCount": 11},
            )
            await session.commit()

        TenantContext.set_tenant_id(TENANT_B)
        async with _session(dp_engine) as session:
            await profile_store.add(
                session,
                profile_type="table",
                fqn=SHARED_FQN,
                profiled_at=base + timedelta(hours=2),
                metrics={"rowCount": 22},
            )
            await session.commit()
        TenantContext.set_tenant_id(TENANT_A)

        # 租户 A 看不到 B 更晚的画像（时间窗与 latest 均租户隔离）
        async with _session(dp_engine) as session:
            latest_a = await profile_store.latest(session, profile_type="table", fqn=SHARED_FQN)
            assert latest_a.metrics == {"rowCount": 11}
            rows_a = await profile_store.list_window(session, profile_type="table", fqn=SHARED_FQN)
            assert len(rows_a) == 1

        TenantContext.set_tenant_id(TENANT_B)
        async with _session(dp_engine) as session:
            latest_b = await profile_store.latest(session, profile_type="table", fqn=SHARED_FQN)
            assert latest_b.metrics == {"rowCount": 22}


@pytest.mark.integration
@pytest.mark.asyncio
class TestHardDeleteCascade:
    async def _count(self, engine, table: str, tenant: str) -> int:
        async with engine.begin() as conn:
            result = await conn.execute(
                text(f"SELECT COUNT(*) FROM ontology.{table} WHERE tenant_id = '{tenant}'")
            )
            return result.scalar_one()

    async def test_hard_delete_removes_entity_version_edges_sample(self, dp_engine, hard_delete_consumer):
        t1_id = await _create_table(dp_engine, TABLE_FQN, "itest_dp_sample")
        t2_id = await _create_table(dp_engine, f"{TABLE_FQN}_dim", "itest_dp_dim")

        async with _session(dp_engine) as session:
            await sample_data_store.put(
                session, "table", TABLE_FQN, {"columns": [], "rows": [[1]]}
            )
            await entity_edge_service.add_edge(
                session,
                relation=RELATION_USAGE,
                from_id=t1_id,
                from_entity="table",
                to_id=t2_id,
                to_entity="table",
                tenant_id=TENANT_A,
            )
            await session.commit()

        assert await self._count(dp_engine, "table_entity", TENANT_A) == 2
        assert await self._count(dp_engine, "table_entity_version", TENANT_A) >= 2
        assert await self._count(dp_engine, "entity_relation", TENANT_A) == 1

        task = TaskRecord(
            id="task-hard-delete",
            tenant_id=TENANT_A,
            task_type="ontology_entity_hard_delete",
            queue="ontology_entity_hard_delete_tasks",
            resource_type="table",
            resource_id=t1_id,
            status=TaskStatus.PENDING,
            config_snapshot={"entityType": "table", "entityId": t1_id, "tenantId": TENANT_A},
            retry_count=0,
            max_retries=3,
            progress=Decimal("0"),
            created_at=datetime.now(timezone.utc),
        )
        consumer = hard_delete_consumer
        await consumer.execute(task, MagicMock())

        # 主表行/版本快照/关联边/样本数据级联清理；t2 不受影响
        assert await self._count(dp_engine, "table_entity", TENANT_A) == 1
        remaining = await self._count(dp_engine, "table_entity_version", TENANT_A)
        async with dp_engine.begin() as conn:
            version_rows = (
                await conn.execute(
                    text("SELECT entity_id FROM ontology.table_entity_version WHERE tenant_id = :t"),
                    {"t": TENANT_A},
                )
            ).fetchall()
        assert all(row[0] == t2_id for row in version_rows)
        assert remaining >= 1
        assert await self._count(dp_engine, "entity_relation", TENANT_A) == 0
        assert await self._count(dp_engine, "om_sample_data", TENANT_A) == 0

    async def test_hard_delete_idempotent_when_entity_missing(self, dp_engine, hard_delete_consumer):
        task = TaskRecord(
            id="task-hard-delete-ghost",
            tenant_id=TENANT_A,
            task_type="ontology_entity_hard_delete",
            queue="ontology_entity_hard_delete_tasks",
            resource_type="table",
            resource_id="ghost-id",
            status=TaskStatus.PENDING,
            config_snapshot={"entityType": "table", "entityId": "ghost-id", "tenantId": TENANT_A},
            retry_count=0,
            max_retries=3,
            progress=Decimal("0"),
            created_at=datetime.now(timezone.utc),
        )
        consumer = hard_delete_consumer
        await consumer.execute(task, MagicMock())  # 幂等跳过不抛错

        assert await self._count(dp_engine, "table_entity", TENANT_A) == 0


# ------------------------------------------------------------------
# C4 任务组 6：entityRelationship 包含链图 + 表 dataModel 挂载
# ------------------------------------------------------------------

DB_FQN = "svc.db"
SCHEMA_FQN = "svc.db.schema"


async def _create_chain(engine):
    """建 database/schema/两表 包含链（服务段 svc 不入库，仅为 FQN 前缀）"""
    from ontology.models.asset import DatabaseEntity, DatabaseSchemaEntity

    async with _session(engine) as session:
        session.add(
            DatabaseEntity(
                name="db",
                fully_qualified_name=DB_FQN,
                version=Decimal("0.1"),
                tenant_id=TENANT_A,
                payload={},
            )
        )
        session.add(
            DatabaseSchemaEntity(
                name="schema",
                fully_qualified_name=SCHEMA_FQN,
                version=Decimal("0.1"),
                tenant_id=TENANT_A,
                payload={},
            )
        )
        await session.commit()
    await _create_table(engine, TABLE_FQN, "itest_dp_sample")
    await _create_table(engine, f"{TABLE_FQN}_dim", "itest_dp_dim")


@pytest.mark.integration
@pytest.mark.asyncio
class TestEntityRelationshipGraph:
    async def _graph(self, engine, fqn: str, **kwargs):
        from ontology.services.entity.entity_relationship_service import (
            entity_relationship_graph,
        )

        async with _session(engine) as session:
            return await entity_relationship_graph(session, fqn, **kwargs)

    async def test_full_containment_graph(self, dp_engine):
        """表根全向图：根 0/上游 -1 -2、docId 边键、服务段不入图"""
        await _create_chain(dp_engine)
        graph = await self._graph(dp_engine, TABLE_FQN)

        nodes = graph["nodes"]
        assert set(nodes) == {TABLE_FQN, SCHEMA_FQN, DB_FQN}
        assert nodes[TABLE_FQN]["nodeDepth"] == 0
        assert nodes[SCHEMA_FQN]["nodeDepth"] == -1
        assert nodes[DB_FQN]["nodeDepth"] == -2
        assert nodes[TABLE_FQN]["entity"]["type"] == "table"
        assert nodes[TABLE_FQN]["entity"]["fullyQualifiedName"] == TABLE_FQN
        assert all(not fqn.endswith("svc") for fqn in nodes)

        assert set(graph["upstreamEdges"]) == {
            f"{SCHEMA_FQN}--->{TABLE_FQN}",
            f"{DB_FQN}--->{SCHEMA_FQN}",
        }
        assert graph["downstreamEdges"] == {}

    async def test_downstream_from_schema_root(self, dp_engine):
        """schema 根下游：两张子表 depth +1，downstreamEdges docId 键"""
        await _create_chain(dp_engine)
        dim_fqn = f"{TABLE_FQN}_dim"
        graph = await self._graph(dp_engine, SCHEMA_FQN)

        nodes = graph["nodes"]
        assert set(nodes) == {SCHEMA_FQN, DB_FQN, TABLE_FQN, dim_fqn}
        assert nodes[TABLE_FQN]["nodeDepth"] == 1
        assert nodes[dim_fqn]["nodeDepth"] == 1
        assert set(graph["downstreamEdges"]) == {
            f"{SCHEMA_FQN}--->{TABLE_FQN}",
            f"{SCHEMA_FQN}--->{dim_fqn}",
        }
        assert set(graph["upstreamEdges"]) == {f"{DB_FQN}--->{SCHEMA_FQN}"}

    async def test_direction_variants(self, dp_engine):
        """direction=Upstream 仅容器链 / Downstream 仅下游"""
        await _create_chain(dp_engine)
        upstream = await self._graph(dp_engine, TABLE_FQN, direction="Upstream")
        assert set(upstream["nodes"]) == {TABLE_FQN, SCHEMA_FQN, DB_FQN}
        assert upstream["downstreamEdges"] == {}

        downstream = await self._graph(dp_engine, TABLE_FQN, direction="Downstream")
        assert set(downstream["nodes"]) == {TABLE_FQN}
        assert downstream["upstreamEdges"] == {}

    async def test_upstream_depth_truncation(self, dp_engine):
        """upstreamDepth=1 截断：仅保留最近容器"""
        await _create_chain(dp_engine)
        graph = await self._graph(dp_engine, TABLE_FQN, upstream_depth=1)
        assert set(graph["nodes"]) == {TABLE_FQN, SCHEMA_FQN}
        assert set(graph["upstreamEdges"]) == {f"{SCHEMA_FQN}--->{TABLE_FQN}"}

    async def test_missing_root_404(self, dp_engine):
        """根实体不存在 404"""
        from ontology.common.exceptions import EntityNotFoundError

        with pytest.raises(EntityNotFoundError):
            await self._graph(dp_engine, "svc.db.schema.ghost")


@pytest.mark.integration
@pytest.mark.asyncio
class TestTableDataModel:
    async def test_mount_readback_version_bump_and_404(self, dp_engine):
        """挂载回读版本递增；幽灵引用 404 且表不变"""
        from fastapi import HTTPException

        from ontology.controllers.entity.data_plane_controller import (
            set_table_data_model as put_table_data_model,
        )

        table_id = await _create_table(dp_engine, TABLE_FQN, "itest_dp_sample")
        async with _session(dp_engine) as session:
            model = await EntityRepository(
                ASSET_V2_SPECS["dashboardDataModel"]
            ).create(session, name="dm_sales", payload={})
            await session.commit()

        async with _session(dp_engine) as session:
            body = await put_table_data_model(
                str(table_id), {"id": str(model.id)}, session
            )
            await session.commit()
        assert body["dataModel"]["id"] == str(model.id)
        assert body["dataModel"]["type"] == "dashboardDataModel"
        assert body["dataModel"]["fullyQualifiedName"] == model.fully_qualified_name
        assert Decimal(str(body["version"])) > Decimal("0.1")

        async with _session(dp_engine) as session:
            with pytest.raises(HTTPException) as exc_info:
                await put_table_data_model(str(table_id), {"id": "ghost-model"}, session)
        assert exc_info.value.status_code == 404

        async with _session(dp_engine) as session:
            table = await _table_repo().get_by_id(session, str(table_id))
            assert table.payload["dataModel"]["id"] == str(model.id)
