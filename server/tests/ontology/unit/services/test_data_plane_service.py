"""数据面服务单元测试（tasks 7.1）：payload 内嵌端点版本递增链路、
joins 增量合并（OM PutJoin 契约）、queryCost 单槽、列搜索分页、
bulk deploy 状态、product ports 幂等。"""

import datetime as _dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.models.asset import TableEntity
from ontology.models.domain import DataProductEntity
from metadata_ingestion.models.ingestion_pipeline import IngestionPipelineEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.entity import data_plane_service as dps
from metadata_ingestion.services.ingestion import ingestion_ops_service as ios
from ontology.services.entity.data_plane_service import data_plane_service


def _entity(model, fqn: str, entity_id: str, payload: dict | None = None):
    entity = model(name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload or {})
    entity.id = entity_id
    entity.version = Decimal("0.1")
    return entity


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    return session


def _repo(entity):
    repository = AsyncMock()
    repository.require_by_id = AsyncMock(return_value=entity)
    repository.update_entity = AsyncMock(return_value=entity)
    repository.spec = MagicMock()
    repository.spec.entity_type = "dataProduct"
    return repository


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestPayloadSections:
    """payload 内嵌写路径统一走 repository.update_entity（版本随写递增）"""

    async def test_set_joins_vendor_shape_incremental_merge_keeps_history(self):
        """vendor TableJoins 写面（usage 管线）：当日增量并入历史，不抹既有日期"""
        today = _dt.date.today()
        yesterday = (today - _dt.timedelta(days=1)).isoformat()
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={
                "columns": [{"name": "id"}],
                "joinsDaily": [
                    {
                        "kind": "column",
                        "columnName": "id",
                        "peerFqn": "svc.db.schema.orders",
                        "dailyCounts": [{"date": yesterday, "count": 2}],
                    }
                ],
            },
        )
        repository = _repo(entity)
        session = _session()

        await data_plane_service.set_joins(
            session,
            repository,
            "t1",
            {
                "startDate": today.isoformat(),
                "columnJoins": [
                    {
                        "columnName": "id",
                        "joinedWith": [
                            {"fullyQualifiedName": "svc.db.schema.orders", "joinCount": 3}
                        ],
                    }
                ],
                "directTableJoins": [],
            },
        )

        payload = repository.update_entity.await_args.kwargs["payload"]
        assert payload["columns"] == [{"name": "id"}]
        assert payload["joinsDaily"] == [
            {
                "kind": "column",
                "columnName": "id",
                "peerFqn": "svc.db.schema.orders",
                "dailyCounts": [{"date": yesterday, "count": 2}, {"date": today.isoformat(), "count": 3}],
            }
        ]
        # 物化读形状：30 天窗口求和（2+3=5），OM TableJoins 同构
        assert payload["joins"] == {
            "startDate": (today - _dt.timedelta(days=30)).isoformat(),
            "dayCount": 30,
            "columnJoins": [
                {
                    "columnName": "id",
                    "joinedWith": [{"fullyQualifiedName": "svc.db.schema.orders", "joinCount": 5}],
                }
            ],
            "directTableJoins": [],
        }

    async def test_set_joins_same_date_replaces_not_accumulates(self):
        today = _dt.date.today()
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={
                "joinsDaily": [
                    {
                        "kind": "table",
                        "columnName": None,
                        "peerFqn": "svc.db.schema.orders",
                        "dailyCounts": [{"date": today.isoformat(), "count": 9}],
                    }
                ]
            },
        )
        repository = _repo(entity)

        await data_plane_service.set_joins(
            session := _session(),
            repository,
            "t1",
            {
                "startDate": today.isoformat(),
                "columnJoins": [],
                "directTableJoins": [
                    {"fullyQualifiedName": "svc.db.schema.orders", "joinCount": 4}
                ],
            },
        )

        payload = repository.update_entity.await_args.kwargs["payload"]
        assert payload["joinsDaily"][0]["dailyCounts"] == [{"date": today.isoformat(), "count": 4}]

    async def test_set_joins_frontend_shape_without_column_is_direct(self):
        """前端 {joins: [...]} 兼容形状：无 columnName 视为表级直连"""
        today = _dt.date.today()
        entity = _entity(TableEntity, "svc.db.schema.tbl", "t1")
        repository = _repo(entity)

        await data_plane_service.set_joins(
            _session(),
            repository,
            "t1",
            {
                "startDate": today.isoformat(),
                "joins": [
                    {
                        "joinedWith": [{"fullyQualifiedName": "svc.db.schema.o2", "joinCount": 1}]
                    }
                ],
            },
        )

        payload = repository.update_entity.await_args.kwargs["payload"]
        assert payload["joinsDaily"][0]["kind"] == "table"
        assert payload["joinsDaily"][0]["peerFqn"] == "svc.db.schema.o2"

    async def test_set_joins_start_date_outside_window_rejected(self):
        stale = (_dt.date.today() - _dt.timedelta(days=31)).isoformat()
        repository = _repo(_entity(TableEntity, "svc.db.schema.tbl", "t1"))
        with pytest.raises(EntityValidationError, match="30 天"):
            await data_plane_service.set_joins(
                _session(),
                repository,
                "t1",
                {
                    "startDate": stale,
                    "columnJoins": [
                        {
                            "columnName": "id",
                            "joinedWith": [
                                {"fullyQualifiedName": "svc.db.schema.orders", "joinCount": 1}
                            ],
                        }
                    ],
                },
            )
        repository.update_entity.assert_not_awaited()

    async def test_set_payload_section(self):
        entity = _entity(TableEntity, "svc.db.schema.tbl", "t1")
        repository = _repo(entity)

        await data_plane_service.set_payload_section(_session(), repository, "t1", "tableProfilerConfig", {"enabled": True})

        repository.update_entity.assert_awaited_once_with(
            session := repository.update_entity.await_args.args[0],
            "t1",
            payload={"tableProfilerConfig": {"enabled": True}},
        )

    async def test_clear_payload_section_removes_key(self):
        entity = _entity(TableEntity, "svc.db.schema.tbl", "t1", payload={"tableProfilerConfig": {"enabled": True}})
        repository = _repo(entity)

        await data_plane_service.clear_payload_section(_session(), repository, "t1", "tableProfilerConfig")

        assert repository.update_entity.await_args.kwargs["payload"] == {}

    async def test_clear_payload_section_missing_raises_404(self):
        entity = _entity(TableEntity, "svc.db.schema.tbl", "t1")
        repository = _repo(entity)

        with pytest.raises(EntityNotFoundError, match="tableProfilerConfig"):
            await data_plane_service.clear_payload_section(_session(), repository, "t1", "tableProfilerConfig")
        repository.update_entity.assert_not_awaited()

    async def test_upsert_custom_metric_replaces_same_name_and_column(self):
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={
                "customMetrics": [
                    {"name": "m1", "columnName": "c1", "metricType": "expression", "expression": "old"},
                    {"name": "m1", "columnName": "c2", "metricType": "expression", "expression": "keep"},
                ]
            },
        )
        repository = _repo(entity)

        await data_plane_service.upsert_custom_metric(
            _session(), repository, "t1", {"name": "m1", "columnName": "c1", "expression": "new"}
        )

        metrics = repository.update_entity.await_args.kwargs["payload"]["customMetrics"]
        assert len(metrics) == 2
        assert {"name": "m1", "columnName": "c1", "expression": "new"} in metrics
        assert {"name": "m1", "columnName": "c2", "metricType": "expression", "expression": "keep"} in metrics

    async def test_upsert_custom_metric_requires_name(self):
        repository = _repo(_entity(TableEntity, "svc.db.schema.tbl", "t1"))
        with pytest.raises(EntityNotFoundError, match="name"):
            await data_plane_service.upsert_custom_metric(_session(), repository, "t1", {"expression": "x"})

    async def test_delete_custom_metric_table_level_keeps_column_level(self):
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={
                "customMetrics": [
                    {"name": "m1", "columnName": None},
                    {"name": "m1", "columnName": "c1"},
                ]
            },
        )
        repository = _repo(entity)

        await data_plane_service.delete_custom_metric(_session(), repository, "t1", "m1")

        metrics = repository.update_entity.await_args.kwargs["payload"]["customMetrics"]
        assert metrics == [{"name": "m1", "columnName": "c1"}]

    async def test_delete_custom_metric_missing_raises_404(self):
        repository = _repo(_entity(TableEntity, "svc.db.schema.tbl", "t1"))
        with pytest.raises(EntityNotFoundError, match="customMetric"):
            await data_plane_service.delete_custom_metric(_session(), repository, "t1", "ghost")


@pytest.mark.unit
class TestSearchColumns:
    def _columns(self) -> list[dict]:
        return [
            {"name": "user_id", "displayName": "用户 ID"},
            {"name": "OrderID", "displayName": None},
            {"name": "amount", "displayName": "订单金额"},
            {"name": "created_at", "displayName": "创建时间"},
            {"name": "order_no", "displayName": "订单号"},
        ]

    def test_keyword_filters_name_and_display_name_case_insensitive(self):
        items, total = data_plane_service.search_columns(self._columns(), "order", limit=10, offset=0)
        assert sorted(c["name"] for c in items) == ["OrderID", "order_no"]
        assert total == 2

    def test_sorted_by_name_with_offset_paging(self):
        # ASCII 排序：大写在前
        items, total = data_plane_service.search_columns(self._columns(), None, limit=2, offset=2)
        assert [c["name"] for c in items] == ["created_at", "order_no"]
        assert total == 5

    def test_offset_beyond_total_returns_empty_with_total(self):
        items, total = data_plane_service.search_columns(self._columns(), None, limit=10, offset=99)
        assert items == []
        assert total == 5


@pytest.mark.unit
class TestBulkDeployStatus:
    async def test_bulk_deploy_isolates_failures(self, monkeypatch):
        ok = _entity(IngestionPipelineEntity, "svc.pipeline.ok", "p-ok", payload={"sourceConfig": {"config": {"type": "postgres"}}})
        repo = AsyncMock()
        repo.get_by_id = AsyncMock(side_effect=lambda session, key, **kw: ok if key in ("p-ok", "ok") else None)
        repo.get_by_fqn = AsyncMock(side_effect=lambda session, key, **kw: ok if key == "svc.pipeline.ok" else None)
        repo.update_entity = AsyncMock(return_value=ok)
        monkeypatch.setattr(ios, "_PIPELINE_REPOSITORY", repo)
        session = _session()

        results = await ios.ingestion_ops_service.bulk_deploy(session, ["ok", "ghost", "svc.pipeline.ok"])

        assert [item["code"] for item in results] == [200, 500, 200]
        assert "Error deploying [ghost]" in results[1]["reason"]
        assert results[0]["reason"] == "deployed"

    async def test_deploy_idempotent_skips_update_when_deployed(self, monkeypatch):
        entity = _entity(IngestionPipelineEntity, "svc.pipeline.ok", "p-ok", payload={"deployed": True})
        repo = AsyncMock()
        repo.get_by_id = AsyncMock(return_value=entity)
        monkeypatch.setattr(ios, "_PIPELINE_REPOSITORY", repo)

        result = await ios.ingestion_ops_service.deploy(_session(), "p-ok")

        assert result["code"] == 200
        repo.update_entity.assert_not_awaited()


class _FakeEdgeService:
    """内存边存储：add_edge 按 relation+from+to 幂等（同 entity_edge_service 语义）"""

    def __init__(self):
        self.edges: dict[tuple[str, str, str], EntityRelationEdge] = {}

    async def add_edge(self, session, *, relation, from_id, from_entity, to_id, to_entity, edge_json=None, tenant_id):
        key = (relation, from_id, to_id)
        if key in self.edges:
            return self.edges[key], False
        edge = EntityRelationEdge(
            from_id=from_id,
            to_id=to_id,
            from_entity=from_entity,
            to_entity=to_entity,
            relation=relation,
            edge_json=edge_json or {},
            tenant_id=tenant_id,
        )
        self.edges[key] = edge
        return edge, True

    async def list_edges(self, session, *, relation, from_id=None, to_id=None, direction=None):
        edges = [e for (rel, _f, _t), e in self.edges.items() if rel == relation]
        if from_id is not None:
            edges = [e for e in edges if e.from_id == from_id]
        if to_id is not None:
            edges = [e for e in edges if e.to_id == to_id]
        if direction is not None:
            edges = [e for e in edges if e.edge_json.get("direction") == direction]
        return edges


@pytest.mark.unit
class TestProductPortsIdempotency:
    def _wiring(self, monkeypatch, targets: dict[str, object]):
        product = _entity(DataProductEntity, "domains.rev.revenue", "dp1")
        repository = _repo(product)
        session = _session()
        edge_service = _FakeEdgeService()
        monkeypatch.setattr(dps, "entity_edge_service", edge_service)

        async def _delete(edge):
            edge_service.edges.pop((edge.relation, edge.from_id, edge.to_id), None)

        session.delete = _delete

        def _repo_factory(spec):
            fake = AsyncMock()
            fake.spec = spec

            async def _require(session, entity_id, **kwargs):
                return targets[entity_id]

            fake.require_by_id = _require
            return fake

        monkeypatch.setattr(dps, "EntityRepository", _repo_factory)
        return product, repository, session, edge_service

    async def test_add_ports_duplicate_ref_stays_single_edge(self, monkeypatch):
        table = _entity(TableEntity, "svc.db.schema.tbl", "t1")
        _product, repository, session, edge_service = self._wiring(monkeypatch, {"t1": table})
        ref = {"id": "t1", "type": "table"}

        await data_plane_service.add_product_ports(session, repository, "dp1", "in", [ref])
        await data_plane_service.add_product_ports(session, repository, "dp1", "in", [ref])

        assert len(edge_service.edges) == 1
        edge = next(iter(edge_service.edges.values()))
        assert edge.edge_json == {"direction": "in"}
        assert edge.from_id == "t1" and edge.to_id == "dp1"

    async def test_add_port_invalid_direction_raises(self, monkeypatch):
        _product, repository, session, _edges = self._wiring(monkeypatch, {})
        with pytest.raises(EntityNotFoundError, match="非法端口方向"):
            await data_plane_service.add_product_ports(session, repository, "dp1", "side", [{"id": "t1", "type": "table"}])

    async def test_add_port_requires_id_and_type(self, monkeypatch):
        _product, repository, session, _edges = self._wiring(monkeypatch, {})
        with pytest.raises(EntityNotFoundError, match="id 与 type"):
            await data_plane_service.add_product_ports(session, repository, "dp1", "in", [{"id": "t1"}])

    async def test_remove_ports_filters_by_direction_and_stays_silent_when_absent(self, monkeypatch):
        t1 = _entity(TableEntity, "svc.db.schema.tbl", "t1")
        t2 = _entity(TableEntity, "svc.db.schema.orders", "t2")
        _product, repository, session, _edges = self._wiring(monkeypatch, {"t1": t1, "t2": t2})
        await data_plane_service.add_product_ports(session, repository, "dp1", "in", [{"id": "t1", "type": "table"}])
        await data_plane_service.add_product_ports(session, repository, "dp1", "out", [{"id": "t2", "type": "table"}])

        # 一次删两个引用：仅方向匹配的 t1 被移除，t2（out）静默跳过
        removed = await data_plane_service.remove_product_ports(
            session, repository, "dp1", "in", [{"id": "t1", "type": "table"}, {"id": "t2", "type": "table"}]
        )
        assert removed == 1

        assert await data_plane_service.list_product_ports(session, repository, "dp1", "out") == [
            {"id": "t2", "type": "table"}
        ]
        assert await data_plane_service.list_product_ports(session, repository, "dp1", "in") == []
        # 再删一次：边不存在返回 0 不报错
        assert await data_plane_service.remove_product_ports(
            session, repository, "dp1", "in", [{"id": "t1", "type": "table"}]
        ) == 0


@pytest.mark.unit
class TestEntityRelationshipHelpers:
    def test_upstream_prefixes_excludes_service(self):
        from ontology.services.entity.entity_relationship_service import _upstream_prefixes

        assert _upstream_prefixes("svc.db.schema.tbl") == [
            ("svc.db.schema", "databaseSchema"),
            ("svc.db", "database"),
        ]
        assert _upstream_prefixes("svc.db.schema") == [("svc.db", "database")]
        assert _upstream_prefixes("svc.db") == []

    async def test_direction_validation_maps_400(self):
        from fastapi import HTTPException

        from ontology.controllers.entity.asset_data_plane_controller import (
            get_entity_relationship_direction,
        )

        with pytest.raises(HTTPException) as exc_info:
            await get_entity_relationship_direction(
                "Bogus", fqn="svc.db.schema.tbl", session=None
            )
        assert exc_info.value.status_code == 400


@pytest.mark.unit
class TestUpdateColumn:
    """列编辑写路径（PUT /columns/name/{fqn}）：按键合并、null 清除、身份禁改、404"""

    async def test_update_column_merges_editable_keys_and_keeps_siblings(self):
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={
                "columns": [
                    {
                        "name": "id",
                        "fullyQualifiedName": "svc.db.schema.tbl.id",
                        "dataType": "INT",
                        "description": "old",
                    },
                    {"name": "enc", "fullyQualifiedName": "svc.db.schema.tbl.enc", "dataType": "VARCHAR"},
                ]
            },
        )
        repository = _repo(entity)

        column = await data_plane_service.update_column(
            _session(),
            repository,
            entity,
            "svc.db.schema.tbl.enc",
            {"displayName": "加密编号", "tags": [{"tagFQN": "PII"}]},
        )

        assert column["displayName"] == "加密编号"
        assert column["dataType"] == "VARCHAR"
        payload = repository.update_entity.await_args.kwargs["payload"]
        assert payload["columns"][0]["description"] == "old"
        # 列标签必须带 labelType/state（vendor Table 模型必填，缺失致采集对账误软删）
        assert payload["columns"][1]["tags"] == [
            {"tagFQN": "PII", "labelType": "Manual", "state": "Confirmed"}
        ]

    async def test_update_column_falls_back_to_bare_name(self):
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={"columns": [{"name": "id", "description": "x"}]},
        )
        repository = _repo(entity)

        column = await data_plane_service.update_column(
            _session(), repository, entity, "id", {"description": "y"}
        )

        assert column["description"] == "y"

    async def test_update_column_matches_tail_name_when_stored_without_fqn(self):
        """平台存储不落列级 FQN（读出才按表 FQN 物化）：前端回传物化 FQN
        须按列名尾段命中裸存储列，否则连接库列编辑恒 404（2026-11-21 实录）"""
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={"columns": [{"name": "enc", "dataType": "VARCHAR"}]},
        )
        repository = _repo(entity)

        column = await data_plane_service.update_column(
            _session(), repository, entity, "svc.db.schema.tbl.enc", {"displayName": "加密编号"}
        )

        assert column["displayName"] == "加密编号"
        payload = repository.update_entity.await_args.kwargs["payload"]
        assert payload["columns"][0]["name"] == "enc"

    async def test_update_column_explicit_null_clears_key(self):
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={"columns": [{"name": "id", "description": "x"}]},
        )
        repository = _repo(entity)

        column = await data_plane_service.update_column(
            _session(), repository, entity, "id", {"description": None}
        )

        assert "description" not in column

    async def test_update_column_ignores_identity_keys(self):
        entity = _entity(
            TableEntity,
            "svc.db.schema.tbl",
            "t1",
            payload={"columns": [{"name": "id", "dataType": "INT"}]},
        )
        repository = _repo(entity)

        await data_plane_service.update_column(
            _session(), repository, entity, "id", {"name": "renamed", "dataType": "TEXT"}
        )

        payload = repository.update_entity.await_args.kwargs["payload"]
        assert payload["columns"][0]["name"] == "id"
        assert payload["columns"][0]["dataType"] == "INT"

    async def test_update_column_missing_raises_not_found(self):
        entity = _entity(TableEntity, "svc.db.schema.tbl", "t1", payload={"columns": []})

        with pytest.raises(EntityNotFoundError):
            await data_plane_service.update_column(
                _session(), _repo(entity), entity, "svc.db.schema.tbl.ghost", {"description": "x"}
            )
