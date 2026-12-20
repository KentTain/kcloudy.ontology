"""实体 Controller 工厂单元测试

以 mock 会话验证 OM 兼容路由的端点行为与错误映射；
真实数据库链路由任务 1.13 集成测试覆盖。
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.tenant.context import TenantContext
from ontology.models import Base
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase
from ontology.registry import EntitySpec
from ontology.controllers.entity.entity_controller_factory import build_entity_router


class _CtlEntity(OntologyEntityBase):
    __tablename__ = "unit_ctl_entity"


class _CtlEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "unit_ctl_entity_version"


def teardown_module(module):
    for table_name in ("unit_ctl_entity", "unit_ctl_entity_version"):
        table = Base.metadata.tables.get(f"ontology.{table_name}")
        if table is not None:
            Base.metadata.remove(table)


def _make_spec() -> EntitySpec:
    return EntitySpec(
        entity_type="unitCtlEntity",
        collection_path="unitCtlEntities",
        model=_CtlEntity,
        version_model=_CtlEntityVersion,
        permission_resource="unit-ctl-entity",
    )


def _make_client(first_row=None, scalars_all=None) -> TestClient:
    app = FastAPI()
    app.include_router(build_entity_router(_make_spec()), prefix="/ontology/api/v1/unitCtlEntities")

    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = first_row
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalar_one.return_value = 1
    session.execute.return_value = result

    from framework.database.dependencies import get_db_session

    app.dependency_overrides[get_db_session] = lambda: session
    return TestClient(app), session


def _entity_row(**overrides) -> _CtlEntity:
    defaults = dict(
        name="crm",
        fully_qualified_name="crm",
        tenant_id="tenant-1",
        payload={"displayName": "CRM"},
    )
    defaults.update(overrides)
    entity = _CtlEntity(**defaults)
    entity.id = overrides.get("id", "entity-1")
    entity.version = overrides.get("version", Decimal("0.1"))
    entity.deleted = overrides.get("deleted", False)
    return entity


@pytest.fixture(autouse=True)
def _tenant_context():
    TenantContext.set_tenant_id("tenant-1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestEntityControllerFactory:
    """OM 兼容 CRUD 端点"""

    def test_post_create_returns_201_with_entity(self):
        client, _ = _make_client(first_row=None)
        response = client.post("/ontology/api/v1/unitCtlEntities", json={"name": "crm", "displayName": "CRM"})
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "crm"
        assert body["fullyQualifiedName"] == "crm"
        assert body["version"] == 0.1
        assert body["displayName"] == "CRM"

    def test_post_create_conflict_returns_409(self):
        client, _ = _make_client(first_row=_entity_row())
        response = client.post("/ontology/api/v1/unitCtlEntities", json={"name": "crm"})
        assert response.status_code == 409

    def test_post_create_missing_tenant_returns_500(self):
        client, _ = _make_client(first_row=None)
        TenantContext.clear()
        response = client.post("/ontology/api/v1/unitCtlEntities", json={"name": "crm"})
        assert response.status_code == 500

    def test_get_list_returns_om_shape(self):
        rows = [_entity_row()]
        client, _ = _make_client(first_row=None, scalars_all=rows)
        response = client.get("/ontology/api/v1/unitCtlEntities?limit=10")
        assert response.status_code == 200
        body = response.json()
        assert "data" in body
        assert "paging" in body
        assert body["data"][0]["fullyQualifiedName"] == "crm"

    def test_get_by_id_missing_returns_404(self):
        client, _ = _make_client(first_row=None)
        response = client.get("/ontology/api/v1/unitCtlEntities/entity-1")
        assert response.status_code == 404

    def test_get_by_id_returns_entity(self):
        client, _ = _make_client(first_row=_entity_row())
        response = client.get("/ontology/api/v1/unitCtlEntities/entity-1")
        assert response.status_code == 200
        assert response.json()["name"] == "crm"

    def test_patch_applies_ops_and_bumps_version(self):
        entity = _entity_row()
        entity.payload = {"displayName": "CRM"}
        client, _ = _make_client(first_row=entity)
        response = client.patch(
            "/ontology/api/v1/unitCtlEntities/entity-1",
            json=[{"op": "add", "path": "/description", "value": "desc"}],
        )
        assert response.status_code == 200
        body = response.json()
        assert body["version"] == 0.2
        assert body["description"] == "desc"

    def test_patch_invalid_op_returns_400(self):
        entity = _entity_row()
        client, _ = _make_client(first_row=entity)
        response = client.patch(
            "/ontology/api/v1/unitCtlEntities/entity-1",
            json=[{"op": "remove", "path": "/missing"}],
        )
        assert response.status_code == 400

    def test_delete_soft_deletes(self):
        entity = _entity_row()
        client, _ = _make_client(first_row=entity)
        response = client.delete("/ontology/api/v1/unitCtlEntities/entity-1")
        assert response.status_code == 200
        assert response.json()["deleted"] is True
        assert entity.deleted is True

    def test_delete_missing_returns_404(self):
        client, _ = _make_client(first_row=None)
        response = client.delete("/ontology/api/v1/unitCtlEntities/entity-1")
        assert response.status_code == 404

    def test_versions_returns_list(self):
        entity = _entity_row()
        version_row = _CtlEntityVersion(
            entity_id="entity-1",
            name="crm",
            fully_qualified_name="crm",
            version=Decimal("0.1"),
            payload={},
            tenant_id="tenant-1",
        )
        client, _ = _make_client(first_row=entity, scalars_all=[version_row])
        response = client.get("/ontology/api/v1/unitCtlEntities/entity-1/versions")
        assert response.status_code == 200
        body = response.json()
        assert "data" in body
        assert body["data"][0]["version"] == 0.1
