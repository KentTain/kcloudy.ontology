"""自定义属性定义控制器单元测试（C10 余项 B3，组 4）

契约形态（camelCase 裸体 / 裸列表 / {"deleted": id}）、领域异常→HTTP
状态码映射（404/409/400）。直接调用 handler（协作域契约测试同法），
mock service 层；写端点门控 ontology:task:write 由路由依赖声明承载
（module 头部挂载与门控装配见 test_module_descriptor）。
"""

import inspect
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.entity import type_controller
from ontology.models.collaboration import OmCustomProperty
from ontology.schemas.collaboration.collaboration import CustomPropertyCreate, CustomPropertyUpdate


def _session() -> AsyncMock:
    session = AsyncMock()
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
class TestTypeControllerContract:
    async def test_list_returns_bare_array(self, monkeypatch):
        monkeypatch.setattr(
            type_controller.custom_property_service,
            "list_definitions",
            AsyncMock(return_value=[_definition(), _definition(name="owner_team")]),
        )
        body = await type_controller.list_types(entityType="table", session=_session())
        assert [item["name"] for item in body] == ["tier", "owner_team"]
        assert body[0]["propertyType"]["name"] == "int"
        assert body[0]["entityType"] == "table"

    async def test_create_returns_bare_camelcase(self, monkeypatch):
        definition = _definition()
        monkeypatch.setattr(
            type_controller.custom_property_service,
            "create_definition",
            AsyncMock(return_value=definition),
        )
        schema = CustomPropertyCreate(
            entityType="table", name="tier", propertyType="int"
        )
        body = await type_controller.create_type(schema, _session(), user_id="u1")
        assert body["name"] == "tier"
        assert body["propertyType"]["name"] == "int"

    async def test_create_duplicate_maps_409(self, monkeypatch):
        async def raise_conflict(session, schema, *, user_id=None):
            raise EntityConflictError("属性已存在")

        monkeypatch.setattr(
            type_controller.custom_property_service,
            "create_definition",
            raise_conflict,
        )
        schema = CustomPropertyCreate(entityType="table", name="tier", propertyType="int")
        with pytest.raises(HTTPException) as exc:
            await type_controller.create_type(schema, _session(), user_id="u1")
        assert exc.value.status_code == 409

    async def test_create_invalid_type_maps_400(self, monkeypatch):
        async def raise_invalid(session, schema, *, user_id=None):
            raise EntityValidationError("propertyType 枚举外")

        monkeypatch.setattr(
            type_controller.custom_property_service,
            "create_definition",
            raise_invalid,
        )
        schema = CustomPropertyCreate(entityType="table", name="x", propertyType="decimal")
        with pytest.raises(HTTPException) as exc:
            await type_controller.create_type(schema, _session(), user_id="u1")
        assert exc.value.status_code == 400

    async def test_update_returns_updated_body(self, monkeypatch):
        definition = _definition(display_name="业务档位")
        monkeypatch.setattr(
            type_controller.custom_property_service,
            "update_definition",
            AsyncMock(return_value=definition),
        )
        schema = CustomPropertyUpdate(displayName="业务档位")
        body = await type_controller.update_type(
            "prop-1", schema, _session(), user_id="u1"
        )
        assert body["displayName"] == "业务档位"

    async def test_update_missing_maps_404(self, monkeypatch):
        async def raise_missing(session, property_id, changes, *, user_id=None):
            raise EntityNotFoundError(f"属性定义不存在: {property_id}")

        monkeypatch.setattr(
            type_controller.custom_property_service,
            "update_definition",
            raise_missing,
        )
        with pytest.raises(HTTPException) as exc:
            await type_controller.update_type(
                "none", CustomPropertyUpdate(displayName="x"), _session(), user_id="u1"
            )
        assert exc.value.status_code == 404

    async def test_delete_returns_deleted_envelope(self, monkeypatch):
        monkeypatch.setattr(
            type_controller.custom_property_service,
            "delete_definition",
            AsyncMock(return_value=None),
        )
        body = await type_controller.delete_type("prop-1", _session(), user_id="u1")
        assert body == {"deleted": "prop-1"}

    async def test_delete_missing_maps_404(self, monkeypatch):
        async def raise_missing(session, property_id):
            raise EntityNotFoundError(f"属性定义不存在: {property_id}")

        monkeypatch.setattr(
            type_controller.custom_property_service,
            "delete_definition",
            raise_missing,
        )
        with pytest.raises(HTTPException) as exc:
            await type_controller.delete_type("none", _session(), user_id="u1")
        assert exc.value.status_code == 404


def _dependency_permission_codes(route) -> set[str]:
    """收集路由依赖闭包里的权限码（require_permission 工厂闭包变量）"""
    codes: set[str] = set()
    for dep in getattr(route, "dependant", None).dependencies or []:
        for value in inspect.getclosurevars(dep.call).nonlocals.values():
            if isinstance(value, str) and value.startswith("ontology:"):
                codes.add(value)
    return codes


@pytest.mark.unit
class TestTypeRouterGating:
    """写端点（POST/PUT/DELETE）声明 ontology:task:write 门控，读端点仅登录态"""

    def test_write_routes_gated(self):
        gated: set = set()
        plain: set = set()
        for route in type_controller.router.routes:
            target = gated if _dependency_permission_codes(route) else plain
            target.add((next(iter(route.methods)), route.path))
        assert ("POST", "/types") in gated
        assert ("PUT", "/types/{property_id}") in gated
        assert ("DELETE", "/types/{property_id}") in gated
        assert ("GET", "/types") in plain
