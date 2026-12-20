"""血缘服务与端点单元测试（P3 任务 4.1）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
import ontology.entities  # noqa: F401  填充实体注册表
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from ontology.controllers.lineage.lineage_controller import router as lineage_router
from ontology.models.asset import TableEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.lineage import lineage_service as ls
from ontology.services.lineage.lineage_service import lineage_service


def _table(fqn: str, table_id: str | None = None) -> TableEntity:
    entity = TableEntity(name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = table_id or f"tbl-{fqn}"
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def entity_index(monkeypatch):
    pipeline_stub = type(
        "PipelineStub",
        (),
        {
            "id": "pipe-1",
            "name": "nightly_sync",
            "fully_qualified_name": "pipe.nightly_sync",
            "version": Decimal("0.1"),
            "deleted": False,
            "payload": {},
        },
    )()
    index: dict[str, object] = {
        "pg.crm.orders": _table("pg.crm.orders", "tbl-orders"),
        "pg.crm.customers": _table("pg.crm.customers", "tbl-customers"),
        "pipe.nightly_sync": pipeline_stub,
    }

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        for entity in index.values():
            if getattr(entity, "id", None) == entity_id:
                return entity
        return None

    monkeypatch.setattr(ls.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(ls.EntityRepository, "get_by_id", fake_get_by_id)
    return index


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestAddLineageEdge:
    async def test_add_table_level_edge(self, entity_index):
        session = _session()
        edge = await lineage_service.add_edge(
            session,
            from_collection="tables",
            from_ref="pg.crm.customers",
            to_collection="tables",
            to_ref="pg.crm.orders",
            description="外键关联",
        )
        assert edge.relation == "lineage"
        assert edge.from_id == "tbl-customers"
        assert edge.to_id == "tbl-orders"
        assert edge.edge_json["description"] == "外键关联"

    async def test_add_column_level_edge(self, entity_index):
        session = _session()
        edge = await lineage_service.add_edge(
            session,
            from_collection="tables",
            from_ref="tbl-customers",
            to_collection="tables",
            to_ref="tbl-orders",
            columns=[{"fromColumn": "id", "toColumn": "customer_id"}],
        )
        assert edge.edge_json["columnsLineage"] == [
            {"fromColumns": ["id"], "toColumn": "customer_id"}
        ]
        assert edge.edge_json["source"] == "Manual"

    async def test_missing_entity_rejected(self, entity_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await lineage_service.add_edge(
                session,
                from_collection="tables",
                from_ref="pg.crm.orders",
                to_collection="tables",
                to_ref="pg.crm.ghost",
            )

    async def test_self_loop_rejected(self, entity_index):
        session = _session()
        with pytest.raises(EntityConflictError):
            await lineage_service.add_edge(
                session,
                from_collection="tables",
                from_ref="pg.crm.orders",
                to_collection="tables",
                to_ref="tbl-orders",  # 同一实体（FQN 与 id 混用解析）
            )

    async def test_invalid_source_rejected(self, entity_index):
        from ontology.common.exceptions import EntityValidationError

        session = _session()
        with pytest.raises(EntityValidationError):
            await lineage_service.add_edge(
                session,
                from_collection="tables",
                from_ref="pg.crm.customers",
                to_collection="tables",
                to_ref="pg.crm.orders",
                source="NotALineageSource",
            )

    async def test_lineage_details_passthrough(self, entity_index):
        """sqlQuery/columnsLineage/pipeline/source 直通 LineageDetails"""
        session = _session()
        edge = await lineage_service.add_edge(
            session,
            from_collection="tables",
            from_ref="pg.crm.customers",
            to_collection="tables",
            to_ref="pg.crm.orders",
            sql_query="INSERT INTO pg.crm.orders SELECT * FROM pg.crm.customers",
            columns_lineage=[{"fromColumns": ["id"], "toColumn": "customer_id"}],
            pipeline={"fullyQualifiedName": "pipe.nightly_sync"},
            source="PipelineLineage",
        )
        assert edge.edge_json["sqlQuery"].startswith("INSERT INTO")
        assert edge.edge_json["columnsLineage"][0]["toColumn"] == "customer_id"
        assert edge.edge_json["pipeline"]["fullyQualifiedName"] == "pipe.nightly_sync"
        assert edge.edge_json["pipeline"]["type"] == "pipeline"
        assert edge.edge_json["source"] == "PipelineLineage"
        assert "createdAt" in edge.edge_json

    async def test_update_merges_and_keeps_unstated_fields(self, entity_index):
        """更新合并语义：未传字段保留原值，updatedAt 刷新"""
        existing = EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json={
                "description": "旧描述",
                "source": "PipelineLineage",
                "columnsLineage": [{"fromColumns": ["id"], "toColumn": "customer_id"}],
                "createdAt": 1700000000000,
            },
            tenant_id="t1",
        )
        session = _session()
        result = MagicMock()
        result.scalars.return_value.first.return_value = existing
        session.execute.return_value = result

        edge = await lineage_service.add_edge(
            session,
            from_collection="tables",
            from_ref="pg.crm.customers",
            to_collection="tables",
            to_ref="pg.crm.orders",
            description="新描述",
        )
        assert edge.edge_json["description"] == "新描述"
        assert edge.edge_json["source"] == "PipelineLineage"  # 未传则保留
        assert edge.edge_json["columnsLineage"][0]["toColumn"] == "customer_id"
        assert edge.edge_json["createdAt"] == 1700000000000
        assert "updatedAt" in edge.edge_json

    async def test_add_edge_with_fk_constraint_stored(self, entity_index):
        session = _session()
        annotation = {
            "constraintColumns": ["pg.crm.orders.customer_id"],
            "referredColumns": ["pg.crm.customers.id"],
            "derivedAt": 1700000000000,
            "derivedBy": "user-1",
        }
        edge = await lineage_service.add_edge(
            session,
            from_collection="table",
            from_ref="pg.crm.customers",
            to_collection="table",
            to_ref="pg.crm.orders",
            description="外键引用派生血缘",
            source="Manual",
            fk_constraint=annotation,
        )
        assert edge.edge_json["fkConstraint"] == annotation
        assert edge.edge_json["source"] == "Manual"

    async def test_merge_refreshes_fk_constraint_and_preserves_when_absent(self, entity_index):
        """FK 标注合并语义：重确认刷新标注；普通更新不携带时保留原标注"""
        existing = EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json={"source": "Manual", "fkConstraint": {"derivedAt": 1}},
            tenant_id="t1",
        )
        session = _session()
        result = MagicMock()
        result.scalars.return_value.first.return_value = existing
        session.execute.return_value = result

        refreshed = {
            "constraintColumns": ["pg.crm.orders.customer_id"],
            "referredColumns": ["pg.crm.customers.id"],
            "derivedAt": 1700000001000,
        }
        edge = await lineage_service.add_edge(
            session,
            from_collection="table",
            from_ref="pg.crm.customers",
            to_collection="table",
            to_ref="pg.crm.orders",
            fk_constraint=refreshed,
        )
        assert edge.edge_json["fkConstraint"] == refreshed

        plain = await lineage_service.add_edge(
            session,
            from_collection="table",
            from_ref="pg.crm.customers",
            to_collection="table",
            to_ref="pg.crm.orders",
            description="普通更新",
        )
        assert plain.edge_json["fkConstraint"] == refreshed


@pytest.mark.unit
class TestNormalizeEdgeDetails:
    def test_legacy_columns_normalized(self):
        details = ls.normalize_edge_details(
            {"columns": [{"fromColumn": "a", "toColumn": "b"}]}
        )
        assert details["columnsLineage"] == [{"fromColumns": ["a"], "toColumn": "b"}]
        assert "columns" not in details
        assert details["source"] == "Manual"

    def test_new_shape_preferred(self):
        details = ls.normalize_edge_details(
            {
                "columns": [{"fromColumn": "old", "toColumn": "old"}],
                "columnsLineage": [{"fromColumns": ["a"], "toColumn": "b"}],
                "source": "OpenLineage",
            }
        )
        assert details["columnsLineage"] == [{"fromColumns": ["a"], "toColumn": "b"}]
        assert details["source"] == "OpenLineage"

    def test_audit_keys_pass_through(self):
        details = ls.normalize_edge_details(
            {
                "description": "d",
                "createdAt": 1700000000000,
                "createdBy": "user-1",
                "updatedAt": 1700000001000,
                "updatedBy": "user-2",
                "assetEdges": 3,
            }
        )
        assert details["createdAt"] == 1700000000000
        assert details["createdBy"] == "user-1"
        assert details["updatedAt"] == 1700000001000
        assert details["updatedBy"] == "user-2"
        assert details["assetEdges"] == 3

    def test_fk_constraint_pass_through(self):
        details = ls.normalize_edge_details(
            {
                "source": "Manual",
                "fkConstraint": {
                    "constraintColumns": ["pg.crm.orders.customer_id"],
                    "referredColumns": ["pg.crm.customers.id"],
                    "derivedAt": 1700000000000,
                },
            }
        )
        assert details["fkConstraint"]["referredColumns"] == ["pg.crm.customers.id"]

        assert "fkConstraint" not in ls.normalize_edge_details({"source": "Manual"})


@pytest.mark.unit
class TestEdgeDetailsPatch:
    """边细节读取与 PATCH 编辑（C3 任务 2.x）"""

    def _existing_edge(self, edge_json=None) -> EntityRelationEdge:
        return EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json=edge_json if edge_json is not None else {"source": "Manual"},
            tenant_id="t1",
        )

    def _edge_session(self, edge) -> AsyncMock:
        session = AsyncMock()
        session.add = MagicMock()
        session.info = {}
        result = MagicMock()
        result.scalars.return_value.first.return_value = edge
        session.execute.return_value = result
        return session

    async def test_get_edge_details_by_ids(self, entity_index):
        edge = self._existing_edge({"description": "d", "source": "PipelineLineage"})
        details = await lineage_service.get_edge_details_by_ids(
            self._edge_session(edge), from_id="tbl-customers", to_id="tbl-orders"
        )
        assert details["description"] == "d"
        assert details["source"] == "PipelineLineage"

    async def test_get_edge_details_missing_raises_404(self, entity_index):
        with pytest.raises(EntityNotFoundError):
            await lineage_service.get_edge_details_by_ids(
                self._edge_session(None), from_id="a", to_id="b"
            )

    async def test_patch_replace_description_and_audit_refresh(self, entity_index):
        edge = self._existing_edge({"description": "旧", "createdAt": 1700000000000})
        details = await lineage_service.patch_edge_details(
            self._edge_session(edge),
            from_collection="tables",
            from_ref="pg.crm.customers",
            to_collection="tables",
            to_ref="pg.crm.orders",
            operations=[{"op": "replace", "path": "/description", "value": "新"}],
        )
        assert details["description"] == "新"
        assert edge.edge_json["createdAt"] == 1700000000000
        assert "updatedAt" in edge.edge_json

    async def test_patch_remove_field(self, entity_index):
        edge = self._existing_edge({"sqlQuery": "SELECT 1", "source": "QueryLineage"})
        details = await lineage_service.patch_edge_details(
            self._edge_session(edge),
            from_collection="tables",
            from_ref="tbl-customers",
            to_collection="tables",
            to_ref="tbl-orders",
            operations=[{"op": "remove", "path": "/sqlQuery"}],
        )
        assert "sqlQuery" not in details
        assert "sqlQuery" not in edge.edge_json
        assert details["source"] == "QueryLineage"

    async def test_patch_fk_constraint_roundtrip(self, entity_index):
        """fkConstraint 入 PATCH 白名单：可 add/replace/remove 全回路"""
        annotation = {
            "constraintColumns": ["pg.crm.orders.customer_id"],
            "referredColumns": ["pg.crm.customers.id"],
            "derivedAt": 1700000000000,
        }
        edge = self._existing_edge({"source": "Manual"})
        session = self._edge_session(edge)
        details = await lineage_service.patch_edge_details(
            session,
            from_collection="tables",
            from_ref="tbl-customers",
            to_collection="tables",
            to_ref="tbl-orders",
            operations=[{"op": "add", "path": "/fkConstraint", "value": annotation}],
        )
        assert details["fkConstraint"] == annotation
        assert edge.edge_json["fkConstraint"] == annotation

        details = await lineage_service.patch_edge_details(
            session,
            from_collection="tables",
            from_ref="tbl-customers",
            to_collection="tables",
            to_ref="tbl-orders",
            operations=[{"op": "remove", "path": "/fkConstraint"}],
        )
        assert "fkConstraint" not in details
        assert "fkConstraint" not in edge.edge_json

    async def test_patch_test_op_and_unsupported_op(self, entity_index):
        edge = self._existing_edge({"description": "d"})
        session = self._edge_session(edge)
        details = await lineage_service.patch_edge_details(
            session,
            from_collection="tables",
            from_ref="tbl-customers",
            to_collection="tables",
            to_ref="tbl-orders",
            operations=[
                {"op": "test", "path": "/description", "value": "d"},
                {"op": "replace", "path": "/description", "value": "e"},
            ],
        )
        assert details["description"] == "e"
        from ontology.common.json_patch import JsonPatchError

        with pytest.raises(JsonPatchError):
            await lineage_service.patch_edge_details(
                session,
                from_collection="tables",
                from_ref="tbl-customers",
                to_collection="tables",
                to_ref="tbl-orders",
                operations=[{"op": "copy", "from": "/description", "path": "/alias"}],
            )

    async def test_patch_add_columns_filters_invalid(self, entity_index):
        """列归属校验：两端 payload.columns 非空时严格过滤无效映射项"""
        entity_index["pg.crm.customers"].payload = {"columns": [{"name": "id"}]}
        entity_index["pg.crm.orders"].payload = {
            "columns": [{"name": "customer_id"}, {"name": "amount"}]
        }
        edge = self._existing_edge({})
        details = await lineage_service.patch_edge_details(
            self._edge_session(edge),
            from_collection="tables",
            from_ref="pg.crm.customers",
            to_collection="tables",
            to_ref="pg.crm.orders",
            operations=[
                {
                    "op": "add",
                    "path": "/columnsLineage",
                    "value": [
                        {"fromColumns": ["id"], "toColumn": "customer_id"},
                        {"fromColumns": ["id"], "toColumn": "ghost"},
                        {"fromColumns": ["ghost"], "toColumn": "amount"},
                        {"fromColumns": [], "toColumn": "amount"},
                    ],
                }
            ],
        )
        assert details["columnsLineage"] == [{"fromColumns": ["id"], "toColumn": "customer_id"}]

    async def test_patch_columns_skipped_without_column_info(self, entity_index):
        """两端实体无列信息（payload.columns 缺失）时跳过校验，不做过滤"""
        edge = self._existing_edge({})
        details = await lineage_service.patch_edge_details(
            self._edge_session(edge),
            from_collection="tables",
            from_ref="pg.crm.customers",
            to_collection="tables",
            to_ref="pg.crm.orders",
            operations=[
                {
                    "op": "add",
                    "path": "/columnsLineage",
                    "value": [{"fromColumns": ["任意列"], "toColumn": "任意列"}],
                }
            ],
        )
        assert details["columnsLineage"] == [{"fromColumns": ["任意列"], "toColumn": "任意列"}]

    async def test_patch_pipeline_invalid_rejected_400(self, entity_index):
        from ontology.common.exceptions import EntityValidationError

        edge = self._existing_edge({})
        with pytest.raises(EntityValidationError):
            await lineage_service.patch_edge_details(
                self._edge_session(edge),
                from_collection="tables",
                from_ref="tbl-customers",
                to_collection="tables",
                to_ref="tbl-orders",
                operations=[
                    {"op": "add", "path": "/pipeline", "value": {"fullyQualifiedName": "pipe.ghost"}}
                ],
            )

    async def test_patch_pipeline_valid_canonicalized(self, entity_index):
        edge = self._existing_edge({})
        details = await lineage_service.patch_edge_details(
            self._edge_session(edge),
            from_collection="tables",
            from_ref="tbl-customers",
            to_collection="tables",
            to_ref="tbl-orders",
            operations=[
                {"op": "add", "path": "/pipeline", "value": {"fullyQualifiedName": "pipe.nightly_sync"}}
            ],
        )
        assert details["pipeline"] == {
            "id": "pipe-1",
            "type": "pipeline",
            "name": "nightly_sync",
            "fullyQualifiedName": "pipe.nightly_sync",
        }

    async def test_patch_invalid_source_rejected_400(self, entity_index):
        from ontology.common.exceptions import EntityValidationError

        edge = self._existing_edge({})
        with pytest.raises(EntityValidationError):
            await lineage_service.patch_edge_details(
                self._edge_session(edge),
                from_collection="tables",
                from_ref="tbl-customers",
                to_collection="tables",
                to_ref="tbl-orders",
                operations=[{"op": "replace", "path": "/source", "value": "Bogus"}],
            )

    async def test_patch_missing_edge_404(self, entity_index):
        with pytest.raises(EntityNotFoundError):
            await lineage_service.patch_edge_details(
                self._edge_session(None),
                from_collection="tables",
                from_ref="pg.crm.customers",
                to_collection="tables",
                to_ref="pg.crm.orders",
                operations=[{"op": "replace", "path": "/description", "value": "x"}],
            )


@pytest.mark.unit
class TestEdgeDetailEndpoints:
    def _edge_client(self, edge):
        session = AsyncMock()
        session.add = MagicMock()
        session.info = {}
        result = MagicMock()
        result.scalars.return_value.first.return_value = edge
        session.execute.return_value = result
        app = FastAPI()
        app.include_router(lineage_router, prefix="/ontology/api/v1")
        app.dependency_overrides[get_db_session] = lambda: session
        return TestClient(app)

    def test_get_lineage_edge_by_id(self, entity_index):
        edge = EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json={"description": "d", "sqlQuery": "SELECT 1"},
            tenant_id="t1",
        )
        client = self._edge_client(edge)
        response = client.get("/ontology/api/v1/lineage/getLineageEdge/tbl-customers/tbl-orders")
        assert response.status_code == 200
        body = response.json()
        assert body["edge"]["description"] == "d"
        assert body["edge"]["sqlQuery"] == "SELECT 1"
        assert body["edge"]["source"] == "Manual"

    def test_get_lineage_edge_missing_404(self, entity_index):
        client = self._edge_client(None)
        response = client.get("/ontology/api/v1/lineage/getLineageEdge/a/b")
        assert response.status_code == 404

    def test_get_lineage_edge_by_name(self, entity_index):
        edge = EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json={"description": "外键"},
            tenant_id="t1",
        )
        client = self._edge_client(edge)
        response = client.get(
            "/ontology/api/v1/lineage/getLineageEdge/tables/name/pg.crm.customers/tables/name/pg.crm.orders"
        )
        assert response.status_code == 200
        assert response.json()["edge"]["description"] == "外键"

    def test_patch_endpoint_unsupported_op_400(self, entity_index):
        edge = EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json={"description": "d"},
            tenant_id="t1",
        )
        client = self._edge_client(edge)
        response = client.patch(
            "/ontology/api/v1/lineage/tables/tbl-customers/tables/tbl-orders",
            json=[{"op": "copy", "from": "/description", "path": "/alias"}],
        )
        assert response.status_code == 400

    def test_patch_endpoint_by_name(self, entity_index):
        edge = EntityRelationEdge(
            from_id="tbl-customers",
            to_id="tbl-orders",
            from_entity="table",
            to_entity="table",
            relation=ls.LINEAGE_RELATION,
            edge_json={"description": "旧", "source": "Manual"},
            tenant_id="t1",
        )
        client = self._edge_client(edge)
        response = client.patch(
            "/ontology/api/v1/lineage/tables/name/pg.crm.customers/tables/name/pg.crm.orders",
            json=[{"op": "replace", "path": "/description", "value": "新"}],
        )
        assert response.status_code == 200
        assert response.json()["edge"]["description"] == "新"
        assert "updatedAt" in edge.edge_json


@pytest.mark.unit
class TestHydrateAndSourceCleanup:
    """hydrate 批量详情与按来源清理（C3 任务 5.x）"""

    async def test_hydrate_mixed_types(self, entity_index):
        session = _session()
        result = await lineage_service.hydrate_entities(
            session,
            entities=[
                {"type": "table", "id": "tbl-orders"},
                {"type": "table", "id": "tbl-customers"},
                {"type": "pipeline", "id": "pipe-1"},
            ],
        )
        assert set(result["entitiesByType"]) == {"table", "pipeline"}
        assert len(result["entitiesByType"]["table"]) == 2
        assert result["droppedCount"] == 0
        first = result["entitiesByType"]["table"][0]
        assert first["fullyQualifiedName"].startswith("pg.crm.")
        assert "fullyQualifiedName" in first

    async def test_hydrate_drops_missing_and_unknown_type(self, entity_index):
        session = _session()
        result = await lineage_service.hydrate_entities(
            session,
            entities=[
                {"type": "table", "id": "tbl-orders"},
                {"type": "table", "id": "tbl-ghost"},
                {"type": "unknownType", "id": "x"},
            ],
        )
        assert result["droppedCount"] == 2
        assert len(result["entitiesByType"]["table"]) == 1
        assert "unknownType" not in result["entitiesByType"]

    async def test_hydrate_limit_400(self, entity_index):
        from ontology.common.exceptions import EntityValidationError

        with pytest.raises(EntityValidationError):
            await lineage_service.hydrate_entities(
                _session(),
                entities=[{"type": "table", "id": f"tbl-{i}"} for i in range(201)],
            )

    async def test_hydrate_malformed_entry_400(self, entity_index):
        from ontology.common.exceptions import EntityValidationError

        with pytest.raises(EntityValidationError):
            await lineage_service.hydrate_entities(
                _session(), entities=[{"type": "table"}]
            )

    async def test_remove_by_source_invalid_source_400(self, entity_index):
        from ontology.common.exceptions import EntityValidationError

        with pytest.raises(EntityValidationError):
            await lineage_service.remove_edges_by_source(
                _session(), collection="tables", ref="pg.crm.orders",
                lineage_source="Bogus",
            )

    async def test_remove_by_source_entity_404(self, entity_index):
        with pytest.raises(EntityNotFoundError):
            await lineage_service.remove_edges_by_source(
                _session(), collection="tables", ref="pg.crm.ghost",
                lineage_source="Manual",
            )

    async def test_remove_by_source_executes_delete(self, entity_index):
        session = _session()
        result = MagicMock()
        result.rowcount = 2
        session.execute.return_value = result
        count = await lineage_service.remove_edges_by_source(
            session, collection="tables", ref="pg.crm.orders",
            lineage_source="PipelineLineage", pipeline_fqn="pipe.nightly_sync",
        )
        assert count == 2

    def test_hydrate_endpoint(self, entity_index):
        client = TestLineageEndpoints()._client(_session())
        response = client.post(
            "/ontology/api/v1/lineage/hydrate",
            json={"entities": [{"type": "table", "id": "tbl-orders"}]},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["droppedCount"] == 0
        assert body["entitiesByType"]["table"][0]["id"] == "tbl-orders"

    def test_hydrate_endpoint_bad_body_400(self, entity_index):
        client = TestLineageEndpoints()._client(_session())
        response = client.post("/ontology/api/v1/lineage/hydrate", json={})
        assert response.status_code == 400

    def test_remove_by_source_endpoint_constant_200(self, entity_index):
        session = _session()
        result = MagicMock()
        result.rowcount = 0
        session.execute.return_value = result
        client = TestLineageEndpoints()._client(session)
        response = client.delete(
            "/ontology/api/v1/lineage/tables/tbl-orders/type/OpenLineage"
        )
        assert response.status_code == 200
        assert response.content == b""


@pytest.mark.unit
class TestLineageEndpoints:
    def _client(self, session):
        app = FastAPI()
        app.include_router(lineage_router, prefix="/ontology/api/v1")
        app.dependency_overrides[get_db_session] = lambda: session
        return TestClient(app)

    def test_put_lineage_returns_edge(self, entity_index):
        client = self._client(_session())
        response = client.put(
            "/ontology/api/v1/lineage",
            json={
                "from": {"collection": "tables", "fqn": "pg.crm.customers"},
                "to": {"collection": "tables", "fqn": "pg.crm.orders"},
                "description": "外键关联",
                "columns": [{"fromColumn": "id", "toColumn": "customer_id"}],
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["fromId"] == "tbl-customers"
        assert body["edgeJson"]["columnsLineage"][0]["toColumn"] == "customer_id"
        assert body["edgeJson"]["source"] == "Manual"

    def test_put_lineage_missing_body_fields(self):
        client = self._client(_session())
        response = client.put("/ontology/api/v1/lineage", json={"from": {"collection": "tables"}})
        assert response.status_code == 400

    def test_put_lineage_missing_entity_404(self, entity_index):
        client = self._client(_session())
        response = client.put(
            "/ontology/api/v1/lineage",
            json={
                "from": {"collection": "tables", "fqn": "pg.crm.ghost"},
                "to": {"collection": "tables", "fqn": "pg.crm.orders"},
            },
        )
        assert response.status_code == 404

    def test_delete_lineage(self, entity_index):
        session = _session()
        client = self._client(session)
        response = client.delete(
            "/ontology/api/v1/lineage/tables/pg.crm.customers/tables/pg.crm.orders"
        )
        assert response.status_code == 200
        assert response.json()["deleted"] is True
        session.execute.assert_called()
