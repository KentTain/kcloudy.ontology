"""术语服务单元测试（层级 FQN 派生/孤儿校验/循环父子/状态流转）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.services.glossary import glossary_service as glossary_service_module
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from ontology.models.glossary import GlossaryEntity, GlossaryTermEntity
from ontology.services.glossary.glossary_service import (
    ALLOWED_STATUS_TRANSITIONS,
    glossary_term_service,
)


def _glossary(fqn="crm") -> GlossaryEntity:
    entity = GlossaryEntity(name=fqn, fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = "glossary-1"
    entity.version = Decimal("0.1")
    return entity


def _term(fqn: str, term_id: str, parent_fqn: str | None = None, glossary_fqn="crm") -> GlossaryTermEntity:
    payload = {"glossary": {"fullyQualifiedName": glossary_fqn}}
    if parent_fqn:
        payload["parent"] = {"fullyQualifiedName": parent_fqn}
    entity = GlossaryTermEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = term_id
    entity.version = Decimal("0.1")
    return entity


def _mock_session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    return session


@pytest.fixture()
def fqn_index(monkeypatch):
    """按 FQN 返回实体的桩索引（glossary 与 term 两个仓库共用）"""
    index: dict[str, object] = {}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        for entity in index.values():
            if getattr(entity, "id", None) == entity_id:
                return entity
        return None

    monkeypatch.setattr(
        glossary_service_module.EntityRepository, "get_by_fqn", fake_get_by_fqn
    )
    monkeypatch.setattr(
        glossary_service_module.EntityRepository, "get_by_id", fake_get_by_id
    )
    return index


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestCreateTerm:
    """层级 FQN 派生与孤儿校验"""

    async def test_root_term_fqn_is_glossary_prefixed(self, fqn_index):
        fqn_index["crm"] = _glossary()
        session = _mock_session()
        term = await glossary_term_service.create_term(
            session, {"name": "customer", "glossary": "crm", "displayName": "客户"}
        )
        assert term.fully_qualified_name == "crm.customer"
        assert term.payload["status"] == "Draft"
        assert term.payload["displayName"] == "客户"

    async def test_child_term_fqn_appends_parent_chain(self, fqn_index):
        fqn_index["crm"] = _glossary()
        fqn_index["crm.customer"] = _term("crm.customer", "term-customer")
        session = _mock_session()
        term = await glossary_term_service.create_term(
            session,
            {
                "name": "vip",
                "glossary": "crm",
                "parent": {"fullyQualifiedName": "crm.customer"},
            },
        )
        assert term.fully_qualified_name == "crm.customer.vip"

    async def test_missing_glossary_rejected(self, fqn_index):
        session = _mock_session()
        with pytest.raises(EntityNotFoundError):
            await glossary_term_service.create_term(
                session, {"name": "x", "glossary": "nope"}
            )

    async def test_glossary_entity_reference_dict_accepted(self, fqn_index):
        """场景：glossary 传 EntityReference dict（监视轮㊻同族反向——12-05 实证
        调用方整对象透传致 GlossaryTermCreate.glossary str 校验 500 ×2）

        WHEN: glossary 传 {"fullyQualifiedName": ...} 形态
        THEN: 归一为 FQN 正常创建
        """
        fqn_index["crm"] = _glossary()
        session = _mock_session()
        term = await glossary_term_service.create_term(
            session,
            {
                "name": "customer",
                "glossary": {"fullyQualifiedName": "crm", "name": "crm", "type": "glossary"},
            },
        )
        assert term.fully_qualified_name == "crm.customer"

    async def test_glossary_dict_without_fqn_rejected(self, fqn_index):
        """场景：dict 缺 fullyQualifiedName/name → 明确 404 而非静默空串查询"""
        fqn_index["crm"] = _glossary()
        session = _mock_session()
        with pytest.raises(EntityNotFoundError):
            await glossary_term_service.create_term(
                session,
                {"name": "x", "glossary": {"type": "glossary"}},
            )

    async def test_missing_parent_rejected(self, fqn_index):
        fqn_index["crm"] = _glossary()
        session = _mock_session()
        with pytest.raises(EntityNotFoundError):
            await glossary_term_service.create_term(
                session,
                {"name": "x", "glossary": "crm", "parent": {"fullyQualifiedName": "crm.ghost"}},
            )


@pytest.mark.unit
class TestSetParent:
    """父变更：循环拒绝 + 合法变更更新 parent 引用"""

    async def test_setting_descendant_as_parent_rejected(self, fqn_index):
        # 层级：crm.a -> crm.a.b；把 crm.a 的父设为 crm.a.b（其后代）必须拒绝
        fqn_index["crm"] = _glossary()
        fqn_index["crm.a"] = _term("crm.a", "term-a")
        fqn_index["crm.a.b"] = _term("crm.a.b", "term-b", parent_fqn="crm.a")
        session = _mock_session()
        with pytest.raises(EntityConflictError):
            await glossary_term_service.set_parent(
                session, "term-a", "crm.a.b"
            )

    async def test_self_parent_rejected(self, fqn_index):
        fqn_index["crm"] = _glossary()
        fqn_index["crm.a"] = _term("crm.a", "term-a")
        session = _mock_session()
        with pytest.raises(EntityConflictError):
            await glossary_term_service.set_parent(session, "term-a", "crm.a")

    async def test_legal_parent_change_updates_reference(self, fqn_index):
        fqn_index["crm"] = _glossary()
        fqn_index["crm.a"] = _term("crm.a", "term-a")
        fqn_index["crm.other"] = _term("crm.other", "term-other")
        session = _mock_session()
        updated = await glossary_term_service.set_parent(session, "term-a", "crm.other")
        assert updated.payload["parent"] == {"fullyQualifiedName": "crm.other"}


@pytest.mark.unit
class TestStatusTransitions:
    """术语状态机（Draft/Approved/Deprecated/Rejected）"""

    async def test_approve_draft(self, fqn_index):
        fqn_index["crm.t"] = _term("crm.t", "term-t")
        session = _mock_session()
        entity = await glossary_term_service.change_status(session, "term-t", "Approved")
        assert entity.payload["status"] == "Approved"

    async def test_deprecate_approved(self, fqn_index):
        fqn_index["crm.t"] = _term("crm.t", "term-t")
        fqn_index["crm.t"].payload["status"] = "Approved"
        session = _mock_session()
        entity = await glossary_term_service.change_status(session, "term-t", "Deprecated")
        assert entity.payload["status"] == "Deprecated"

    async def test_illegal_transition_rejected(self, fqn_index):
        fqn_index["crm.t"] = _term("crm.t", "term-t")
        fqn_index["crm.t"].payload["status"] = "Deprecated"
        session = _mock_session()
        with pytest.raises(glossary_service_module.TermStatusError):
            await glossary_term_service.change_status(session, "term-t", "Approved")

    async def test_transition_map_contents(self):
        assert ("Draft", "Approved") in ALLOWED_STATUS_TRANSITIONS
        assert ("Approved", "Deprecated") in ALLOWED_STATUS_TRANSITIONS
        assert ("Deprecated", "Approved") not in ALLOWED_STATUS_TRANSITIONS
