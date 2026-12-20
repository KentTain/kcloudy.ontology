"""ontology 实体基类单元测试"""

import pytest
from sqlalchemy.dialects.postgresql import JSONB

from ontology.models import Base
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class _SampleEntity(OntologyEntityBase):
    __tablename__ = "unit_test_entity"


class _SampleEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "unit_test_entity_version"


def teardown_module(module):
    """清理测试动态注册的表，避免污染模块元数据"""
    for table_name in ("unit_test_entity", "unit_test_entity_version"):
        table = Base.metadata.tables.get(f"ontology.{table_name}")
        if table is not None:
            Base.metadata.remove(table)


@pytest.mark.unit
class TestOntologyEntityBase:
    """实体表通用形状：核心列 + payload JSONB + 租户隔离"""

    def test_base_classes_are_abstract(self):
        assert OntologyEntityBase.__abstract__ is True
        assert OntologyEntityVersionBase.__abstract__ is True

    def test_entity_table_in_ontology_schema(self):
        assert _SampleEntity.__table__.schema == "ontology"

    def test_entity_core_columns(self):
        columns = {c.name for c in _SampleEntity.__table__.columns}
        expected = {
            "id",
            "name",
            "fully_qualified_name",
            "version",
            "deleted",
            "payload",
            "tenant_id",
            "created_at",
            "updated_at",
        }
        assert expected <= columns

    def test_payload_is_jsonb(self):
        payload_col = _SampleEntity.__table__.columns["payload"]
        assert isinstance(payload_col.type, JSONB)

    def test_fqn_unique_within_tenant(self):
        constraint = next(
            c
            for c in _SampleEntity.__table__.constraints
            if c.name == "uq_unit_test_entity_tenant_fqn"
        )
        column_names = {c.name for c in constraint.columns}
        assert column_names == {"tenant_id", "fully_qualified_name"}

    def test_entity_is_tenant_scoped(self):
        assert _SampleEntity.__tenant_scoped__ is True


@pytest.mark.unit
class TestOntologyEntityVersionBase:
    """版本历史表通用形状"""

    def test_version_table_in_ontology_schema(self):
        assert _SampleEntityVersion.__table__.schema == "ontology"

    def test_version_columns(self):
        columns = {c.name for c in _SampleEntityVersion.__table__.columns}
        expected = {"id", "entity_id", "name", "fully_qualified_name", "version", "payload", "tenant_id"}
        assert expected <= columns

    def test_version_unique_per_entity(self):
        constraint = next(
            c
            for c in _SampleEntityVersion.__table__.constraints
            if c.name == "uq_unit_test_entity_version_entity_version"
        )
        column_names = {c.name for c in constraint.columns}
        assert column_names == {"tenant_id", "entity_id", "version"}
