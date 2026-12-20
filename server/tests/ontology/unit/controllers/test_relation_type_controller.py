"""术语关系类型注册表控制器单元测试（C14 任务 2.3）

契约形态与错误映射（200 形态/400/404/409）直接调用 handler
（rule/type 控制器同法）；权限门禁经路由依赖闭包内省断言
（require_permission 工厂闭包变量，test_type_controller 同法）。
"""

import inspect
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.glossary import term_relation_type_controller as ctrl
from ontology.models.glossary import TermRelationType


def _session() -> AsyncMock:
    session = AsyncMock()
    session.info = {}
    return session


def _row(code: str = "worksIn", provider: str = "user") -> TermRelationType:
    return TermRelationType(
        id="rt-1",
        code=code,
        display_name=code,
        provider=provider,
        system_defined=provider == "system",
        characteristics={},
        tenant_id="t1",
    )


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.mark.unit
@pytest.mark.asyncio
class TestRelationTypeContract:
    async def test_list_envelope(self, monkeypatch):
        monkeypatch.setattr(
            ctrl.term_relation_type_service,
            "list_types",
            AsyncMock(return_value=[{"code": "relatedTo", "usageCount": 2}]),
        )
        body = await ctrl.list_relation_types(session=_session(), _perm=None)
        assert body == {"data": [{"code": "relatedTo", "usageCount": 2}]}

    async def test_create_201_shape(self, monkeypatch):
        monkeypatch.setattr(
            ctrl.term_relation_type_service,
            "create_type",
            AsyncMock(return_value=_row("worksIn")),
        )
        body = await ctrl.create_relation_type(
            ctrl.RelationTypeCreate(code="worksIn", displayName="Works In"),
            session=_session(),
            _perm=None,
        )
        assert body["code"] == "worksIn"
        assert body["provider"] == "user"
        assert body["systemDefined"] is False

    async def test_create_conflict_409(self, monkeypatch):
        async def raise_conflict(*args, **kwargs):
            raise EntityConflictError("关系类型已存在: relatedTo")

        monkeypatch.setattr(ctrl.term_relation_type_service, "create_type", raise_conflict)
        with pytest.raises(HTTPException) as exc:
            await ctrl.create_relation_type(
                ctrl.RelationTypeCreate(code="relatedTo", displayName="dup"),
                session=_session(),
                _perm=None,
            )
        assert exc.value.status_code == 409

    async def test_create_invalid_400(self, monkeypatch):
        async def raise_invalid(*args, **kwargs):
            raise EntityValidationError("characteristics 仅支持 ['symmetric']")

        monkeypatch.setattr(ctrl.term_relation_type_service, "create_type", raise_invalid)
        with pytest.raises(HTTPException) as exc:
            await ctrl.create_relation_type(
                ctrl.RelationTypeCreate(
                    code="x", displayName="X", characteristics={"transitive": True}
                ),
                session=_session(),
                _perm=None,
            )
        assert exc.value.status_code == 400

    async def test_delete_204(self, monkeypatch):
        monkeypatch.setattr(
            ctrl.term_relation_type_service, "delete_type", AsyncMock(return_value=None)
        )
        response = await ctrl.delete_relation_type("worksIn", session=_session(), _perm=None)
        assert response.status_code == 204

    async def test_delete_in_use_409(self, monkeypatch):
        async def raise_conflict(*args, **kwargs):
            raise EntityConflictError("关系类型仍被 2 条关系引用")

        monkeypatch.setattr(ctrl.term_relation_type_service, "delete_type", raise_conflict)
        with pytest.raises(HTTPException) as exc:
            await ctrl.delete_relation_type("worksIn", session=_session(), _perm=None)
        assert exc.value.status_code == 409

    async def test_delete_missing_404(self, monkeypatch):
        async def raise_missing(*args, **kwargs):
            raise EntityNotFoundError("关系类型不存在: ghost")

        monkeypatch.setattr(ctrl.term_relation_type_service, "delete_type", raise_missing)
        with pytest.raises(HTTPException) as exc:
            await ctrl.delete_relation_type("ghost", session=_session(), _perm=None)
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
class TestRelationTypeRouteGating:
    """三端点分别门控 ontology:relation-type:read/write/delete"""

    def test_routes_gated_with_expected_codes(self):
        gated: dict[tuple[str, str], set[str]] = {}
        for route in ctrl.router.routes:
            key = (next(iter(route.methods)), route.path)
            gated[key] = _dependency_permission_codes(route)
        assert gated[("GET", "/glossaryTermRelationTypes")] == {
            "ontology:relation-type:read"
        }
        assert gated[("POST", "/glossaryTermRelationTypes")] == {
            "ontology:relation-type:write"
        }
        assert gated[("DELETE", "/glossaryTermRelationTypes/{code}")] == {
            "ontology:relation-type:delete"
        }
