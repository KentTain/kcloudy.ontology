"""实体变更活动记录单元测试（连接库编辑保存 → 活动信息流）

diff 字段归类（显示名/描述/所有者/域/分级/认证/标签/术语）、
引用数组顺序不敏感、认证双形态归一、未命中跟踪字段不写记录。
mock 会话，真库行为由集成测试盯防。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.services.collaboration.change_feed import (
    diff_change_labels,
    record_entity_change,
)


def _tag(fqn: str, source: str | None = None) -> dict:
    tag = {"tagFQN": fqn, "source": source or "Classification"}
    return tag


@pytest.mark.unit
class TestDiffChangeLabels:
    def test_scalar_fields(self):
        before = {"displayName": "订单表", "description": "旧描述"}
        after = {"displayName": "orders", "description": "旧描述"}
        assert diff_change_labels(before, after) == ["显示名"]

    def test_scalar_none_vs_empty_equal(self):
        assert diff_change_labels({"displayName": ""}, {"displayName": None}) == []

    def test_reference_order_insensitive(self):
        before = {"owners": [{"id": "u1"}, {"id": "u2"}]}
        after = {"owners": [{"id": "u2"}, {"id": "u1"}]}
        assert diff_change_labels(before, after) == []

    def test_owners_and_domains(self):
        before = {"owners": [{"id": "u1"}], "domains": [{"fullyQualifiedName": "Sales"}]}
        after = {"owners": [{"id": "u2"}], "domains": [{"fullyQualifiedName": "Finance"}]}
        assert diff_change_labels(before, after) == ["所有者", "域"]

    def test_tag_family_split(self):
        before = {"tags": [_tag("PII.Sensitive"), _tag("Tier.Tier2")]}
        after = {"tags": [_tag("PII.Sensitive"), _tag("Tier.Tier1")]}
        assert diff_change_labels(before, after) == ["分级"]

    def test_glossary_and_plain_tags(self):
        before = {"tags": [_tag("a.b")]}
        after = {"tags": [_tag("a.b"), _tag("客户.订单", source="Glossary"), _tag("c.d")]}
        assert diff_change_labels(before, after) == ["术语", "标签"]

    def test_certification_field_shapes(self):
        # OM Certification 对象形态 {tagLabel:{tagFQN}} vs TagLabel 直传
        before = {"certification": {"tagLabel": {"tagFQN": "Certification.Silver"}}}
        after = {"certification": {"tagFQN": "Certification.Silver"}}
        assert diff_change_labels(before, after) == []
        after2 = {"certification": {"tagLabel": {"tagFQN": "Certification.Gold"}}}
        assert diff_change_labels(before, after2) == ["认证"]

    def test_column_constraint(self):
        before = {"constraint": "NULL"}
        after = {"constraint": "NOT_NULL"}
        assert diff_change_labels(before, after) == ["约束"]

    def test_no_tracked_change(self):
        before = {"connection": {"config": {"a": 1}}}
        after = {"connection": {"config": {"a": 2}}}
        assert diff_change_labels(before, after) == []


def _session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    return session


@pytest.mark.unit
@pytest.mark.asyncio
class TestRecordEntityChange:
    async def test_writes_thread_with_labels(self):
        session = _session()
        await record_entity_change(
            session,
            entity_type="database",
            entity_id="db1",
            entity_fqn="svc.db",
            before={"displayName": "旧名"},
            after={"displayName": "新名", "description": "d"},
            user_id="u1",
        )
        thread = session.add.call_args[0][0]
        assert thread.type == "Conversation"
        assert thread.about == "<#E::database::svc.db>"
        assert thread.message == "更新了基础信息：显示名、描述"
        assert thread.created_by == "u1"
        session.flush.assert_awaited_once()

    async def test_subject_column_record(self):
        session = _session()
        await record_entity_change(
            session,
            entity_type="table",
            entity_id="t1",
            entity_fqn="svc.db.s.orders",
            before={"displayName": "a"},
            after={"displayName": "b"},
            user_id="u1",
            subject="列 orders.address",
        )
        thread = session.add.call_args[0][0]
        assert thread.message == "更新了基础信息：列 orders.address、显示名"
        assert thread.about == "<#E::table::svc.db.s.orders>"

    async def test_skips_when_no_user(self):
        session = _session()
        await record_entity_change(
            session,
            entity_type="table",
            entity_id="t1",
            entity_fqn="fqn",
            before={"displayName": "a"},
            after={"displayName": "b"},
            user_id=None,
        )
        session.add.assert_not_called()

    async def test_skips_when_no_tracked_change(self):
        session = _session()
        await record_entity_change(
            session,
            entity_type="table",
            entity_id="t1",
            entity_fqn="fqn",
            before={"connection": {"x": 1}},
            after={"connection": {"x": 2}},
            user_id="u1",
        )
        session.add.assert_not_called()
