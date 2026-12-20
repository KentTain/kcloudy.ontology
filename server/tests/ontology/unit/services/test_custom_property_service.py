"""自定义属性定义域服务单元测试（C10 余项 B3，add-ontology-c10-remaining 组 4）

om_custom_property CRUD：propertyType 6 型校验、enum 无 options 400、
tenant+entityType+name 唯一 409；PATCH 顶层键值形态校验矩阵
（int/boolean/enum/date/string/markdown、remove/嵌套路径/未命中自由放行）。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.common.exceptions import EntityConflictError, EntityNotFoundError, EntityValidationError
from ontology.models.collaboration import OmCustomProperty
from ontology.schemas.collaboration.collaboration import CustomPropertyCreate
from ontology.services.entity.custom_property_service import (
    custom_property_service,
    extract_top_level_key,
    validate_value,
)


def _result(first=None, all_=None) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    result.scalars.return_value.all.return_value = all_ or []
    return result


def _session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.delete = AsyncMock()
    session.get = AsyncMock(return_value=None)
    session.info = {}
    return session


def _definition(**overrides) -> OmCustomProperty:
    defaults = dict(
        entity_type="table",
        name="tier",
        display_name="档位",
        property_type="int",
        config={},
        tenant_id="tenant-1",
    )
    defaults.update(overrides)
    return OmCustomProperty(**defaults)


@pytest.mark.unit
@pytest.mark.asyncio
class TestCustomPropertyCrud:
    async def test_create_happy(self):
        session = _session()
        session.execute = AsyncMock(return_value=_result(first=None))
        schema = CustomPropertyCreate(
            entityType="table", name="tier", propertyType="int"
        )
        definition = await custom_property_service.create_definition(session, schema)
        assert definition.property_type == "int"
        session.add.assert_called_once()

    async def test_create_invalid_property_type_400(self):
        schema = CustomPropertyCreate(
            entityType="table", name="x", propertyType="decimal"
        )
        with pytest.raises(EntityValidationError):
            await custom_property_service.create_definition(_session(), schema)

    async def test_create_enum_requires_options(self):
        schema = CustomPropertyCreate(
            entityType="table", name="level", propertyType="enum", config={}
        )
        with pytest.raises(EntityValidationError):
            await custom_property_service.create_definition(_session(), schema)

    async def test_create_duplicate_409(self):
        session = _session()
        session.execute = AsyncMock(return_value=_result(first=_definition()))
        schema = CustomPropertyCreate(
            entityType="table", name="tier", propertyType="string"
        )
        with pytest.raises(EntityConflictError):
            await custom_property_service.create_definition(session, schema)

    async def test_list_filters_by_entity_type(self):
        rows = [_definition(), _definition(name="owner_team", property_type="string")]
        session = _session()
        session.execute = AsyncMock(return_value=_result(all_=rows))
        result = await custom_property_service.list_definitions(session, entity_type="table")
        assert [row.name for row in result] == ["tier", "owner_team"]
        statement = session.execute.await_args.args[0]
        compiled = str(statement)
        assert "entity_type" in compiled

    async def test_update_partial(self):
        definition = _definition()
        session = _session()
        session.get = AsyncMock(return_value=definition)
        updated = await custom_property_service.update_definition(
            session,
            "prop-1",
            {"displayName": "业务档位", "config": {"maxLength": 16}},
            user_id="u1",
        )
        assert updated.display_name == "业务档位"
        assert updated.updated_by == "u1"

    async def test_update_invalid_type_400(self):
        definition = _definition()
        session = _session()
        session.get = AsyncMock(return_value=definition)
        with pytest.raises(EntityValidationError):
            await custom_property_service.update_definition(
                session, "prop-1", {"propertyType": "datetime"}
            )

    async def test_delete_missing_404(self):
        with pytest.raises(EntityNotFoundError):
            await custom_property_service.delete_definition(_session(), "none")


@pytest.mark.unit
class TestValidateValueMatrix:
    """按 propertyType 校验值形态（EntityValidationError=400）"""

    def test_int_accepts_number(self):
        validate_value(_definition(property_type="int"), 5)

    def test_int_rejects_string_bool_float(self):
        definition = _definition(property_type="int")
        for bad in ("5", True, False, 3.5):
            with pytest.raises(EntityValidationError):
                validate_value(definition, bad)

    def test_boolean_strict(self):
        definition = _definition(property_type="boolean")
        validate_value(definition, True)
        validate_value(definition, False)
        for bad in ("true", 1, 0, None):
            with pytest.raises(EntityValidationError):
                validate_value(definition, bad)

    def test_enum_in_options(self):
        definition = _definition(
            property_type="enum", config={"options": ["High", "Low"]}
        )
        validate_value(definition, "High")
        with pytest.raises(EntityValidationError):
            validate_value(definition, "Middle")

    def test_date_iso_strict(self):
        definition = _definition(property_type="date")
        validate_value(definition, "2026-09-29")
        for bad in ("2026/09/29", "2026-9-9", "not-a-date", 20260929, None):
            with pytest.raises(EntityValidationError):
                validate_value(definition, bad)

    def test_string_max_length(self):
        definition = _definition(property_type="string", config={"maxLength": 4})
        validate_value(definition, "abcd")
        with pytest.raises(EntityValidationError):
            validate_value(definition, "abcde")

    def test_string_rejects_non_str(self):
        with pytest.raises(EntityValidationError):
            validate_value(_definition(property_type="string"), 12)

    def test_markdown_requires_str(self):
        definition = _definition(property_type="markdown")
        validate_value(definition, "# 标题\n正文")
        with pytest.raises(EntityValidationError):
            validate_value(definition, 42)


@pytest.mark.unit
class TestTopLevelKeyExtraction:
    """JSON Pointer 顶层单段路径提取（/key → key；其余 None）"""

    def test_top_level(self):
        assert extract_top_level_key("/tier") == "tier"

    def test_nested_returns_none(self):
        assert extract_top_level_key("/a/b") is None
        assert extract_top_level_key("/a/0") is None

    def test_non_pointer_returns_none(self):
        assert extract_top_level_key("tier") is None
        assert extract_top_level_key("/") is None


@pytest.mark.unit
@pytest.mark.asyncio
class TestValidatePatchOperations:
    """PATCH operations 按定义校验（remove/嵌套/未命中自由放行）"""

    async def test_add_wrong_type_400(self):
        session = _session()
        session.execute = AsyncMock(
            return_value=_result(all_=[_definition(property_type="int")])
        )
        operations = [{"op": "add", "path": "/tier", "value": "high"}]
        with pytest.raises(EntityValidationError):
            await custom_property_service.validate_patch_operations(
                session, "table", operations
            )

    async def test_replace_valid_passes(self):
        session = _session()
        session.execute = AsyncMock(
            return_value=_result(all_=[_definition(property_type="int")])
        )
        operations = [{"op": "replace", "path": "/tier", "value": 3}]
        await custom_property_service.validate_patch_operations(session, "table", operations)

    async def test_remove_op_skipped(self):
        session = _session()
        session.execute = AsyncMock(
            return_value=_result(all_=[_definition(property_type="int")])
        )
        operations = [{"op": "remove", "path": "/tier"}]
        await custom_property_service.validate_patch_operations(session, "table", operations)

    async def test_nested_path_skipped(self):
        session = _session()
        session.execute = AsyncMock(
            return_value=_result(all_=[_definition(property_type="int")])
        )
        operations = [{"op": "add", "path": "/tier/label", "value": "x"}]
        await custom_property_service.validate_patch_operations(session, "table", operations)

    async def test_unmatched_key_free_pass(self):
        session = _session()
        session.execute = AsyncMock(return_value=_result(all_=[]))
        operations = [{"op": "add", "path": "/freeKey", "value": "anything"}]
        await custom_property_service.validate_patch_operations(session, "table", operations)
