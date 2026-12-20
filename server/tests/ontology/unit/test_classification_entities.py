"""classification/tag 实体族（模型/注册表/Schema/服务）单元测试"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.models.classification import (
    ClassificationEntity,
    TagEntity,
)
from ontology.registry import get_entity_spec
from ontology.schemas.classification.classification import ClassificationCreate, TagCreate
from ontology.services.classification import classification_service as cs_module
from ontology.services.classification.classification_service import tag_service


def _classification(fqn="PII", mutually_exclusive=False) -> ClassificationEntity:
    entity = ClassificationEntity(
        name=fqn,
        fully_qualified_name=fqn,
        tenant_id="t1",
        payload={"mutuallyExclusive": mutually_exclusive},
    )
    entity.id = "cls-1"
    entity.version = Decimal("0.1")
    return entity


def _mock_session(first_row=None):
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = first_row
    session.execute.return_value = result
    return session


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestClassificationModels:
    def test_tables_in_ontology_schema(self):
        assert ClassificationEntity.__tablename__ == "classification_entity"
        assert TagEntity.__tablename__ == "tag_entity"
        assert ClassificationEntity.__table__.schema == "ontology"
        assert TagEntity.__table__.schema == "ontology"

    def test_specs_registered(self):
        import ontology.entities  # noqa: F401

        assert get_entity_spec("classification").collection_path == "classifications"
        assert get_entity_spec("tag").collection_path == "tags"


@pytest.mark.unit
class TestClassificationSchemas:
    def test_classification_create_defaults(self):
        schema = ClassificationCreate(name="PII")
        assert schema.mutuallyExclusive is False

    def test_tag_create_requires_classification(self):
        with pytest.raises(ValueError):
            TagCreate(name="Sensitive")

    def test_tag_create_shape(self):
        schema = TagCreate(name="Sensitive", classification="PII", description="敏感数据")
        assert schema.classification == "PII"


@pytest.mark.unit
class TestTagService:
    """标签创建：FQN = classification.tagName，分类必须存在"""

    async def test_create_tag_derives_fqn(self, monkeypatch):
        classification = _classification()
        fqn_index = {"PII": classification}

        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return fqn_index.get(fqn)

        monkeypatch.setattr(cs_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
        session = _mock_session()
        tag = await tag_service.create_tag(
            session, {"name": "Sensitive", "classification": "PII"}
        )
        assert tag.fully_qualified_name == "PII.Sensitive"
        assert tag.payload["classification"]["fullyQualifiedName"] == "PII"

    async def test_create_tag_missing_classification(self, monkeypatch):
        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return None

        monkeypatch.setattr(cs_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
        session = _mock_session()
        from ontology.common.exceptions import EntityNotFoundError

        with pytest.raises(EntityNotFoundError):
            await tag_service.create_tag(session, {"name": "Sensitive", "classification": "nope"})
