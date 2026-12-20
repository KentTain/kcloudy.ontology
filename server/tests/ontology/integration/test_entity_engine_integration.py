"""实体引擎集成测试（真库）

覆盖 specs/ontology-entity-engine 核心场景：
CRUD 全周期与版本链、PATCH 原子性、FQN 同租户冲突 409、跨租户隔离（404 语义）。
直跑开发库：测试实体表在建/删夹具中管理，用后即弃，不留业务数据。
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityConflictError
from ontology.common.pinyin_utils import build_pinyin
from ontology.common.json_patch import JsonPatchError
from ontology.models import Base
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase
from ontology.registry import EntitySpec
from framework.entity import repository as entity_repository_module
from framework.entity.repository import EntityRepository

TENANT_A = "itest-tenant-a"
TENANT_B = "itest-tenant-b"


class ItestEntity(OntologyEntityBase):
    __tablename__ = "itest_entity_engine"


class ItestEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "itest_entity_engine_version"


def teardown_module(module):
    for table_name in ("itest_entity_engine", "itest_entity_engine_version"):
        table = Base.metadata.tables.get(f"ontology.{table_name}")
        if table is not None:
            Base.metadata.remove(table)


@pytest_asyncio.fixture()
async def itest_engine(postgres_engine):
    """建测试实体表，测试后拆除"""
    # 对齐生产装配：注册 ORM 自动租户过滤（幂等；engine_pool 初始化时亦会注册）
    from framework.database.interceptors.query import register_tenant_auto_filter

    register_tenant_auto_filter()

    tables = [ItestEntity.__table__, ItestEntityVersion.__table__]
    async with postgres_engine.begin() as conn:
        await conn.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    yield postgres_engine
    async with postgres_engine.begin() as conn:
        await conn.run_sync(lambda sync: Base.metadata.drop_all(sync, tables=tables))


@pytest.fixture()
def no_event_publish(monkeypatch):
    """隔离 Redis 依赖：替换事件发布器（发布机制已有单测）"""
    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(entity_repository_module, "event_publisher", stub)


@pytest.fixture()
def repository() -> EntityRepository:
    spec = EntitySpec(
        entity_type="itestEntity",
        collection_path="itestEntities",
        model=ItestEntity,
        version_model=ItestEntityVersion,
        permission_resource="itest-entity",
    )
    return EntityRepository(spec)


@pytest.fixture(autouse=True)
def tenant_context():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


@pytest.mark.integration
@pytest.mark.asyncio
class TestEntityEngineIntegration:
    """真库实体引擎行为"""

    async def test_full_lifecycle_crud_versioning(self, itest_engine, repository, no_event_publish):
        """场景：CRUD 全周期——创建/更新/PATCH 各自递增版本并落历史，软删后默认不可见、restore 恢复"""
        async with _session(itest_engine) as session:
            entity = await repository.create(
                session, name="crm", payload={"displayName": "CRM"}
            )
            await session.commit()
            assert entity.version == Decimal("0.1")
            assert entity.tenant_id == TENANT_A

        async with _session(itest_engine) as session:
            entity = await repository.update_entity(
                session, entity_id=entity.id, payload={"displayName": "CRM v2"}
            )
            await session.commit()
            assert entity.version == Decimal("0.2")

        async with _session(itest_engine) as session:
            entity = await repository.patch_entity(
                session,
                entity.id,
                [{"op": "add", "path": "/description", "value": "客户域"}],
            )
            await session.commit()
            assert entity.version == Decimal("0.3")

        # 版本链完整升序，旧版本快照可取
        async with _session(itest_engine) as session:
            versions = await repository.list_versions(session, entity.id)
            assert [v.version for v in versions] == [
                Decimal("0.1"),
                Decimal("0.2"),
                Decimal("0.3"),
            ]
            v2 = await repository.get_version(session, entity.id, Decimal("0.2"))
            assert v2 is not None
            assert v2.payload["displayName"] == "CRM v2"
            assert "description" not in v2.payload

        # 软删 -> 默认不可见，include 可见 -> restore 恢复
        async with _session(itest_engine) as session:
            await repository.soft_delete(session, entity.id)
            await session.commit()
        async with _session(itest_engine) as session:
            assert await repository.get_by_id(session, entity.id) is None
            assert await repository.get_by_fqn(session, "crm") is None
            assert await repository.get_by_id(session, entity.id, include_deleted=True) is not None
        async with _session(itest_engine) as session:
            restored = await repository.restore(session, entity.id)
            await session.commit()
            assert restored.deleted is False
            assert await repository.get_by_fqn(session, "crm") is not None

    async def test_fqn_conflict_same_tenant(self, itest_engine, repository, no_event_publish):
        """场景：FQN 冲突——同租户重复创建抛 EntityConflictError（409 语义），库里只有一行"""
        async with _session(itest_engine) as session:
            await repository.create(session, name="dup", payload={})
            await session.commit()

        async with _session(itest_engine) as session:
            with pytest.raises(EntityConflictError):
                await repository.create(session, name="dup", payload={})
            await session.rollback()

        from sqlalchemy import func, select

        async with _session(itest_engine) as session:
            count = (
                (await session.execute(select(func.count()).select_from(ItestEntity)))
                .scalars()
                .one()
            )
            assert count == 1

    async def test_cross_tenant_isolation(self, itest_engine, repository, no_event_publish):
        """场景：跨租户隔离——同 FQN 各租户可建；B 查 A 的实体返回 None（404 语义）"""
        async with _session(itest_engine) as session:
            entity_a = await repository.create(session, name="shared", payload={"who": "A"})
            await session.commit()

        TenantContext.set_tenant_id(TENANT_B)
        async with _session(itest_engine) as session:
            entity_b = await repository.create(session, name="shared", payload={"who": "B"})
            await session.commit()
            assert entity_b.tenant_id == TENANT_B

            assert await repository.get_by_id(session, entity_a.id) is None
            assert (await repository.get_by_fqn(session, "shared")).id == entity_b.id

        TenantContext.set_tenant_id(TENANT_A)
        async with _session(itest_engine) as session:
            found = await repository.get_by_fqn(session, "shared")
            assert found.id == entity_a.id

    async def test_patch_atomicity_on_invalid_op(self, itest_engine, repository, no_event_publish):
        """场景：PATCH 原子回滚——操作序列含非法项时整体不生效，库中版本与 payload 不变"""
        async with _session(itest_engine) as session:
            entity = await repository.create(
                session, name="atomic", payload={"displayName": "X"}
            )
            await session.commit()
            original_version = entity.version

        async with _session(itest_engine) as session:
            with pytest.raises(JsonPatchError):
                await repository.patch_entity(
                    session,
                    entity.id,
                    [
                        {"op": "add", "path": "/extra", "value": 1},
                        {"op": "remove", "path": "/missing"},
                    ],
                )
            await session.rollback()

        async with _session(itest_engine) as session:
            reloaded = await repository.get_by_id(session, entity.id)
            assert reloaded.version == original_version
            assert "extra" not in reloaded.payload
            # 写路径钩子随 create 物化 pinyin（C7 D3），原子性断言核对
            # 回滚后与首写形态一致而非裸 body
            assert reloaded.payload == {
                "displayName": "X",
                "pinyin": build_pinyin("atomic", "X"),
            }
