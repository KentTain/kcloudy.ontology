"""agent 工具面服务单元测试（E2.1：薄编排层的投影与参数钳制）

检索 limit 钳制、实体详情投影、术语关联对端名称批量回填、血缘深度钳制、
质量概览 testCaseResultSummary 聚合。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import GLOSSARY_TERM_SPEC
from ontology.models.quality import TestCaseEntity
from ontology.services.agent_tools import agent_tool_service


def _session(rows=None) -> AsyncMock:
    """mock 会话；rows 提供时把 execute 结果链装配为同步 MagicMock"""
    session = AsyncMock()
    session.info = {}
    if rows is not None:
        result = MagicMock()
        result.scalars.return_value.all.return_value = rows
        session.execute = AsyncMock(return_value=result)
    return session


def _entity(**overrides):
    base = dict(
        id="e1",
        name="orders",
        fully_qualified_name="pg.crm.public.orders",
        version=1.0,
        deleted=False,
        payload={"description": "订单表", "owner": {"id": "u1"}},
    )
    base.update(overrides)
    return SimpleNamespace(**base)


async def test_search_metadata_forwards_filter_and_clamps_limit():
    """entityType 过滤透传；limit 钳制 [1,20]"""
    with patch.object(
        agent_tool_service, "search_service"
    ) as search_svc:
        search_svc.search = AsyncMock(
            return_value={"total": 1, "data": [{"name": "orders"}]}
        )
        await agent_tool_service.search_metadata(
            _session(), q="订单", entity_type="table", limit=99
        )
        await agent_tool_service.search_metadata(
            _session(), q="订单", limit=0
        )

    first, second = search_svc.search.call_args_list
    assert first.args[2] == {"entityType": "table"}
    assert first.kwargs["limit"] == 20
    assert second.args[2] is None
    assert second.kwargs["limit"] == 1


async def test_get_entity_detail_projects_om_dict():
    """实体详情 → entity_to_om_dict 投影（保留 payload 业务键）"""
    with patch.object(agent_tool_service, "EntityRepository") as repo_cls:
        repo_cls.return_value.get_by_fqn = AsyncMock(return_value=_entity())
        result = await agent_tool_service.get_entity_detail(
            _session(), collection="tables", fqn="pg.crm.public.orders"
        )
    assert result["fullyQualifiedName"] == "pg.crm.public.orders"
    assert result["description"] == "订单表"
    assert result["owner"] == {"id": "u1"}


async def test_get_entity_detail_not_found_raises():
    """实体不存在 → EntityNotFoundError（控制器映射 404）"""
    with patch.object(agent_tool_service, "EntityRepository") as repo_cls:
        repo_cls.return_value.get_by_fqn = AsyncMock(return_value=None)
        with pytest.raises(EntityNotFoundError):
            await agent_tool_service.get_entity_detail(
                _session(), collection="tables", fqn="missing"
            )


async def test_get_term_detail_enriches_related_counterparts():
    """术语详情：关联术语对端名称/FQN 批量回填（单次 in 查询）"""
    term = _entity(
        id="t1",
        name="客户主数据",
        fully_qualified_name="biz.客户主数据",
        payload={"description": "客户黄金记录"},
    )
    counterpart = _entity(
        id="t2", name="客户", fully_qualified_name="biz.客户"
    )
    session = _session(rows=[counterpart])
    with patch.object(agent_tool_service, "EntityRepository") as repo_cls, \
            patch.object(agent_tool_service, "term_relation_service") as rel_svc:
        repo_cls.return_value.get_by_fqn = AsyncMock(return_value=term)
        repo_cls.return_value.model = GLOSSARY_TERM_SPEC.model
        rel_svc.list_relations = AsyncMock(
            return_value=[
                {"termId": "t2", "relationType": "synonymOf"},
                {"termId": "t3", "relationType": "hypernymOf"},
            ]
        )
        result = await agent_tool_service.get_term_detail(
            session, fqn="biz.客户主数据"
        )
    related = result["relatedTerms"]
    assert related[0]["termName"] == "客户"  # t2 命中回填
    assert related[0]["termFqn"] == "biz.客户"
    assert related[1]["termName"] is None  # t3 无行（软删）不崩
    assert session.execute.await_count == 1  # 对端批量单查询


async def test_get_lineage_graph_clamps_depth():
    """血缘：深度钳制 [1,5]，参数原样转发"""
    with patch.object(agent_tool_service, "lineage_service") as lineage_svc:
        lineage_svc.get_lineage = AsyncMock(
            return_value={"nodes": [], "edges": [], "truncated": True}
        )
        result = await agent_tool_service.get_lineage_graph(
            _session(), collection="tables", ref="a.b", direction="upstream",
            depth=99,
        )
    assert result["truncated"] is True
    kwargs = lineage_svc.get_lineage.call_args.kwargs
    assert kwargs["depth"] == 5
    assert kwargs["direction"] == "upstream"


def _case(name: str, fqn: str, status: str | None) -> TestCaseEntity:
    payload = {
        "entityLink": "<#E::table::pg.crm.public.orders>",
    }
    if status:
        payload["testCaseResultSummary"] = {"status": status, "timestamp": "2026-10-01T00:00:00"}
    return TestCaseEntity(
        id=f"id-{name}", name=name, fully_qualified_name=fqn,
        version=0.1, payload=payload, tenant_id="tenant-1",
    )


async def test_get_entity_quality_aggregates_status_summary():
    """质量概览：entityLink 匹配用例 + testCaseResultSummary 聚合计数"""
    session = _session(rows=[
        _case("not_null", "pg.crm.public.orders.not_null", "Success"),
        _case("unique", "pg.crm.public.orders.unique", "Failed"),
        _case("fresh", "pg.crm.public.orders.fresh", None),
    ])
    result = await agent_tool_service.get_entity_quality(
        session, entity_type="table", fqn="pg.crm.public.orders"
    )
    assert result["testCaseCount"] == 3
    assert result["statusSummary"] == {"Success": 1, "Failed": 1, "NotRun": 1}
    not_run = next(
        c for c in result["testCases"] if c["name"] == "fresh"
    )
    assert not_run["latestStatus"] == "NotRun"
    assert not_run["latestTimestamp"] is None


# ---------- 指标资产工具件（appliedTo 消费面） ----------


def _patch_metric_lookup(monkeypatch, metric=None):
    from ontology.services.entity import entity_repository as repo_module

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return metric if (metric is not None and "." in fqn) else None

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        return metric

    monkeypatch.setattr(repo_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(repo_module.EntityRepository, "get_by_id", fake_get_by_id)


async def test_get_metric_assets_delegates_list_assets(monkeypatch):
    """指标资产清单：FQN 命中 + 过滤参数透传 + limit 钳制"""
    from ontology.services.metric.metric_asset_service import metric_asset_service

    metric = SimpleNamespace(
        id="m1", fully_qualified_name="gmv", payload={"displayName": "GMV"}
    )
    _patch_metric_lookup(monkeypatch, metric)
    items = [
        {
            "asset": {"id": "a1", "type": "table", "fullyQualifiedName": "pg.public.orders"},
            "direction": "upstream",
            "affectsHealth": True,
        }
    ]
    with patch.object(
        metric_asset_service, "list_assets", AsyncMock(return_value=(items, 1))
    ) as mock_list:
        result = await agent_tool_service.get_metric_assets(
            _session(), ref="gmv", direction="upstream", entity_type="table", limit=99
        )
    assert result["metric"]["fullyQualifiedName"] == "gmv"
    assert result["total"] == 1
    assert result["assets"][0]["direction"] == "upstream"
    _, kwargs = mock_list.call_args
    assert kwargs["direction"] == "upstream"
    assert kwargs["entity_type"] == "table"
    assert kwargs["limit"] == 20


async def test_get_metric_assets_unknown_metric_raises(monkeypatch):
    _patch_metric_lookup(monkeypatch, metric=None)
    with pytest.raises(EntityNotFoundError):
        await agent_tool_service.get_metric_assets(_session(), ref="ghost")


async def test_get_asset_metrics_projects_reverse_lookup(monkeypatch):
    from ontology.services.metric.metric_asset_service import metric_asset_service

    data = [{"id": "m1", "type": "metric", "fullyQualifiedName": "gmv", "displayName": "GMV"}]
    with patch.object(
        metric_asset_service,
        "list_metrics_for_asset",
        AsyncMock(return_value={"data": data}),
    ) as mock_reverse:
        result = await agent_tool_service.get_asset_metrics(
            _session(), collection="tables", ref="pg.public.orders"
        )
    assert result["metricCount"] == 1
    assert result["metrics"][0]["fullyQualifiedName"] == "gmv"
    args, _ = mock_reverse.call_args
    assert args[1:] == ("tables", "pg.public.orders")


async def test_get_metric_health_digests_rollup(monkeypatch):
    """健康度摘要：rollup 精简投影（score/latestRunTime 条件保留，tests 裁剪）"""
    from ontology.services.metric.metric_observability_service import (
        metric_observability_service,
    )

    metric = SimpleNamespace(
        id="m1", fully_qualified_name="gmv", payload={"displayName": "GMV"}
    )
    _patch_metric_lookup(monkeypatch, metric)
    rollup = {
        "metric": {"id": "m1", "type": "metric", "fullyQualifiedName": "gmv"},
        "health": "Degraded",
        "reasonCode": "Degraded",
        "score": 50.0,
        "latestRunTime": 1700000000000,
        "statusCounts": {"passed": 1, "failed": 1, "terminal": 2},
        "sourceCoverage": {"upstreamTables": 1, "testedTables": 1},
        "dimensions": [{"dimension": "Completeness", "failed": 1}],
        "incidents": [
            {
                "id": "i1",
                "testCase": {"fullyQualifiedName": "ts.gmv.rowCount"},
                "asset": {"fullyQualifiedName": "pg.public.orders"},
                "status": "New",
                "severity": None,
            }
        ],
        "tests": [{"testCase": {}}],  # 应被裁剪
        "linkedAssets": [{"asset": {}}],  # 应被裁剪
        "upstreamAssetCount": 1,
        "evaluatedAssetCount": 1,
    }
    with patch.object(
        metric_observability_service, "build", AsyncMock(return_value=rollup)
    ):
        result = await agent_tool_service.get_metric_health(_session(), ref="gmv")
    assert result["health"] == "Degraded"
    assert result["score"] == 50.0
    assert result["incidents"][0] == {
        "id": "i1",
        "testCase": "ts.gmv.rowCount",
        "asset": "pg.public.orders",
        "status": "New",
    }
    assert "tests" not in result
    assert "linkedAssets" not in result
