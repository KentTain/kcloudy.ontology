"""实体注册表单元测试"""

import pytest

from ontology.models import Base
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase
from ontology.registry import (
    EntitySpec,
    EntitySpecNotFoundError,
    get_entity_spec,
    get_spec_by_collection,
    iter_entity_specs,
    register_entity,
    unregister_entity,
)


class _RegistryEntity(OntologyEntityBase):
    __tablename__ = "unit_registry_entity"


class _RegistryEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "unit_registry_entity_version"


def teardown_module(module):
    for table_name in ("unit_registry_entity", "unit_registry_entity_version"):
        table = Base.metadata.tables.get(f"ontology.{table_name}")
        if table is not None:
            Base.metadata.remove(table)


def _make_spec(
    entity_type: str = "unitEntity",
    collection_path: str = "unitEntities",
) -> EntitySpec:
    return EntitySpec(
        entity_type=entity_type,
        collection_path=collection_path,
        model=_RegistryEntity,
        version_model=_RegistryEntityVersion,
        permission_resource="unit-entity",
    )


@pytest.fixture(autouse=True)
def _clean_registry():
    yield
    for spec in list(iter_entity_specs()):
        if spec.entity_type.startswith("unit"):
            unregister_entity(spec.entity_type)


@pytest.mark.unit
class TestEntityRegistry:
    """实体类型注册与查询"""

    def test_register_and_lookup(self):
        spec = _make_spec()
        register_entity(spec)
        assert get_entity_spec("unitEntity") is spec
        assert get_spec_by_collection("unitEntities") is spec
        assert spec in list(iter_entity_specs())

    def test_register_duplicate_entity_type_raises(self):
        register_entity(_make_spec())
        with pytest.raises(ValueError, match="unitEntity"):
            register_entity(_make_spec(entity_type="unitEntity", collection_path="otherPaths"))

    def test_register_duplicate_collection_path_raises(self):
        register_entity(_make_spec())
        with pytest.raises(ValueError, match="unitEntities"):
            register_entity(_make_spec(entity_type="otherType", collection_path="unitEntities"))

    def test_unknown_entity_type_raises(self):
        with pytest.raises(EntitySpecNotFoundError):
            get_entity_spec("nonexistent")

    def test_unknown_collection_path_raises(self):
        with pytest.raises(EntitySpecNotFoundError):
            get_spec_by_collection("nonexistent")


@pytest.mark.unit
class TestSpecExtensionFields:
    """EntitySpec 扩展字段默认值与归属过滤（MI 底座化批 A5）"""

    def test_extension_field_defaults(self):
        spec = _make_spec()
        assert spec.owner is None
        assert spec.parent_field is None
        assert spec.patch_guards == ()
        assert spec.list_filter_resolvers == ()
        assert spec.csv_mask is None

    def test_iter_entity_specs_filters_by_owner(self):
        from dataclasses import replace

        owned = replace(_make_spec(entity_type="unitOwned", collection_path="unitOwnedPaths"), owner="ontology")
        foreign = replace(_make_spec(entity_type="unitForeign", collection_path="unitForeignPaths"), owner="meta")
        register_entity(owned)
        register_entity(foreign)

        ontology_specs = list(iter_entity_specs(owner="ontology"))
        assert owned in ontology_specs
        assert foreign not in ontology_specs
        meta_specs = list(iter_entity_specs(owner="meta"))
        assert foreign in meta_specs
        assert owned not in meta_specs
        # 不带 owner 参数时全量返回（含未声明归属的存量 spec）
        assert owned in list(iter_entity_specs())
        assert foreign in list(iter_entity_specs())
