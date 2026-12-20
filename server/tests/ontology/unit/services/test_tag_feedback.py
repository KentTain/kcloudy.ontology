"""标签反馈闭环 / 识别器配置 / 标签族计数扩面单元测试（C1 任务 3.4）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.models.classification import TagEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.domain import domain_service as domain_service_module
from ontology.services.classification import tag_feedback_service as feedback_module
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.classification.tag_feedback_service import (
    FeedbackStateError,
    tag_feedback_service,
)


def _tag(fqn: str) -> TagEntity:
    entity = TagEntity(
        name=fqn.rsplit(".", 1)[-1],
        fully_qualified_name=fqn,
        tenant_id="t1",
        payload={"displayName": fqn, "description": ""},
    )
    entity.id = f"tag-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _edge(status: str = "pending", to_id: str = "tag-PII.Email") -> EntityRelationEdge:
    edge = EntityRelationEdge(
        from_id="record-1",
        to_id=to_id,
        from_entity="feedbackRecord",
        to_entity="tag",
        relation="feedbackOf",
        edge_json={
            "description": "建议增加正则识别器",
            "status": status,
            "updatedBy": "alice",
            "reviewedBy": None,
        },
        tenant_id="t1",
    )
    edge.id = "fb-1"
    return edge


def _session(index: dict | None = None):
    session = AsyncMock()
    session.add = MagicMock()
    if index is not None:
        def _register(entity):
            fqn = getattr(entity, "fully_qualified_name", None)
            if fqn:
                index[fqn] = entity

        session.add.side_effect = _register
    session.info = {}
    return session


@pytest.fixture()
def fqn_index(monkeypatch):
    index: dict[str, object] = {}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    async def fake_update_entity(self, session, entity_id, **kwargs):
        for entity in index.values():
            if getattr(entity, "id", None) == entity_id and "payload" in kwargs:
                entity.payload = kwargs["payload"]
                entity.version = entity.version + Decimal("0.1")
                return entity
        raise EntityNotFoundError(f"未登记实体: {entity_id}")

    monkeypatch.setattr(feedback_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(feedback_module.EntityRepository, "update_entity", fake_update_entity)
    monkeypatch.setattr(domain_service_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    return index


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestFeedbackClosedLoop:
    async def test_submit_creates_pending_feedback(self, fqn_index):
        fqn_index["PII.Email"] = _tag("PII.Email")
        session = _session()
        record = await tag_feedback_service.submit(
            session, "PII.Email", {"description": "建议增加正则识别器", "updatedBy": "alice"}
        )
        assert record["status"] == "pending"
        assert record["description"] == "建议增加正则识别器"
        assert record["updatedBy"] == "alice"
        session.add.assert_called_once()

    async def test_submit_missing_tag_raises(self, fqn_index):
        with pytest.raises(EntityNotFoundError):
            await tag_feedback_service.submit(_session(), "Ghost.Tag", {"description": "x"})

    async def test_review_accepts_pending(self, fqn_index):
        session = _session()
        edge = _edge(status="pending")
        result = MagicMock()
        result.scalars.return_value.first.return_value = edge
        session.execute.return_value = result
        record = await tag_feedback_service.review(
            session, "fb-1", {"status": "accepted", "reviewedBy": "bob"}
        )
        assert record["status"] == "accepted"
        assert record["reviewedBy"] == "bob"
        assert edge.edge_json["status"] == "accepted"

    async def test_review_terminal_rejects_regression(self, fqn_index):
        session = _session()
        edge = _edge(status="accepted")
        result = MagicMock()
        result.scalars.return_value.first.return_value = edge
        session.execute.return_value = result
        with pytest.raises(FeedbackStateError):
            await tag_feedback_service.review(session, "fb-1", {"status": "rejected"})

    async def test_review_invalid_target_status_rejected(self):
        session = _session()
        with pytest.raises(FeedbackStateError):
            await tag_feedback_service.review(session, "fb-1", {"status": "maybe"})

    async def test_review_missing_feedback_raises(self):
        session = _session()
        result = MagicMock()
        result.scalars.return_value.first.return_value = None
        session.execute.return_value = result
        with pytest.raises(EntityNotFoundError):
            await tag_feedback_service.review(session, "ghost", {"status": "accepted"})

    async def test_pending_list_maps_edges(self):
        session = _session()
        result = MagicMock()
        result.scalars.return_value.all.return_value = [_edge(), _edge(to_id="tag-Other")]
        session.execute.return_value = result
        records = await tag_feedback_service.pending_list(session)
        assert [record["id"] for record in records] == ["fb-1", "fb-1"]

    async def test_pending_list_filters_in_sql(self):
        """pending 过滤在 SQL 侧（jsonb ->> status == pending），非 Python 兜底"""
        import inspect

        from ontology.services.classification import tag_feedback_service as module

        source = inspect.getsource(module.TagFeedbackService.pending_list)
        assert "jsonb_extract_text" in source


@pytest.mark.unit
class TestRecognizers:
    async def test_get_recognizers_defaults_empty(self, fqn_index):
        fqn_index["PII"] = _tag("PII")
        assert await tag_feedback_service.get_recognizers(_session(), "PII") == []

    async def test_set_recognizers_updates_payload_and_versions(self, fqn_index):
        fqn_index["PII"] = _tag("PII")
        session = _session(fqn_index)
        entity = await tag_feedback_service.set_recognizers(
            session, "PII", [{"type": "regex", "pattern": "\\d+"}]
        )
        assert entity.payload["recognizers"] == [{"type": "regex", "pattern": "\\d+"}]
        assert str(entity.version) != "0.1"  # 版本随写递增

    def test_serializer_trims_recognizers_unless_requested(self):
        tag = _tag("PII")
        tag.payload["recognizers"] = [{"type": "regex"}]
        assert "recognizers" not in entity_to_om_dict(tag)
        assert "recognizers" in entity_to_om_dict(tag, fields={"recognizers"})


@pytest.mark.unit
class TestTagFamilyAssetCounts:
    async def test_counts_bucket_by_entity_type(self, fqn_index):
        fqn_index["PII.Email"] = _tag("PII.Email")
        session = _session()
        result = MagicMock()
        result.all.return_value = [("table", 3), ("dashboard", 1)]
        session.execute.return_value = result
        report = await domain_service_module.domain_service.asset_counts(
            session, "tags", "PII.Email"
        )
        assert report == {"count": 4, "counts": {"table": 3, "dashboard": 1}}

    async def test_unknown_target_kind_rejected(self):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await domain_service_module.domain_service.asset_counts(session, "ghost", "x")

    async def test_add_asset_rejects_tag_family(self, fqn_index):
        with pytest.raises(domain_service_module.EntityConflictError):
            await domain_service_module.domain_service.add_asset(
                _session(), "tables", "db.tbl", "tags", "PII.Email"
            )

    async def test_find_target_supports_governance_kinds(self, fqn_index):
        fqn_index["PII.Email"] = _tag("PII.Email")
        target = await domain_service_module.domain_service._find_target(
            _session(), "tags", "PII.Email"
        )
        assert target.id == "tag-PII.Email"
