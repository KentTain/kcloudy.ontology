"""实体仓库泛型基类单元测试"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    InvalidFqnError,
    TenantContextMissingError,
)
from ontology.common.fqn import build_fqn, validate_fqn
from ontology.models import Base
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase
from ontology.registry import EntitySpec
from framework.entity.repository import EntityRepository


class _RepoEntity(OntologyEntityBase):
    __tablename__ = "unit_repo_entity"


class _RepoEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "unit_repo_entity_version"


def teardown_module(module):
    for table_name in ("unit_repo_entity", "unit_repo_entity_version"):
        table = Base.metadata.tables.get(f"ontology.{table_name}")
        if table is not None:
            Base.metadata.remove(table)


def _make_repository() -> EntityRepository:
    spec = EntitySpec(
        entity_type="unitEntity",
        collection_path="unitEntities",
        model=_RepoEntity,
        version_model=_RepoEntityVersion,
        permission_resource="unit-entity",
    )
    return EntityRepository(spec)


def _mock_session(first_row=None):
    """构造 select 结果返回 first_row 的 AsyncSession 替身"""
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = first_row
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestFqnUtils:
    """FQN 构建与校验"""

    def test_validate_fqn_returns_segments(self):
        assert validate_fqn("crm.glossaries.sales.customer") == [
            "crm",
            "glossaries",
            "sales",
            "customer",
        ]

    def test_validate_fqn_rejects_empty_segment(self):
        with pytest.raises(InvalidFqnError):
            validate_fqn("crm..customer")

    def test_validate_fqn_rejects_empty(self):
        with pytest.raises(InvalidFqnError):
            validate_fqn("")

    @pytest.mark.parametrize("bad", [" crm.customer", "crm.customer ", ".crm.customer", "crm.customer."])
    def test_validate_fqn_rejects_malformed(self, bad):
        with pytest.raises(InvalidFqnError):
            validate_fqn(bad)

    def test_build_fqn_with_parent(self):
        assert build_fqn("crm.sales", "customer") == "crm.sales.customer"

    def test_build_fqn_without_parent(self):
        assert build_fqn(None, "crm") == "crm"

    def test_build_fqn_rejects_dot_in_name(self):
        with pytest.raises(InvalidFqnError):
            build_fqn(None, "a.b")


@pytest.mark.unit
class TestEntityRepositoryCreate:
    """create：租户守卫 + FQN 校验 + 冲突检测"""

    def setup_method(self):
        TenantContext.clear()
        self.repository = _make_repository()

    def teardown_method(self):
        TenantContext.clear()

    async def test_create_without_tenant_context_raises(self):
        session = _mock_session(first_row=None)
        with pytest.raises(TenantContextMissingError):
            await self.repository.create(session, name="crm", payload={})
        session.add.assert_not_called()

    async def test_create_uses_tenant_context(self):
        TenantContext.set_tenant_id("tenant-1")
        session = _mock_session(first_row=None)
        entity = await self.repository.create(session, name="crm", payload={"displayName": "CRM"})
        assert entity.tenant_id == "tenant-1"
        assert entity.fully_qualified_name == "crm"
        assert entity.version == Decimal("0.1")
        assert entity.deleted is False
        # 实体行 + 初始版本快照行
        assert session.add.call_count == 2

    async def test_create_explicit_fqn(self):
        TenantContext.set_tenant_id("tenant-1")
        session = _mock_session(first_row=None)
        entity = await self.repository.create(
            session,
            name="customer",
            fully_qualified_name="crm.customer",
            payload={},
        )
        assert entity.fully_qualified_name == "crm.customer"

    async def test_create_fqn_conflict_raises(self):
        TenantContext.set_tenant_id("tenant-1")
        existing = _RepoEntity(
            name="crm", fully_qualified_name="crm", tenant_id="tenant-1", payload={}
        )
        session = _mock_session(first_row=existing)
        with pytest.raises(EntityConflictError):
            await self.repository.create(session, name="crm", payload={})
        session.add.assert_not_called()

    async def test_create_invalid_fqn_raises(self):
        TenantContext.set_tenant_id("tenant-1")
        session = _mock_session(first_row=None)
        with pytest.raises(InvalidFqnError):
            await self.repository.create(
                session, name="x", fully_qualified_name="bad..fqn", payload={}
            )


@pytest.mark.unit
class TestEntityRepositoryLifecycle:
    """软删/恢复与读取"""

    def setup_method(self):
        TenantContext.clear()
        TenantContext.set_tenant_id("tenant-1")
        self.repository = _make_repository()

    def teardown_method(self):
        TenantContext.clear()

    async def test_soft_delete_missing_entity_raises(self):
        session = _mock_session(first_row=None)
        with pytest.raises(EntityNotFoundError):
            await self.repository.soft_delete(session, "missing-id")

    async def test_soft_delete_marks_and_restores(self):
        entity = _RepoEntity(
            name="crm", fully_qualified_name="crm", tenant_id="tenant-1", payload={}
        )
        entity.id = "entity-1"
        session = _mock_session(first_row=entity)

        deleted = await self.repository.soft_delete(session, "entity-1")
        assert deleted.deleted is True

        restored = await self.repository.restore(session, "entity-1")
        assert restored.deleted is False

    async def test_get_by_fqn_uses_normalize_filter(self):
        session = _mock_session(first_row=None)
        result = await self.repository.get_by_fqn(session, "crm")
        assert result is None
        session.execute.assert_called()


@pytest.mark.unit
class TestPinyinMaterialization:
    """C7 D3：写路径钩子随业务写物化 payload.pinyin（不产生独立写与额外版本递增）"""

    def setup_method(self):
        TenantContext.clear()
        TenantContext.set_tenant_id("tenant-1")
        self.repository = _make_repository()

    def teardown_method(self):
        TenantContext.clear()

    async def test_create_materializes_pinyin(self):
        from ontology.common.pinyin_utils import build_pinyin

        session = _mock_session(first_row=None)
        entity = await self.repository.create(
            session, name="销售用户表", payload={"displayName": "sales user table"}
        )
        expected = build_pinyin("销售用户表", "sales user table")
        assert entity.payload["pinyin"] == expected
        assert entity.payload["pinyin"]["full"].startswith("xiao shou yong hu biao")
        assert entity.payload["pinyin"]["abbr"].startswith("x s y h b")
        # 物化随 create 同事务，不产生独立版本递增
        assert entity.version == Decimal("0.1")

    async def test_patch_merges_pinyin_and_bumps_once(self):
        from ontology.common.pinyin_utils import build_pinyin

        entity = _RepoEntity(
            name="销售用户表",
            fully_qualified_name="销售用户表",
            tenant_id="tenant-1",
            payload={"a": 1, "pinyin": build_pinyin("销售用户表", "旧显示名")},
        )
        entity.version = Decimal("0.1")
        entity.id = "entity-1"
        session = _mock_session(first_row=entity)

        patched = await self.repository.patch_entity(
            session, entity.id, [{"op": "add", "path": "/b", "value": 2}]
        )
        assert patched.payload["a"] == 1
        assert patched.payload["b"] == 2
        assert patched.payload["pinyin"] == build_pinyin("销售用户表", None)
        assert patched.version == Decimal("0.2")

    async def test_materialize_failure_keeps_payload(self, monkeypatch):
        import framework.entity.pinyin_utils as pinyin_utils

        # build_pinyin 契约：内部异常 log+skip 返回 None，不阻塞写入
        monkeypatch.setattr(pinyin_utils, "build_pinyin", lambda *texts: None)
        session = _mock_session(first_row=None)
        entity = await self.repository.create(
            session, name="销售用户表", payload={"displayName": "x"}
        )
        assert entity.payload == {"displayName": "x"}
        assert "pinyin" not in entity.payload

    async def test_no_payload_skips_materialization(self):
        session = _mock_session(first_row=None)
        entity = await self.repository.create(session, name="销售用户表", payload={})
        assert entity.payload == {}
