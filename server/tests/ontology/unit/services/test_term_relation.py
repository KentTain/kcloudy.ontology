"""术语类型化关系单元测试（边表/用量统计/级联清理）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from framework.tenant.context import TenantContext
from ontology.services.glossary import term_relation_service as trs_module
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from ontology.models.glossary import GlossaryTermEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.glossary.term_relation_service import InvalidRelationError
from ontology.services.glossary.term_relation_service import term_relation_service


def _term(fqn: str, term_id: str) -> GlossaryTermEntity:
    entity = GlossaryTermEntity(name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = term_id
    entity.version = Decimal("0.1")
    return entity


def _edge_row(from_id: str, to_id: str, relation_type: str) -> EntityRelationEdge:
    return EntityRelationEdge(
        from_id=from_id,
        to_id=to_id,
        from_entity="glossaryTerm",
        to_entity="glossaryTerm",
        relation="termRelation",
        edge_json={"relationType": relation_type},
        tenant_id="t1",
    )


@pytest.fixture()
def entity_index(monkeypatch):
    index: dict[str, object] = {"t-a": _term("crm.a", "t-a"), "t-b": _term("crm.b", "t-b")}

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        return index.get(entity_id)

    async def fake_soft_delete(self, session, entity_id):
        entity = index[entity_id]
        entity.deleted = True
        return entity

    monkeypatch.setattr(trs_module.EntityRepository, "get_by_id", fake_get_by_id)
    monkeypatch.setattr(trs_module.EntityRepository, "soft_delete", fake_soft_delete)
    return index


@pytest.fixture(autouse=True)
def registry(monkeypatch):
    """C14：relationType 校验改注册表驱动——桩为确定性集合
    （系统 5 类 + 租户自定义 worksIn，未注册 code 拒绝）"""
    registered = {
        "relatedTo",
        "synonymOf",
        "antonymOf",
        "hypernymOf",
        "hyponymOf",
        "worksIn",
    }

    async def fake_is_registered(session, code):
        return code in registered

    monkeypatch.setattr(
        trs_module.term_relation_type_service, "is_registered", fake_is_registered
    )
    return registered


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


def _empty_result(rows=None):
    """execute() 空结果形态（scalars().all() 可迭代空列表）"""
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = list(rows or [])
    return result_mock


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    # 默认空结果：add_relation 预查重未命中 → 走 insert 原路径
    session.execute.return_value = _empty_result()
    return session


@pytest.mark.unit
class TestTermRelations:
    """typed 关系：建立/查询/删除/用量/级联"""

    async def test_add_relation_persists_edge(self, entity_index):
        session = _session()
        await term_relation_service.add_relation(session, "t-a", "t-b", "relatedTo")
        edges = [c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], EntityRelationEdge)]
        assert len(edges) == 1
        assert edges[0].edge_json["relationType"] == "relatedTo"

    async def test_add_relation_validates_terms(self, entity_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await term_relation_service.add_relation(session, "t-a", "ghost", "relatedTo")

    async def test_add_relation_rejects_self(self, entity_index):
        session = _session()
        with pytest.raises(EntityConflictError):
            await term_relation_service.add_relation(session, "t-a", "t-a", "relatedTo")

    async def test_add_relation_rejects_unknown_type(self, entity_index):
        session = _session()
        with pytest.raises(InvalidRelationError):
            await term_relation_service.add_relation(session, "t-a", "t-b", "bogusKind")

    async def test_add_relation_accepts_registry_custom_type(self, entity_index):
        """C14：租户注册表中的自定义类型（worksIn）合法（spec 自定义关系类型场景）"""
        session = _session()
        await term_relation_service.add_relation(session, "t-a", "t-b", "worksIn")
        edges = [c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], EntityRelationEdge)]
        assert len(edges) == 1
        assert edges[0].edge_json["relationType"] == "worksIn"

    async def test_add_relation_idempotent_returns_existing_edge(self, entity_index):
        """场景：重复添加同类关系（2026-11-25 监视轮 ㊼，UniqueViolation 500 ×13）

        WHEN: 同对术语同类关系已存在
        THEN: 幂等返回既有边，不再 insert（session.add 零调用）
        """
        existing = _edge_row("t-a", "t-b", "relatedTo")
        session = _session()
        session.execute.return_value = _empty_result([existing])

        edge = await term_relation_service.add_relation(session, "t-a", "t-b", "relatedTo")
        assert edge is existing
        assert session.add.call_count == 0

    async def test_add_relation_idempotent_ignores_other_type(self, entity_index):
        """场景：同对术语不同类型关系不判重（synonymOf 与 relatedTo 共存）"""
        session = _session()
        session.execute.return_value = _empty_result([_edge_row("t-a", "t-b", "synonymOf")])

        await term_relation_service.add_relation(session, "t-a", "t-b", "relatedTo")
        edges = [c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], EntityRelationEdge)]
        assert len(edges) == 1

    async def test_add_relation_race_bridges_to_existing_on_integrity_error(self, entity_index):
        """场景：并发竞态兜底（预查重未命中但 flush 撞 uq_entity_relation_edge）

        WHEN: flush 抛 IntegrityError 且回查命中既有边
        THEN: rollback 后返回既有边（不 500）
        """
        existing = _edge_row("t-a", "t-b", "relatedTo")
        session = _session()
        session.execute = AsyncMock(
            side_effect=[_empty_result(), _empty_result([existing])]
        )
        session.flush = AsyncMock(
            side_effect=IntegrityError("dup", None, Exception("uq_entity_relation_edge"))
        )

        edge = await term_relation_service.add_relation(session, "t-a", "t-b", "relatedTo")
        assert edge is existing
        assert session.rollback.await_count == 1

    async def test_add_relation_race_without_match_raises_conflict(self, entity_index):
        """场景：竞态兜底回查仍未命中（如冲突来自其他约束）→ 409 EntityConflictError"""
        session = _session()
        session.execute = AsyncMock(
            side_effect=[_empty_result(), _empty_result()]
        )
        session.flush = AsyncMock(
            side_effect=IntegrityError("dup", None, Exception("uq_entity_relation_edge"))
        )

        with pytest.raises(EntityConflictError):
            await term_relation_service.add_relation(session, "t-a", "t-b", "relatedTo")

    async def test_list_relations_covers_both_directions(self, entity_index, monkeypatch):
        edge = _edge_row("t-a", "t-b", "synonymOf")
        rows = [edge]
        result_mock = MagicMock()
        result_mock.scalars.return_value.all.return_value = rows
        session = _session()
        session.execute.return_value = result_mock

        relations = await term_relation_service.list_relations(session, "t-b")
        assert relations == [{"termId": "t-a", "relationType": "synonymOf"}]

    async def test_usage_groups_by_relation_type(self, monkeypatch):
        rows = [("relatedTo", 3), ("synonymOf", 2)]
        result_mock = MagicMock()
        result_mock.all.return_value = rows
        session = _session()
        session.execute.return_value = result_mock

        usage = await term_relation_service.relation_type_usage(session)
        assert usage == [
            {"relationType": "relatedTo", "count": 3},
            {"relationType": "synonymOf", "count": 2},
        ]

    async def test_soft_delete_term_cascades_edges(self, entity_index, monkeypatch):
        deleted_edges: list[str] = []

        async def fake_cleanup(session, term_id):
            deleted_edges.append(term_id)

        monkeypatch.setattr(term_relation_service, "_cleanup_edges_for", fake_cleanup)
        session = _session()
        entity = await term_relation_service.delete_term(session, "t-a")
        assert entity.deleted is True
        assert deleted_edges == ["t-a"]
