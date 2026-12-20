"""metric 资产挂接单元测试（appliedTo 边族，CR-20261119-01）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.common.json_patch import JsonPatchError
from ontology.models.glossary import GlossaryTermEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.models.metric import MetricEntity
from ontology.services.metric import metric_asset_service as mas_module
from ontology.services.metric import metric_service as ms_module
from ontology.services.metric.metric_asset_service import metric_asset_service
from ontology.services.metric.metric_service import metric_service


def _metric(metric_id: str = "m1", fqn: str = "gmv") -> MetricEntity:
    entity = MetricEntity(
        name=fqn, fully_qualified_name=fqn, tenant_id="t1", payload={}
    )
    entity.id = metric_id
    entity.version = Decimal("0.1")
    return entity


def _asset(fqn: str, asset_id: str, display_name: str | None = None):
    payload = {"displayName": display_name} if display_name else {}
    entity = GlossaryTermEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = asset_id
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def fqn_index(monkeypatch):
    index: dict[str, object] = {}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        for entity in index.values():
            if getattr(entity, "id", None) == entity_id:
                return entity
        return None

    monkeypatch.setattr(mas_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(mas_module.EntityRepository, "get_by_id", fake_get_by_id)
    return index


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    session.execute.return_value = result
    return session


class _SequenceExecute:
    """按调用序返回预置结果的 session.execute 桩"""

    def __init__(self, results):
        self._results = list(results)

    async def __call__(self, *_args, **_kwargs):
        return self._results.pop(0)


def _rows_result(rows):
    result = MagicMock()
    result.all.return_value = rows
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = None
    return result


def _delete_result(rowcount: int):
    result = MagicMock()
    result.rowcount = rowcount
    return result


def _added_edges(session) -> list[EntityRelationEdge]:
    return [
        call.args[0]
        for call in session.add.call_args_list
        if isinstance(call.args[0], EntityRelationEdge)
    ]


@pytest.mark.unit
class TestMetricBulkAssets:
    async def test_bulk_add_writes_applied_to_edges(self, fqn_index):
        fqn_index["gmv"] = _metric()
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")
        fqn_index["wh.refunds"] = _asset("wh.refunds", "a2")
        session = _session()
        session.execute = _SequenceExecute([_rows_result([])])  # 存量边查询

        result = await metric_asset_service.bulk_add_assets(
            session,
            "gmv",
            [
                {"type": "table", "fullyQualifiedName": "wh.orders"},
                {"type": "table", "fullyQualifiedName": "wh.refunds"},
            ],
        )
        edges = _added_edges(session)
        assert len(edges) == 2
        assert edges[0].relation == "appliedTo"
        assert edges[0].from_id == "m1"
        assert edges[0].from_entity == "metric"
        assert edges[0].to_id == "a1"
        assert edges[0].to_entity == "table"
        assert [ref["id"] for ref in result["success"]] == ["a1", "a2"]
        assert result["failed"] == []

    async def test_bulk_add_idempotent_replay(self, fqn_index):
        fqn_index["gmv"] = _metric()
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")
        session = _session()
        session.execute = _SequenceExecute([_rows_result(["a1"])])  # 存量边含 a1

        result = await metric_asset_service.bulk_add_assets(
            session, "gmv", [{"type": "table", "fullyQualifiedName": "wh.orders"}]
        )
        assert _added_edges(session) == []
        assert result["success"] == []

    async def test_bulk_add_missing_asset_atomic_reject(self, fqn_index):
        fqn_index["gmv"] = _metric()
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await metric_asset_service.bulk_add_assets(
                session,
                "gmv",
                [
                    {"type": "table", "fullyQualifiedName": "wh.orders"},
                    {"type": "table", "fullyQualifiedName": "ghost"},
                ],
            )
        assert _added_edges(session) == []

    async def test_bulk_add_empty_assets_is_empty_success(self, fqn_index):
        fqn_index["gmv"] = _metric()
        session = _session()
        result = await metric_asset_service.bulk_add_assets(session, "gmv", [])
        assert result == {"success": [], "failed": []}
        assert _added_edges(session) == []

    async def test_bulk_add_missing_metric_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await metric_asset_service.bulk_add_assets(
                session, "ghost", [{"type": "table", "fullyQualifiedName": "wh.orders"}]
            )

    async def test_bulk_remove_reports_removed_only(self, fqn_index):
        fqn_index["gmv"] = _metric()
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")
        fqn_index["wh.refunds"] = _asset("wh.refunds", "a2")
        session = _session()
        session.execute = _SequenceExecute(
            [_delete_result(1), _delete_result(0)]  # a1 有边、a2 无边
        )
        result = await metric_asset_service.bulk_remove_assets(
            session,
            "gmv",
            [
                {"type": "table", "fullyQualifiedName": "wh.orders"},
                {"type": "table", "fullyQualifiedName": "wh.refunds"},
            ],
        )
        assert [ref["id"] for ref in result["success"]] == ["a1"]


@pytest.mark.unit
class TestMetricListAssets:
    def _list_session(self):
        session = _session()
        return session

    def _full_scan_results(self):
        entities = [
            _asset("wh.orders", "a1", display_name="订单表"),
            _asset("wh.refunds", "a2"),
            _asset("bi.board", "a3"),
            _asset("bi.metric_copy", "a4"),
        ]
        return [
            _rows_result([("table", "a1"), ("table", "a2"), ("dashboard", "a3"), ("dashboard", "a4")]),
            _rows_result(entities),  # table 组解析
            _rows_result(entities),  # dashboard 组解析
            _rows_result(["a1", "a4"]),  # 上游直连：订单表 + 仪表盘
            _rows_result(["a3"]),  # 下游直连：看板消费指标
        ], entities

    async def test_direction_annotation_and_affects_health(self, fqn_index):
        fqn_index["gmv"] = _metric()
        session = self._list_session()
        results, entities = self._full_scan_results()
        session.execute = _SequenceExecute(results)

        items, total = await metric_asset_service.list_assets(session, fqn_index["gmv"])
        assert total == 4
        by_id = {item["asset"]["id"]: item for item in items}
        assert by_id["a1"]["direction"] == "upstream"
        assert by_id["a1"]["affectsHealth"] is True
        assert by_id["a2"]["direction"] == "unrelated"
        assert by_id["a2"]["affectsHealth"] is False
        assert by_id["a3"]["direction"] == "downstream"
        assert by_id["a3"]["affectsHealth"] is False
        # 直连上游但非 Table：影响健康度标记为 False
        assert by_id["a4"]["direction"] == "upstream"
        assert by_id["a4"]["affectsHealth"] is False

    async def test_direction_filter_and_pagination(self, fqn_index):
        fqn_index["gmv"] = _metric()
        session = self._list_session()
        results_a, results_b = self._full_scan_results(), self._full_scan_results()
        session.execute = _SequenceExecute(results_a[0] + results_b[0])

        items, total = await metric_asset_service.list_assets(
            session, fqn_index["gmv"], direction="upstream"
        )
        assert total == 2
        assert [item["asset"]["id"] for item in items] == ["a1", "a4"]

        items, total = await metric_asset_service.list_assets(
            session, fqn_index["gmv"], direction="upstream", offset=1, limit=1
        )
        assert total == 2
        assert [item["asset"]["id"] for item in items] == ["a4"]

    async def test_entity_type_and_q_filters(self, fqn_index):
        fqn_index["gmv"] = _metric()
        session = self._list_session()
        results_a, results_b, results_c = (
            self._full_scan_results(),
            self._full_scan_results(),
            self._full_scan_results(),
        )
        session.execute = _SequenceExecute(results_a[0] + results_b[0] + results_c[0])

        items, total = await metric_asset_service.list_assets(
            session, fqn_index["gmv"], entity_type="dashboard"
        )
        assert total == 2

        items, total = await metric_asset_service.list_assets(
            session, fqn_index["gmv"], q="订单"
        )
        assert total == 1
        assert items[0]["asset"]["id"] == "a1"

        items, total = await metric_asset_service.list_assets(
            session, fqn_index["gmv"], q="WH.ORDERS"
        )
        assert total == 1
        assert items[0]["asset"]["id"] == "a1"

    async def test_soft_deleted_asset_excluded(self, fqn_index):
        fqn_index["gmv"] = _metric()
        session = self._list_session()
        session.execute = _SequenceExecute(
            [
                _rows_result([("table", "a1"), ("table", "a2")]),
                _rows_result([_asset("wh.orders", "a1")]),  # a2 软删缺失
                _rows_result([]),
                _rows_result([]),
            ]
        )
        items, total = await metric_asset_service.list_assets(session, fqn_index["gmv"])
        assert total == 1
        assert items[0]["asset"]["id"] == "a1"

    async def test_invalid_direction_rejected(self, fqn_index):
        fqn_index["gmv"] = _metric()
        session = self._list_session()
        with pytest.raises(EntityValidationError):
            await metric_asset_service.list_assets(
                session, fqn_index["gmv"], direction="sideways"
            )


@pytest.mark.unit
class TestMirrorAndPatchGuard:
    async def test_mirror_none_untouched(self, fqn_index):
        session = _session()
        await metric_asset_service.apply_assets_mirror(session, _metric(), None)
        assert session.execute.await_count == 0
        assert _added_edges(session) == []

    async def test_mirror_replaces_stale_edges(self, fqn_index):
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")
        fqn_index["bi.board"] = _asset("bi.board", "a3")
        metric = _metric()
        session = _session()
        session.execute = _SequenceExecute(
            [_delete_result(1), _rows_result(["a1"])]  # 重删存量 + 补挂前存量
        )
        await metric_asset_service.apply_assets_mirror(
            session,
            metric,
            [
                {"type": "table", "fullyQualifiedName": "wh.orders"},
                {"type": "dashboard", "fullyQualifiedName": "bi.board"},
            ],
        )
        edges = _added_edges(session)
        assert [edge.to_id for edge in edges] == ["a3"]  # 仅缺失的 a3 补挂

    async def test_mirror_empty_list_clears_all(self, fqn_index):
        metric = _metric()
        session = _session()
        session.execute = _SequenceExecute([_delete_result(2), _rows_result([])])
        await metric_asset_service.apply_assets_mirror(session, metric, [])
        edges = _added_edges(session)
        assert edges == []

    async def test_patch_assets_rejected_for_metric(self):
        with pytest.raises(JsonPatchError):
            metric_asset_service.assert_patchable(
                "metric", [{"op": "add", "path": "/assets", "value": []}]
            )
        with pytest.raises(JsonPatchError):
            metric_asset_service.assert_patchable(
                "metric", [{"op": "replace", "path": "/assets/0", "value": {}}]
            )

    async def test_patch_other_paths_and_entities_allowed(self):
        metric_asset_service.assert_patchable(
            "metric", [{"op": "replace", "path": "/displayName", "value": "x"}]
        )
        metric_asset_service.assert_patchable(
            "table", [{"op": "add", "path": "/assets", "value": []}]
        )


@pytest.mark.unit
class TestPayloadAndEnrich:
    async def test_create_metric_strips_assets_and_mounts_edges(self, fqn_index, monkeypatch):
        monkeypatch.setattr(ms_module.custom_unit_service, "require_unit", AsyncMock())
        metric = _metric()
        async def fake_create(session, *, name, payload):
            assert "assets" not in payload
            return metric

        monkeypatch.setattr(metric_service.repository, "create", fake_create)
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")
        session = _session()
        session.execute = _SequenceExecute([_delete_result(0), _rows_result([])])

        created = await metric_service.create_metric(
            session,
            {
                "name": "gmv",
                "displayName": "成交额",
                "assets": [{"type": "table", "fullyQualifiedName": "wh.orders"}],
            },
        )
        assert created is metric
        assert len(_added_edges(session)) == 1

    async def test_update_metric_mirrors_assets(self, fqn_index, monkeypatch):
        metric = _metric()
        captured: dict = {}

        async def fake_update(session, entity_id, *, payload):
            captured["payload"] = payload
            return metric

        async def fake_mirror(session, entity, assets):
            captured["assets"] = assets

        monkeypatch.setattr(metric_service.repository, "update_entity", fake_update)
        monkeypatch.setattr(
            metric_asset_service, "apply_assets_mirror", fake_mirror
        )
        session = _session()
        result = await metric_service.update_metric(
            session,
            {"name": "gmv", "granularity": "daily", "assets": [{"id": "a1", "type": "table"}]},
            metric,
        )
        assert result is metric
        assert captured["payload"]["granularity"] == "daily"
        assert "assets" not in captured["payload"]
        assert captured["assets"] == [{"id": "a1", "type": "table"}]

    async def test_enrich_assets_expands_when_requested(self, fqn_index):
        metric = _metric()
        session = _session()
        session.execute = _SequenceExecute(
            [
                _rows_result([("table", "a1")]),
                _rows_result([_asset("wh.orders", "a1")]),
            ]
        )
        result: dict = {}
        await metric_asset_service.enrich_assets(session, metric, result, {"assets"})
        assert result["assets"][0]["id"] == "a1"
        assert result["assets"][0]["type"] == "table"

    async def test_enrich_assets_skips_without_fields_request(self, fqn_index):
        metric = _metric()
        session = _session()
        result: dict = {}
        await metric_asset_service.enrich_assets(session, metric, result, None)
        await metric_asset_service.enrich_assets(session, metric, result, {"owner"})
        assert session.execute.await_count == 0
        assert result == {}


@pytest.mark.unit
class TestAssetReverseLookup:
    async def test_list_metrics_for_asset_by_fqn(self, fqn_index):
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")
        applied = [_metric("m1", "gmv"), _metric("m2", "dau")]
        session = _session()
        session.execute = _SequenceExecute([_rows_result(applied)])

        result = await metric_asset_service.list_metrics_for_asset(
            session, "table", "wh.orders"
        )
        assert [ref["id"] for ref in result["data"]] == ["m1", "m2"]
        assert result["data"][0]["type"] == "metric"
        assert result["data"][0]["fullyQualifiedName"] == "gmv"

    async def test_list_metrics_for_asset_falls_back_to_id(self, fqn_index):
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")  # FQN "a1" 未命中，按 ID 命中
        session = _session()
        session.execute = _SequenceExecute([_rows_result([])])

        result = await metric_asset_service.list_metrics_for_asset(
            session, "table", "a1"
        )
        assert result == {"data": []}

    async def test_list_metrics_for_asset_accepts_collection_path(self, fqn_index):
        """集合路径形态（tables）与实体类型（table）等价——inner 工具面/hr NL 问数传集合名"""
        fqn_index["wh.orders"] = _asset("wh.orders", "a1")
        applied = [_metric("m1", "gmv")]
        session = _session()
        session.execute = _SequenceExecute([_rows_result(applied)])

        result = await metric_asset_service.list_metrics_for_asset(
            session, "tables", "wh.orders"
        )
        assert [ref["id"] for ref in result["data"]] == ["m1"]

    async def test_list_metrics_for_asset_unknown_collection_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await metric_asset_service.list_metrics_for_asset(
                session, "notACollection", "x"
            )

    async def test_list_metrics_for_asset_missing_asset_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await metric_asset_service.list_metrics_for_asset(
                session, "table", "ghost"
            )
