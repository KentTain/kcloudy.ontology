"""ometa roundtrip 回归（C5 任务 1.4）

工厂序列化响应 → OM 2.x vendor 实体模型 model_validate 回路：
- 服务族（DatabaseService）create 响应（含脱敏）直接可验证
- 资产族（Database/Table）依赖 C5 根 service 注入 + payload 浅父引用富化
- 未注入的浅引用回路失败（记录本批关闭的缺口）；既有消费方键集合零回归
"""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from metadata_ingestion.vendor_bootstrap import ensure_vendor_on_path

ensure_vendor_on_path()

from metadata.generated.schema.entity.data.database import Database  # noqa: E402
from metadata.generated.schema.entity.data.table import Table  # noqa: E402
from metadata.generated.schema.entity.services.databaseService import (  # noqa: E402
    DatabaseService,
)

from framework.entity import controller_factory as factory_module  # noqa: E402
from ontology.controllers.entity.entity_controller_factory import build_entity_router  # noqa: E402
from ontology.entities import ASSET_SPECS # noqa: E402
from metadata_ingestion.entities import SERVICE_SPECS
from metadata_ingestion.services.service import service_service as service_service_module  # noqa: E402
from ontology.services.entity.entity_serializer import entity_to_om_dict  # noqa: E402
from metadata_ingestion.services.service.service_service import mask_service_response  # noqa: E402

SVC_ID = "3fd7fa2e-1bd1-4b0b-a646-6d6fb90d3f81"
DB_ID = "8a3aaabc-aa29-4a34-9fc6-6a89bd2c5dc2"
SCHEMA_ID = "aa11bb22-cc33-4d44-8e55-ff66778899aa"
TABLE_ID = "f1e2d3c4-b5a6-4789-8a1b-2c3d4e5f6a7b"


def _row(entity_type, row_id, name, fqn, payload):
    return SimpleNamespace(
        id=row_id,
        name=name,
        fully_qualified_name=fqn,
        entity_type=entity_type,
        version=Decimal("0.1"),
        deleted=False,
        payload=payload,
    )


def _make_app(spec, *, create_handler=None, response_transformer=None):
    app = FastAPI()
    app.include_router(
        build_entity_router(
            spec,
            create_handler=create_handler,
            response_transformer=response_transformer,
        ),
        prefix=f"/ontology/api/v1/{spec.collection_path}",
    )
    session = AsyncMock()
    session.info = {}
    from framework.database.dependencies import get_db_session

    app.dependency_overrides[get_db_session] = lambda: session
    return TestClient(app), session


@pytest.mark.unit
class TestOmetaRoundtrip:
    def test_service_create_response_roundtrips_vendor_model(self):
        """服务族 create 响应（连接配置脱敏）经 DatabaseService 模型校验"""
        row = _row(
            "databaseService",
            SVC_ID,
            "pg_prod",
            "pg_prod",
            {
                "serviceType": "Postgres",
                "connection": {
                    "config": {
                        "type": "Postgres",
                        "username": "svc",
                        "authType": {"password": "secret"},
                        "hostPort": "localhost:5432",
                        "database": "db",
                    }
                },
            },
        )

        async def fake_create(session, body):
            return row

        original = service_service_module.service_service.create_service
        service_service_module.service_service.create_service = fake_create
        try:
            client, _ = _make_app(
                SERVICE_SPECS["databaseService"],
                create_handler=service_service_module.service_service.create_service,
                response_transformer=mask_service_response,
            )
            response = client.post(
                "/ontology/api/v1/databaseServices",
                json={"name": "pg_prod", "serviceType": "Postgres", "connection": {}},
            )
        finally:
            service_service_module.service_service.create_service = original

        assert response.status_code == 201
        assert (
            response.json()["connection"]["config"]["authType"]["password"] == "******"
        )
        model = DatabaseService.model_validate(response.json())
        assert model.name.root == "pg_prod"
        assert model.serviceType.value == "Postgres"

    def test_table_response_roundtrips_with_enriched_refs(self, monkeypatch):
        """table 响应经根 service 注入 + databaseSchema 富化后 Table 模型校验通过"""
        table = _row(
            "table",
            TABLE_ID,
            "orders",
            "pg_prod.sales.public.orders",
            {
                "databaseSchema": {"fullyQualifiedName": "pg_prod.sales.public"},
                "columns": [{"name": "id", "dataType": "BIGINT"}],
            },
        )
        ref_rows = [
            _row("databaseService", SVC_ID, "pg_prod", "pg_prod", {}),
            _row("databaseSchema", SCHEMA_ID, "public", "pg_prod.sales.public", {}),
        ]

        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return table

        async def fake_get_by_fqns(self, session, fqns, *, include_deleted=False):
            return [row for row in ref_rows if row.fully_qualified_name in set(fqns)]

        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_fqn", fake_get_by_fqn
        )
        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_fqns", fake_get_by_fqns
        )
        table_client, _ = _make_app(ASSET_SPECS["table"])
        response = table_client.get(
            "/ontology/api/v1/tables/name/pg_prod.sales.public.orders"
        )
        assert response.status_code == 200
        body = response.json()
        model = Table.model_validate(body)
        assert str(model.service.id.root) == SVC_ID
        assert model.service.name == "pg_prod"
        assert str(model.databaseSchema.id.root) == SCHEMA_ID

    def test_database_response_roundtrips_with_service_ref(self, monkeypatch):
        database = _row(
            "database",
            DB_ID,
            "sales",
            "pg_prod.sales",
            {"service": {"fullyQualifiedName": "pg_prod"}},
        )

        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return database

        async def fake_get_by_fqns(self, session, fqns, *, include_deleted=False):
            if "pg_prod" in set(fqns):
                return [_row("databaseService", SVC_ID, "pg_prod", "pg_prod", {})]
            return []

        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_fqn", fake_get_by_fqn
        )
        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_fqns", fake_get_by_fqns
        )
        asset_specs = ASSET_SPECS
        client, _ = _make_app(asset_specs["database"])
        response = client.get("/ontology/api/v1/databases/name/pg_prod.sales")
        assert response.status_code == 200
        model = Database.model_validate(response.json())
        assert model.service.fullyQualifiedName == "pg_prod"

    def test_unresolved_refs_keep_shallow_payload_no_regression(self, monkeypatch):
        """引用行缺失时响应保持既有浅引用形态（键集合零回归）"""
        table = _row(
            "table",
            TABLE_ID,
            "orders",
            "pg_prod.sales.public.orders",
            {
                "databaseSchema": {"fullyQualifiedName": "pg_prod.sales.public"},
                "columns": [{"name": "id", "dataType": "BIGINT"}],
            },
        )

        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return table

        async def fake_get_by_fqns(self, session, fqns, *, include_deleted=False):
            return []

        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_fqn", fake_get_by_fqn
        )
        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_fqns", fake_get_by_fqns
        )
        asset_specs = ASSET_SPECS
        client, _ = _make_app(asset_specs["table"])
        response = client.get(
            "/ontology/api/v1/tables/name/pg_prod.sales.public.orders"
        )
        assert response.status_code == 200
        body = response.json()
        assert set(body) == set(entity_to_om_dict(table))
        assert body["databaseSchema"] == {"fullyQualifiedName": "pg_prod.sales.public"}

    def test_shallow_ref_vendor_validation_failure_documented(self):
        """未富化的浅引用回路失败——C5 注入所关闭的缺口（守护测试）"""
        shallow = {
            "id": TABLE_ID,
            "name": "orders",
            "fullyQualifiedName": "pg_prod.sales.public.orders",
            "version": 0.1,
            "deleted": False,
            "service": {"fullyQualifiedName": "pg_prod"},
            "databaseSchema": {"fullyQualifiedName": "pg_prod.sales.public"},
            "columns": [{"name": "id", "dataType": "BIGINT"}],
        }
        with pytest.raises(Exception):
            Table.model_validate(shallow)
