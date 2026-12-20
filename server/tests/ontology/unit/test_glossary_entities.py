"""glossary 实体族（模型/注册表/Schema）单元测试"""

import pytest

from ontology.models.glossary import (
    GlossaryEntity,
    GlossaryEntityVersion,
    GlossaryTermEntity,
    GlossaryTermEntityVersion,
)
from ontology.registry import get_entity_spec, get_spec_by_collection
from ontology.schemas.glossary.glossary import GlossaryCreate, GlossaryTermCreate


@pytest.mark.unit
class TestGlossaryModels:
    """实体表形状（继承 OntologyEntityBase 通用核心列）"""

    def test_table_names_and_schema(self):
        for model in (GlossaryEntity, GlossaryTermEntity):
            assert model.__table__.schema == "ontology"
            assert model.__tablename__ in {"glossary_entity", "glossary_term_entity"}
        assert GlossaryEntityVersion.__table__.schema == "ontology"
        assert GlossaryTermEntityVersion.__tablename__ == "glossary_term_entity_version"

    def test_core_columns_inherited(self):
        columns = {c.name for c in GlossaryTermEntity.__table__.columns}
        assert {
            "id",
            "name",
            "fully_qualified_name",
            "version",
            "deleted",
            "payload",
            "tenant_id",
        } <= columns


@pytest.mark.unit
class TestEntitySpecRegistration:
    """内置实体注册表登记（import ontology.entities 生效）"""

    def test_glossary_spec(self):
        import ontology.entities  # noqa: F401

        spec = get_entity_spec("glossary")
        assert spec.model is GlossaryEntity
        assert spec.collection_path == "glossaries"
        assert spec.permission_resource == "glossary"

    def test_glossary_term_spec(self):
        import ontology.entities  # noqa: F401

        spec = get_entity_spec("glossaryTerm")
        assert spec.model is GlossaryTermEntity
        assert spec.collection_path == "glossaryTerms"
        assert spec.permission_resource == "term"

    def test_collection_lookup(self):
        import ontology.entities  # noqa: F401

        assert get_spec_by_collection("glossaries").entity_type == "glossary"
        assert get_spec_by_collection("glossaryTerms").entity_type == "glossaryTerm"


@pytest.mark.unit
class TestGlossarySchemas:
    """OM camelCase 契约 Schema：必填/枚举/透传未知字段"""

    def test_glossary_create_minimal(self):
        schema = GlossaryCreate(name="crm")
        assert schema.name == "crm"

    def test_glossary_create_camel_case_fields(self):
        schema = GlossaryCreate(name="crm", displayName="CRM", description="客户域")
        assert schema.displayName == "CRM"

    def test_glossary_term_create_requires_glossary(self):
        with pytest.raises(ValueError):
            GlossaryTermCreate(name="customer")

    def test_glossary_term_create_status_default_draft(self):
        schema = GlossaryTermCreate(name="customer", glossary="crm")
        assert schema.status == "Draft"

    def test_glossary_term_create_invalid_status(self):
        with pytest.raises(ValueError):
            GlossaryTermCreate(name="customer", glossary="crm", status="Bogus")

    def test_glossary_term_create_allows_om_extras(self):
        schema = GlossaryTermCreate(
            name="customer",
            glossary="crm",
            mutuallyExclusive=False,
            reviewers=[{"id": "u1", "type": "user"}],
            someFutureOmField={"x": 1},
        )
        extras = schema.model_extra or {}
        assert "someFutureOmField" in extras
        assert "mutuallyExclusive" not in extras

    def test_glossary_term_create_detail_fields(self):
        """C10 余项 B5：synonyms/references 契约显式化（OM glossaryTerm 同形）"""
        schema = GlossaryTermCreate(
            name="customer",
            glossary="crm",
            synonyms=["数据表", "物理表"],
            references=[{"name": "Wiki", "endpoint": "https://wiki.example.com/customer"}],
        )
        assert schema.synonyms == ["数据表", "物理表"]
        assert schema.references == [
            {"name": "Wiki", "endpoint": "https://wiki.example.com/customer"}
        ]
        extras = schema.model_extra or {}
        assert "synonyms" not in extras
        assert "references" not in extras

    def test_glossary_term_create_detail_fields_default_none(self):
        schema = GlossaryTermCreate(name="customer", glossary="crm")
        assert schema.synonyms is None
        assert schema.references is None
