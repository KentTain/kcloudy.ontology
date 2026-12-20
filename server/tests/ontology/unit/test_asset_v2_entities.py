"""资产实体族 v2 单元测试（一期任务 6.1）

十类新实体（九类 v2 资产 + mlmodelService）：
注册与权限码存在性、工厂标准端点（create/list/name/versions）、
payload 校验拒绝（create_schema 必填缺失 → 400，extra 字段透传 → 201）。
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import metadata_ingestion.entities  # noqa: F401  服务族 spec 归 mi（消除收集顺序依赖）
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import ontology.entities  # noqa: F401  # import 即登记注册表
from framework.tenant.context import TenantContext
from ontology.controllers.entity.entity_controller_factory import build_entity_router
from ontology.entities import ASSET_V2_SPECS
from ontology.models.asset import OmAssetEntity, OmAssetEntityVersion
from metadata_ingestion.models.service import ServiceEntity, ServiceEntityVersion
from ontology.module import OntologyModule
from ontology.registry import get_spec_by_collection

# 10 类新实体 = 九类 v2 资产 + 机器学习服务（第七类服务）
TEN_ENTITIES = [
    ("topics", "topic"),
    ("pipelines", "pipeline"),
    ("mlmodels", "mlmodel"),
    ("containers", "container"),
    ("storedProcedures", "storedProcedure"),
    ("queries", "query"),
    ("dashboardDataModels", "dashboardDataModel"),
    ("searchIndexes", "searchIndex"),
    ("charts", "chart"),
    ("mlmodelServices", "mlmodelService"),
]

# 各实体 create_schema 必填字段（name 由工厂统一要求，此处补齐 OM 关键字段）
_REQUIRED_BODY: dict[str, dict] = {
    "topic": {"parent": "svc"},
    "pipeline": {"parent": "svc"},
    "mlmodel": {"parent": "svc", "algorithm": "random-forest"},
    "container": {"parent": "svc"},
    "storedProcedure": {"parent": "db.schema"},
    "query": {"query": "SELECT 1"},
    "dashboardDataModel": {"parent": "dash"},
    "searchIndex": {"parent": "svc"},
    "chart": {"parent": "dash"},
    "mlmodelService": {"serviceType": "Sklearn"},
}


def _make_client(spec, first_row=None, scalars_all=None) -> tuple[TestClient, AsyncMock]:
    app = FastAPI()
    app.include_router(
        build_entity_router(spec), prefix=f"/ontology/api/v1/{spec.collection_path}"
    )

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


def _entity_row(spec, **overrides):
    defaults = dict(
        name="itest",
        fully_qualified_name="itest",
        tenant_id="tenant-1",
        payload={"displayName": "IT"},
        entity_type=spec.entity_type,
    )
    defaults.update(overrides)
    entity = spec.model(**defaults)
    entity.id = overrides.get("id", "entity-1")
    entity.version = overrides.get("version", Decimal("0.1"))
    entity.deleted = overrides.get("deleted", False)
    return entity


def _version_row(spec):
    version_model = spec.version_model
    return version_model(
        entity_id="entity-1",
        name="itest",
        fully_qualified_name="itest",
        version=Decimal("0.1"),
        payload={},
        tenant_id="tenant-1",
    )


@pytest.fixture(autouse=True)
def _tenant_context():
    TenantContext.set_tenant_id("tenant-1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestTenEntitiesRegistered:
    @pytest.mark.parametrize(("collection", "entity_type"), TEN_ENTITIES)
    def test_spec_registered(self, collection, entity_type):
        spec = get_spec_by_collection(collection)
        assert spec.entity_type == entity_type

    def test_v2_assets_share_single_table(self):
        for spec in ASSET_V2_SPECS.values():
            assert spec.model is OmAssetEntity
            assert spec.version_model is OmAssetEntityVersion

    def test_mlmodel_service_registered(self):
        spec = get_spec_by_collection("mlmodelServices")
        assert spec.model is ServiceEntity
        assert spec.version_model is ServiceEntityVersion
        assert spec.permission_resource == "service"

    def test_permission_codes_declared(self):
        """十类实体的读/写权限码均在模块 PermissionDef 中登记

        service 资源码已迁 meta 模块声明（MI 底座化批 C2）——本体定义不含，
        mi 定义含 meta:service:read/write；pipeline 资源（data-pipeline 权限
        资源名）沿用本体声明不受影响。
        """
        from metadata_ingestion.module import MetadataIngestionModule

        ontology_codes = {
            p.code for p in OntologyModule().get_module_definition().permissions
        }
        meta_codes = {
            p.code for p in MetadataIngestionModule().get_module_definition().permissions
        }
        resources = {spec.permission_resource for spec in ASSET_V2_SPECS.values()}
        for resource in sorted(resources):
            assert f"ontology:{resource}:read" in ontology_codes, resource
            assert f"ontology:{resource}:write" in ontology_codes, resource
        assert "ontology:service:read" not in ontology_codes
        assert "meta:service:read" in meta_codes
        assert "meta:service:write" in meta_codes


@pytest.mark.unit
@pytest.mark.parametrize(("collection", "entity_type"), TEN_ENTITIES)
class TestStandardEndpoints:
    """OM 兼容标准端点（每类实体走一遍 create/list/name/versions）"""

    def test_post_create_returns_201(self, collection, entity_type):
        spec = get_spec_by_collection(collection)
        client, _ = _make_client(spec, first_row=None)
        body = {"name": "itest", **_REQUIRED_BODY[entity_type]}
        response = client.post(f"/ontology/api/v1/{collection}", json=body)
        assert response.status_code == 201
        created = response.json()
        assert created["name"] == "itest"
        assert created["fullyQualifiedName"] == "itest"
        assert created["version"] == 0.1

    def test_get_list_and_name(self, collection, entity_type):
        spec = get_spec_by_collection(collection)
        row = _entity_row(spec)
        client, _ = _make_client(spec, first_row=row, scalars_all=[row])
        response = client.get(f"/ontology/api/v1/{collection}?limit=10")
        assert response.status_code == 200
        body = response.json()
        assert body["data"][0]["name"] == "itest"
        assert "paging" in body

        response = client.get(f"/ontology/api/v1/{collection}/name/itest")
        assert response.status_code == 200
        assert response.json()["fullyQualifiedName"] == "itest"

    def test_get_list_limit_zero_returns_paging_only(self, collection, entity_type):
        """OM 契约：limit=0 合法——仅取分页 total 返回空 data（Alon 详情页计数依赖）"""
        spec = get_spec_by_collection(collection)
        client, _ = _make_client(spec, scalars_all=[])
        response = client.get(f"/ontology/api/v1/{collection}?limit=0")
        assert response.status_code == 200
        body = response.json()
        assert body["data"] == []
        assert body["paging"]["total"] == 1

    def test_get_versions(self, collection, entity_type):
        spec = get_spec_by_collection(collection)
        client, _ = _make_client(
            spec, first_row=_entity_row(spec), scalars_all=[_version_row(spec)]
        )
        response = client.get("/ontology/api/v1/{collection}/entity-1/versions".format(collection=collection))
        assert response.status_code == 200
        body = response.json()
        assert body["data"][0]["version"] == 0.1


@pytest.mark.unit
class TestPayloadValidation:
    """create_schema 必填字段缺失 → 400；extra 字段透传 → 201"""

    @pytest.mark.parametrize(
        ("collection", "body"),
        [
            ("topics", {"name": "t"}),  # 缺 parent
            ("pipelines", {"name": "p", "parent": "svc"}),  # 合法，对照
            ("mlmodels", {"name": "m", "parent": "svc"}),  # 缺 algorithm
            ("queries", {"name": "q"}),  # 缺 query
            ("charts", {"parent": "dash"}),  # 缺 name（工厂级）
        ],
    )
    def test_missing_required_fields_rejected(self, collection, body):
        spec = get_spec_by_collection(collection)
        client, _ = _make_client(spec, first_row=None)
        response = client.post(f"/ontology/api/v1/{collection}", json=body)
        if body == {"name": "p", "parent": "svc"}:
            assert response.status_code == 201
        else:
            assert response.status_code == 400

    def test_extra_fields_passthrough(self):
        spec = get_spec_by_collection("charts")
        client, _ = _make_client(spec, first_row=None)
        response = client.post(
            "/ontology/api/v1/charts",
            json={"name": "c", "parent": "dash", "customField": {"a": 1}},
        )
        assert response.status_code == 201
