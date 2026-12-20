"""工厂 capability 通用模式单元测试（一期任务 6.2）

路由清单按 spec.capabilities 条件装配（query 仅 bulk，topic 全量）；
restore / FQN 变体 / bulk / CSV dryRun 与回滚 / vote 身份缺失逐项验证。
social 服务幂等语义见 services/test_entity_social.py。
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.tenant.context import TenantContext
from framework.entity import controller_factory as factory_module
from ontology.controllers.entity.entity_controller_factory import build_entity_router
from ontology.entities import ASSET_V2_SPECS, GLOSSARY_SPEC
from ontology.models.asset import OmAssetEntity
from framework.entity.capabilities import CAPABILITY_PROVIDERS, CsvImportError

TOPIC_SPEC = ASSET_V2_SPECS["topic"]
QUERY_SPEC = ASSET_V2_SPECS["query"]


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


def _topic_row(**overrides) -> OmAssetEntity:
    defaults = dict(
        name="events",
        fully_qualified_name="pg.prod.events",
        tenant_id="tenant-1",
        payload={"parent": "svc"},
        entity_type="topic",
    )
    defaults.update(overrides)
    entity = OmAssetEntity(**defaults)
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
class TestCapabilityRouteInventory:
    @staticmethod
    def _route_methods(spec) -> set[tuple[str, str]]:
        router = build_entity_router(spec)
        return {
            (method, route.path)
            for route in router.routes
            for method in getattr(route, "methods", set())
        }

    def test_full_capability_spec_registers_all_modes(self):
        routes = self._route_methods(TOPIC_SPEC)
        assert ("PUT", "/restore") in routes
        assert ("PUT", "/bulk") in routes
        assert ("PUT", "/{entity_id}/vote") in routes
        assert ("GET", "/{entity_id}/followers") in routes
        assert ("PUT", "/{entity_id}/followers") in routes
        assert ("DELETE", "/async/{entity_id}") in routes
        assert ("PATCH", "/name/{fqn:path}") in routes
        assert ("DELETE", "/name/{fqn:path}") in routes
        assert ("GET", "/name/{fqn:path}/export") in routes
        assert ("PUT", "/name/{fqn:path}/import") in routes

    def test_bulk_only_spec_registers_standard_plus_bulk(self):
        routes = self._route_methods(QUERY_SPEC)
        assert ("PUT", "/bulk") in routes
        for absent in (
            ("PUT", "/restore"),
            ("PUT", "/{entity_id}/vote"),
            ("DELETE", "/async/{entity_id}"),
            ("PATCH", "/name/{fqn:path}"),
            ("PUT", "/name/{fqn:path}/import"),
        ):
            assert absent not in routes, absent


@pytest.mark.unit
class TestRestoreCapability:
    def test_restore_revives_soft_deleted_entity(self):
        row = _topic_row(deleted=True)
        client, _ = _make_client(TOPIC_SPEC, first_row=row)
        response = client.put("/ontology/api/v1/topics/restore", json={"id": "entity-1"})
        assert response.status_code == 200
        assert row.deleted is False

    def test_restore_missing_returns_404(self):
        client, _ = _make_client(TOPIC_SPEC, first_row=None)
        response = client.put("/ontology/api/v1/topics/restore", json={"id": "nope"})
        assert response.status_code == 404

    def test_restore_requires_id(self):
        client, _ = _make_client(TOPIC_SPEC, first_row=None)
        response = client.put("/ontology/api/v1/topics/restore", json={})
        assert response.status_code == 400


@pytest.mark.unit
class TestFqnVariantCapability:
    def test_patch_by_name_applies_ops(self):
        row = _topic_row()
        client, _ = _make_client(TOPIC_SPEC, first_row=row)
        response = client.patch(
            "/ontology/api/v1/topics/name/pg.prod.events",
            json=[{"op": "add", "path": "/description", "value": "订单主题"}],
        )
        assert response.status_code == 200
        assert response.json()["description"] == "订单主题"

    def test_patch_by_name_missing_returns_404(self):
        client, _ = _make_client(TOPIC_SPEC, first_row=None)
        response = client.patch(
            "/ontology/api/v1/topics/name/missing.topic",
            json=[{"op": "add", "path": "/description", "value": "x"}],
        )
        assert response.status_code == 404

    def test_delete_by_name_soft_deletes(self):
        row = _topic_row()
        client, _ = _make_client(TOPIC_SPEC, first_row=row)
        response = client.delete("/ontology/api/v1/topics/name/pg.prod.events")
        assert response.status_code == 200
        assert response.json()["deleted"] is True
        assert row.deleted is True


@pytest.mark.unit
class TestCustomPropertyPatchValidation:
    """C10 余项 B3 写校验接线：PATCH 顶层键命中定义按型校验，未命中自由放行"""

    @staticmethod
    def _definition(**overrides):
        from ontology.models.collaboration import OmCustomProperty

        defaults = dict(
            entity_type="topic",
            name="tier",
            property_type="int",
            config={},
            tenant_id="tenant-1",
        )
        defaults.update(overrides)
        definition = OmCustomProperty(**defaults)
        definition.id = "prop-1"
        return definition

    def test_patch_hitting_definition_with_wrong_type_returns_400(self):
        row = _topic_row()
        client, _ = _make_client(
            TOPIC_SPEC, first_row=row, scalars_all=[self._definition()]
        )
        response = client.patch(
            "/ontology/api/v1/topics/name/pg.prod.events",
            json=[{"op": "add", "path": "/tier", "value": "high"}],
        )
        assert response.status_code == 400

    def test_patch_hitting_definition_with_valid_value_applies(self, monkeypatch):
        # 单结果 mock 会话下，屏蔽资产族服务引用富化（定义行非资产会撞断言）
        monkeypatch.setattr(factory_module, "asset_service_fqn", lambda entity: None)
        row = _topic_row(payload={"parent": "svc", "tier": 1})
        client, _ = _make_client(
            TOPIC_SPEC, first_row=row, scalars_all=[self._definition()]
        )
        response = client.patch(
            "/ontology/api/v1/topics/name/pg.prod.events",
            json=[{"op": "replace", "path": "/tier", "value": 3}],
        )
        assert response.status_code == 200
        assert response.json()["tier"] == 3

    def test_patch_unmatched_key_free_pass(self):
        row = _topic_row()
        client, _ = _make_client(TOPIC_SPEC, first_row=row)
        response = client.patch(
            "/ontology/api/v1/topics/name/pg.prod.events",
            json=[{"op": "add", "path": "/freeKey", "value": "anything"}],
        )
        assert response.status_code == 200

    def test_patch_remove_op_not_value_validated(self, monkeypatch):
        monkeypatch.setattr(factory_module, "asset_service_fqn", lambda entity: None)
        row = _topic_row(payload={"parent": "svc", "tier": 1})
        client, _ = _make_client(
            TOPIC_SPEC, first_row=row, scalars_all=[self._definition()]
        )
        response = client.patch(
            "/ontology/api/v1/topics/name/pg.prod.events",
            json=[{"op": "remove", "path": "/tier"}],
        )
        assert response.status_code == 200


@pytest.mark.unit
class TestBulkCapability:
    def test_bulk_upsert_creates_all(self):
        client, _ = _make_client(TOPIC_SPEC, first_row=None)
        response = client.put(
            "/ontology/api/v1/topics/bulk",
            json=[
                {"name": "a", "parent": "svc"},
                {"name": "b", "parent": "svc"},
            ],
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "success"
        assert body["numberOfRowsProcessed"] == 2
        assert body["numberOfRowsPassed"] == 2
        assert body["numberOfRowsFailed"] == 0
        assert [r["message"] for r in body["successRequest"]] == [
            "Entity updated: a",
            "Entity updated: b",
        ]
        assert body["failedRequest"] == []

    def test_bulk_response_matches_vendored_bulk_operation_result(self):
        """bulk 响应须可被 vendored BulkOperationResult（extra=forbid）解析。

        既往返回 {"data": [...]}，实体已写入但 vendored sink 解析即
        ValidationError——sink 报失败（2026-11-09 采集 flush 全灭形态）。
        """
        from metadata.generated.schema.type.bulkOperationResult import BulkOperationResult

        from metadata_ingestion.vendor_bootstrap import ensure_vendor_on_path

        ensure_vendor_on_path()
        client, _ = _make_client(TOPIC_SPEC, first_row=None)
        response = client.put(
            "/ontology/api/v1/topics/bulk",
            json=[{"name": "a", "parent": "svc"}],
        )
        assert response.status_code == 200
        parsed = BulkOperationResult(**response.json())
        assert parsed.status.value == "success"
        assert parsed.numberOfRowsFailed.root == 0


@pytest.mark.unit
class TestCsvCapability:
    def _stub(self, monkeypatch, import_csv: AsyncMock) -> None:
        stub = MagicMock()
        stub.import_csv = import_csv
        stub.export = AsyncMock(return_value="name,fqn\n")
        stub.documentation = MagicMock(return_value="name,parent\n")
        monkeypatch.setitem(CAPABILITY_PROVIDERS, "csv", stub)

    def test_import_dry_run_passes_flag(self, monkeypatch):
        import_csv = AsyncMock(return_value={"dryRun": True, "total": 2, "errors": []})
        self._stub(monkeypatch, import_csv)
        client, _ = _make_client(TOPIC_SPEC, first_row=None)
        response = client.put(
            "/ontology/api/v1/topics/name/pg.prod.events/import",
            json={"csv": "name,fqn\n", "dryRun": True},
        )
        assert response.status_code == 200
        assert response.json()["dryRun"] is True
        assert import_csv.await_args.kwargs["dry_run"] is True

    def test_import_failure_rolls_back_atomically(self, monkeypatch):
        import_csv = AsyncMock(
            side_effect=CsvImportError(errors=[{"row": 2, "error": "名称缺失"}])
        )
        self._stub(monkeypatch, import_csv)
        client, session = _make_client(TOPIC_SPEC, first_row=None)
        response = client.put(
            "/ontology/api/v1/topics/name/pg.prod.events/import",
            json={"csv": "name,fqn\nbad"},
        )
        assert response.status_code == 400
        assert response.json()["errors"] == [{"row": 2, "error": "名称缺失"}]
        session.rollback.assert_awaited_once()

    def test_csv_async_variants_and_docs_registered(self):
        routes = TestCapabilityRouteInventory._route_methods(GLOSSARY_SPEC)
        assert ("GET", "/name/{fqn:path}/exportAsync") in routes
        assert ("PUT", "/name/{fqn:path}/importAsync") in routes
        assert ("GET", "/documentation/csv") in routes

    def test_non_csv_spec_lacks_async_and_docs(self):
        routes = TestCapabilityRouteInventory._route_methods(QUERY_SPEC)
        assert ("GET", "/name/{fqn:path}/exportAsync") not in routes
        assert ("PUT", "/name/{fqn:path}/importAsync") not in routes
        assert ("GET", "/documentation/csv") not in routes

    def test_import_async_delegates_to_sync_semantics(self, monkeypatch):
        import_csv = AsyncMock(
            return_value={"dryRun": False, "created": 1, "updated": 0, "errors": []}
        )
        self._stub(monkeypatch, import_csv)
        client, _ = _make_client(TOPIC_SPEC, first_row=None)
        response = client.put(
            "/ontology/api/v1/topics/name/pg.prod.events/importAsync",
            json={"csv": "name,parent\n"},
        )
        assert response.status_code == 200
        assert import_csv.await_count == 1
        assert import_csv.await_args.kwargs["dry_run"] is False

    def test_export_async_delegates_to_sync_export(self, monkeypatch):
        self._stub(monkeypatch, AsyncMock())
        client, _ = _make_client(TOPIC_SPEC, first_row=None)
        response = client.get("/ontology/api/v1/topics/name/pg.prod.events/exportAsync")
        assert response.status_code == 200
        assert response.text == "name,fqn\n"

    def test_docs_csv_returns_template(self):
        client, _ = _make_client(GLOSSARY_SPEC, first_row=None)
        response = client.get("/ontology/api/v1/glossaries/documentation/csv")
        assert response.status_code == 200
        assert response.text.splitlines()[0].startswith("name,")


@pytest.mark.unit
class TestSocialCapability:
    def test_vote_requires_user_identity(self):
        client, _ = _make_client(TOPIC_SPEC, first_row=_topic_row())
        TenantContext.clear()
        response = client.put("/ontology/api/v1/topics/entity-1/vote", json={"upDown": "up"})
        assert response.status_code == 400

    def test_follower_requires_user_id(self):
        client, _ = _make_client(TOPIC_SPEC, first_row=_topic_row())
        response = client.put("/ontology/api/v1/topics/entity-1/followers", json={})
        assert response.status_code == 400


@pytest.mark.unit
class TestHardDeleteParam:
    """DELETE /{id}?hardDelete=true 请求内同步真删（vendor ometa 返回即生效），默认仍软删"""

    @staticmethod
    def _stub_cascade(monkeypatch) -> AsyncMock:
        cascade = AsyncMock(return_value=0)
        monkeypatch.setattr(
            "ontology.services.entity.entity_hard_delete_service._hard_delete_children",
            cascade,
        )
        return cascade

    def test_hard_delete_removes_row_synchronously(self, monkeypatch):
        cascade = self._stub_cascade(monkeypatch)
        row = _topic_row()
        client, session = _make_client(TOPIC_SPEC, first_row=row)
        response = client.delete("/ontology/api/v1/topics/entity-1?hardDelete=true")
        assert response.status_code == 200
        session.delete.assert_awaited_once_with(row)
        assert row.deleted is False
        cascade.assert_not_awaited()

    def test_hard_delete_recursive_cascades_children(self, monkeypatch):
        cascade = self._stub_cascade(monkeypatch)
        row = _topic_row()
        client, session = _make_client(TOPIC_SPEC, first_row=row)
        response = client.delete(
            "/ontology/api/v1/topics/entity-1?hardDelete=true&recursive=true"
        )
        assert response.status_code == 200
        session.delete.assert_awaited_once_with(row)
        cascade.assert_awaited_once()

    def test_hard_delete_requires_async_delete_capability(self):
        client, _ = _make_client(QUERY_SPEC, first_row=None)
        response = client.delete("/ontology/api/v1/queries/entity-1?hardDelete=true")
        assert response.status_code == 400
