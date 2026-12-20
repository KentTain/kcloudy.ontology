"""标签挂载/摘除单元测试（任意实体 + 互斥校验 + payload/边双写）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from ontology.models.classification import ClassificationEntity, TagEntity
from ontology.models.glossary import GlossaryTermEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.classification import tag_application_service as tas_module
from ontology.services.classification.tag_application_service import tag_application_service


def _classification(fqn="PII", mutually_exclusive=True) -> ClassificationEntity:
    entity = ClassificationEntity(
        name=fqn, fully_qualified_name=fqn, tenant_id="t1",
        payload={"mutuallyExclusive": mutually_exclusive},
    )
    entity.id = f"cls-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _tag(fqn: str) -> TagEntity:
    cls_fqn = fqn.split(".")[0]
    entity = TagEntity(
        name=fqn.split(".")[-1], fully_qualified_name=fqn, tenant_id="t1",
        payload={"classification": {"fullyQualifiedName": cls_fqn}},
    )
    entity.id = f"tag-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _entity(fqn="crm.customer", tags=None) -> GlossaryTermEntity:
    entity = GlossaryTermEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1",
        payload={"tags": tags or []},
    )
    entity.id = "ent-1"
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def fqn_index(monkeypatch):
    index: dict[str, object] = {}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        for entity in index.values():
            if getattr(entity, "id", None) == entity_id:
                return entity
        return None

    monkeypatch.setattr(tas_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(tas_module.EntityRepository, "get_by_id", fake_get_by_id)
    return index


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestApplyTag:
    async def test_apply_tag_appends_payload_and_edge(self, fqn_index):
        fqn_index["PII"] = _classification("PII", mutually_exclusive=False)
        fqn_index["PII.Sensitive"] = _tag("PII.Sensitive")
        entity = fqn_index["crm.customer"] = _entity("crm.customer")
        session = _session()

        updated = await tag_application_service.apply_tag(
            session, "glossaryTerms", "crm.customer", "PII.Sensitive"
        )
        assert [t["tagFQN"] for t in updated.payload["tags"]] == ["PII.Sensitive"]
        edges = [c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], EntityRelationEdge)]
        assert len(edges) == 1
        assert edges[0].relation == "tagOf"
        assert edges[0].from_id == "ent-1"

    async def test_mutually_exclusive_rejects_second_tag_in_same_classification(self, fqn_index):
        fqn_index["PII"] = _classification("PII", mutually_exclusive=True)
        fqn_index["PII.Sensitive"] = _tag("PII.Sensitive")
        fqn_index["PII.None"] = _tag("PII.None")
        fqn_index["crm.customer"] = _entity("crm.customer", tags=[{"tagFQN": "PII.Sensitive"}])
        session = _session()

        with pytest.raises(EntityConflictError):
            await tag_application_service.apply_tag(
                session, "glossaryTerms", "crm.customer", "PII.None"
            )

    async def test_mutually_exclusive_allows_other_classification(self, fqn_index):
        fqn_index["PII"] = _classification("PII", mutually_exclusive=True)
        fqn_index["TIER"] = _classification("TIER", mutually_exclusive=True)
        fqn_index["PII.Sensitive"] = _tag("PII.Sensitive")
        fqn_index["TIER.Gold"] = _tag("TIER.Gold")
        fqn_index["crm.customer"] = _entity("crm.customer", tags=[{"tagFQN": "PII.Sensitive"}])
        session = _session()

        updated = await tag_application_service.apply_tag(
            session, "glossaryTerms", "crm.customer", "TIER.Gold"
        )
        assert {t["tagFQN"] for t in updated.payload["tags"]} == {"PII.Sensitive", "TIER.Gold"}

    async def test_duplicate_tag_rejected(self, fqn_index):
        fqn_index["PII"] = _classification("PII", mutually_exclusive=False)
        fqn_index["PII.Sensitive"] = _tag("PII.Sensitive")
        fqn_index["crm.customer"] = _entity("crm.customer", tags=[{"tagFQN": "PII.Sensitive"}])
        session = _session()

        with pytest.raises(EntityConflictError):
            await tag_application_service.apply_tag(
                session, "glossaryTerms", "crm.customer", "PII.Sensitive"
            )

    async def test_missing_entity_rejected(self, fqn_index):
        fqn_index["PII.Sensitive"] = _tag("PII.Sensitive")
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await tag_application_service.apply_tag(
                session, "glossaryTerms", "crm.ghost", "PII.Sensitive"
            )

    async def test_missing_tag_rejected(self, fqn_index):
        fqn_index["crm.customer"] = _entity("crm.customer")
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await tag_application_service.apply_tag(
                session, "glossaryTerms", "crm.customer", "PII.Ghost"
            )

    async def test_unknown_collection_rejected(self, fqn_index):
        from ontology.common.exceptions import EntitySpecNotFoundError

        session = _session()
        with pytest.raises(EntitySpecNotFoundError):
            await tag_application_service.apply_tag(
                session, "bogusCollections", "crm.customer", "PII.Sensitive"
            )


@pytest.mark.unit
class TestRemoveTag:
    async def test_remove_tag_updates_payload(self, fqn_index):
        fqn_index["PII.Sensitive"] = _tag("PII.Sensitive")
        fqn_index["crm.customer"] = _entity("crm.customer", tags=[{"tagFQN": "PII.Sensitive"}])
        session = _session()

        updated = await tag_application_service.remove_tag(
            session, "glossaryTerms", "crm.customer", "PII.Sensitive"
        )
        assert updated.payload["tags"] == []

    async def test_remove_missing_tag_rejected(self, fqn_index):
        fqn_index["crm.customer"] = _entity("crm.customer", tags=[])
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await tag_application_service.remove_tag(
                session, "glossaryTerms", "crm.customer", "PII.Sensitive"
            )
