"""资产实体族 v2 集成测试（真库，一期任务 6.3）

D8 共享单表跨租户/跨类型零副作用、异步硬删级联清理（主行/版本/边）与幂等、
vote 边表真相与 payload 冗余计数一致性、myData owner+关注并集过滤。
直跑开发库：om_asset_entity 为共享表不 drop，仅清理本测试租户数据行。
"""

from contextlib import asynccontextmanager
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tasks.store_protocol import TaskRecord
from framework.tenant.context import TenantContext
from ontology.entities import ASSET_V2_SPECS
from ontology.listeners.services.queue import (
    graph_projection_consumer as projection_module,
)
from ontology.models import Base
from metadata_ingestion.models.data_plane import OmPipelineRun
from ontology.models.entity_data_plane import OmProfile, OmSampleData
from ontology.models.asset import OmAssetEntity, OmAssetEntityVersion
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.search import embedding_service as embedding_module
from ontology.services.entity import entity_hard_delete_service as hard_delete_module
from framework.entity import repository as entity_repository_module
from framework.entity.repository import EntityRepository
from ontology.services.entity.entity_social_service import entity_social_service
from ontology.services.entity.ownership_service import ownership_service

TENANT_A = "itest-tenant-a"
TENANT_B = "itest-tenant-b"


@pytest_asyncio.fixture()
async def itest_v2(postgres_engine):
    """确保共享表存在（checkfirst 跳过），测试后按租户清理数据行"""
    from framework.database.interceptors.query import register_tenant_auto_filter

    register_tenant_auto_filter()

    tables = [
        OmAssetEntity.__table__,
        OmAssetEntityVersion.__table__,
        EntityRelationEdge.__table__,
        OmSampleData.__table__,
        OmProfile.__table__,
        OmPipelineRun.__table__,
    ]
    async with postgres_engine.begin() as conn:
        await conn.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    yield postgres_engine
    async with postgres_engine.begin() as conn:
        for table in tables:
            await conn.execute(
                delete(table).where(table.c.tenant_id.in_([TENANT_A, TENANT_B]))
            )


@pytest.fixture()
def no_side_channel(monkeypatch):
    """隔离三副作用通道：事件发布/向量嵌入/图谱投影（调用点延迟 import，patch 模块属性生效）"""
    publisher = MagicMock()
    publisher.publish = AsyncMock()
    monkeypatch.setattr(entity_repository_module, "event_publisher", publisher)
    monkeypatch.setattr(embedding_module, "submit_embedding_task", AsyncMock())
    monkeypatch.setattr(projection_module, "submit_graph_projection_task", AsyncMock())


@pytest.fixture()
def topic_repository() -> EntityRepository:
    return EntityRepository(ASSET_V2_SPECS["topic"])


@pytest.fixture()
def chart_repository() -> EntityRepository:
    return EntityRepository(ASSET_V2_SPECS["chart"])


@pytest.fixture(autouse=True)
def tenant_context():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


@pytest.mark.integration
@pytest.mark.asyncio
class TestAssetV2Integration:
    """真库 v2 资产行为"""

    async def test_type_and_tenant_isolation_no_side_effects(
        self, itest_v2, topic_repository, chart_repository, no_side_channel
    ):
        """场景：D8 隔离——跨租户 404 零副作用；共享单表内同 FQN 跨类型互不可见"""
        async with _session(itest_v2) as session:
            entity_a = await topic_repository.create(
                session, name="itest-v2-shared", payload={"who": "A"}
            )
            await session.commit()

        TenantContext.set_tenant_id(TENANT_B)
        async with _session(itest_v2) as session:
            assert await topic_repository.get_by_fqn(session, "itest-v2-shared") is None
            assert await chart_repository.get_by_fqn(session, "itest-v2-shared") is None
            rows = (await session.execute(select(OmAssetEntity))).scalars().all()
            assert rows == []  # 租户 B 对共享表零可见行（零副作用）

            entity_b = await topic_repository.create(
                session, name="itest-v2-shared", payload={"who": "B"}
            )
            await session.commit()
            assert entity_b.tenant_id == TENANT_B

            # 同租户同 FQN：topic 可见、chart 不可见（entity_type 隔离）
            found_b = await topic_repository.get_by_fqn(session, "itest-v2-shared")
            assert found_b.id == entity_b.id
            assert await chart_repository.get_by_fqn(session, "itest-v2-shared") is None

        TenantContext.set_tenant_id(TENANT_A)
        async with _session(itest_v2) as session:
            found_a = await topic_repository.get_by_fqn(session, "itest-v2-shared")
            assert found_a.id == entity_a.id
            assert found_a.payload["who"] == "A"

    async def test_async_hard_delete_cascades_and_idempotent(
        self, itest_v2, topic_repository, no_side_channel, monkeypatch
    ):
        """场景：异步硬删消费者级联清理主行/版本/边，二次执行幂等跳过"""
        async with _session(itest_v2) as session:
            entity = await topic_repository.create(session, name="itest-v2-doomed", payload={})
            await session.commit()

        async with _session(itest_v2) as session:
            await topic_repository.update_entity(session, entity.id, payload={"note": "v2"})
            await entity_social_service.add_follower(session, topic_repository, entity.id, "u1")
            await entity_social_service.vote(session, topic_repository, entity.id, "u1", "up")
            await session.commit()

        async with _session(itest_v2) as session:
            versions = await topic_repository.list_versions(session, entity.id)
            assert len(versions) == 3
            edges = (
                (
                    await session.execute(
                        select(EntityRelationEdge).where(EntityRelationEdge.to_id == entity.id)
                    )
                )
                .scalars()
                .all()
            )
            assert {e.relation for e in edges} == {"followerOf", "voteOf"}

        record = TaskRecord(
            id="itest-hard-delete-1",
            tenant_id=TENANT_A,
            task_type=hard_delete_module.HARD_DELETE_TASK_TYPE,
            config_snapshot={
                "entityType": "topic",
                "entityId": entity.id,
                "tenantId": TENANT_A,
            },
            resource_type="topic",
            resource_id=entity.id,
        )

        @asynccontextmanager
        async def _task_session():
            async with _session(itest_v2) as session:
                yield session

        monkeypatch.setattr(hard_delete_module, "get_task_session", _task_session)
        await hard_delete_module.entity_hard_delete_task_consumer.execute(record, MagicMock())

        # 消费者 finally 清租户上下文，重设后核验级联清理
        TenantContext.set_tenant_id(TENANT_A)
        async with _session(itest_v2) as session:
            row = (
                (
                    await session.execute(
                        select(OmAssetEntity).where(OmAssetEntity.id == entity.id)
                    )
                )
                .scalars()
                .first()
            )
            assert row is None
            v_count = (
                (
                    await session.execute(
                        select(func.count())
                        .select_from(OmAssetEntityVersion)
                        .where(OmAssetEntityVersion.entity_id == entity.id)
                    )
                )
                .scalars()
                .one()
            )
            assert v_count == 0
            e_count = (
                (
                    await session.execute(
                        select(func.count())
                        .select_from(EntityRelationEdge)
                        .where(
                            or_(
                                EntityRelationEdge.from_id == entity.id,
                                EntityRelationEdge.to_id == entity.id,
                            )
                        )
                    )
                )
                .scalars()
                .one()
            )
            assert e_count == 0

        # 二次执行：实体不存在，幂等跳过不抛错
        await hard_delete_module.entity_hard_delete_task_consumer.execute(record, MagicMock())
        TenantContext.set_tenant_id(TENANT_A)

    async def test_recursive_hard_delete_cascades_children_by_fqn_prefix(
        self, itest_v2, topic_repository, chart_repository, no_side_channel, monkeypatch
    ):
        """场景：recursive=true 按 fqn 前缀级联子实体（行/版本/边），前缀外实体不受累"""
        async with _session(itest_v2) as session:
            root = await topic_repository.create(session, name="itest-v2-root", payload={})
            child = await chart_repository.create(
                session,
                name="itest-v2-root-child",
                payload={},
                fully_qualified_name="itest-v2-root.child",
            )
            other = await topic_repository.create(session, name="itest-v2-rootless", payload={})
            await entity_social_service.add_follower(session, chart_repository, child.id, "u1")
            await session.commit()

        record = TaskRecord(
            id="itest-hard-delete-recursive",
            tenant_id=TENANT_A,
            task_type=hard_delete_module.HARD_DELETE_TASK_TYPE,
            config_snapshot={
                "entityType": "topic",
                "entityId": root.id,
                "recursive": True,
                "tenantId": TENANT_A,
            },
            resource_type="topic",
            resource_id=root.id,
        )

        @asynccontextmanager
        async def _task_session():
            async with _session(itest_v2) as session:
                yield session

        monkeypatch.setattr(hard_delete_module, "get_task_session", _task_session)
        await hard_delete_module.entity_hard_delete_task_consumer.execute(record, MagicMock())

        TenantContext.set_tenant_id(TENANT_A)
        async with _session(itest_v2) as session:
            for doomed_id in (root.id, child.id):
                row = (
                    (
                        await session.execute(
                            select(OmAssetEntity).where(OmAssetEntity.id == doomed_id)
                        )
                    )
                    .scalars()
                    .first()
                )
                assert row is None
            v_count = (
                (
                    await session.execute(
                        select(func.count())
                        .select_from(OmAssetEntityVersion)
                        .where(OmAssetEntityVersion.entity_id == child.id)
                    )
                )
                .scalars()
                .one()
            )
            assert v_count == 0
            e_count = (
                (
                    await session.execute(
                        select(func.count())
                        .select_from(EntityRelationEdge)
                        .where(
                            or_(
                                EntityRelationEdge.from_id == child.id,
                                EntityRelationEdge.to_id == child.id,
                            )
                        )
                    )
                )
                .scalars()
                .one()
            )
            assert e_count == 0
            survivor = (
                (await session.execute(select(OmAssetEntity).where(OmAssetEntity.id == other.id)))
                .scalars()
                .first()
            )
            assert survivor is not None

    async def test_vote_redundant_count_consistency(
        self, itest_v2, topic_repository, no_side_channel
    ):
        """场景：vote 冗余计数与边表真相全程一致（幂等/翻转/撤销），版本链单调递增"""
        async with _session(itest_v2) as session:
            entity = await topic_repository.create(session, name="itest-v2-voted", payload={})
            await session.commit()

            # u1 up ×2：幂等不重复计票
            await entity_social_service.vote(session, topic_repository, entity.id, "u1", "up")
            await entity_social_service.vote(session, topic_repository, entity.id, "u1", "up")
            await session.commit()
            reloaded = await topic_repository.get_by_id(session, entity.id)
            assert reloaded.payload["votes"]["upVotes"] == 1

            # u1 翻转 down + u2 up：1 up / 1 down
            await entity_social_service.vote(session, topic_repository, entity.id, "u1", "down")
            await entity_social_service.vote(session, topic_repository, entity.id, "u2", "up")
            await session.commit()

            # u2 撤销：仅剩 u1 down
            await entity_social_service.vote(session, topic_repository, entity.id, "u2", "unVoted")
            await session.commit()

        async with _session(itest_v2) as session:
            final = await topic_repository.get_by_id(session, entity.id)
            votes = final.payload["votes"]
            assert votes == {
                "upVotes": 0,
                "downVotes": 1,
                "voters": [{"id": "u1", "type": "user", "direction": "down"}],
            }

            # 边表真相 vs 冗余计数一致
            edges = (
                (
                    await session.execute(
                        select(EntityRelationEdge).where(
                            EntityRelationEdge.relation == "voteOf",
                            EntityRelationEdge.to_id == entity.id,
                        )
                    )
                )
                .scalars()
                .all()
            )
            up_edges = [e for e in edges if e.edge_json.get("direction") == "up"]
            down_edges = [e for e in edges if e.edge_json.get("direction") == "down"]
            assert votes["upVotes"] == len(up_edges)
            assert votes["downVotes"] == len(down_edges)
            assert {v["id"] for v in votes["voters"]} == {e.from_id for e in edges}

            # 版本链：create + 5 次 vote bump，升序完整
            versions = await topic_repository.list_versions(session, entity.id)
            assert [v.version for v in versions] == [
                Decimal("0.1"),
                Decimal("0.2"),
                Decimal("0.3"),
                Decimal("0.4"),
                Decimal("0.5"),
                Decimal("0.6"),
            ]

    async def test_my_data_owner_and_follows_union(
        self, itest_v2, topic_repository, chart_repository, no_side_channel
    ):
        """场景：myData——owner 维度过滤；follows=true 并集 followerOf 关注（无重复）"""
        async with _session(itest_v2) as session:
            t1 = await topic_repository.create(
                session, name="itest-v2-t1", payload={"owner": {"id": "u2", "type": "user"}}
            )
            t2 = await topic_repository.create(
                session, name="itest-v2-t2", payload={"owner": {"id": "u2", "type": "user"}}
            )
            c1 = await chart_repository.create(
                session, name="itest-v2-c1", payload={"owner": {"id": "u1", "type": "user"}}
            )
            await session.commit()

            # u1 关注 t1（t2 未关注）
            await entity_social_service.add_follower(session, topic_repository, t1.id, "u1")
            await session.commit()

            owner_only = await ownership_service.my_data(session, "u1", follows=False)
            assert [item["id"] for item in owner_only] == [c1.id]

            combined = await ownership_service.my_data(session, "u1", follows=True)
            ids = [item["id"] for item in combined]
            assert set(ids) == {c1.id, t1.id}
            assert t2.id not in ids
            assert len(ids) == len(set(ids))  # owner ∪ 关注 无重复

            by_type = {item["id"]: item["entityType"] for item in combined}
            assert by_type[c1.id] == "chart"
            assert by_type[t1.id] == "topic"
