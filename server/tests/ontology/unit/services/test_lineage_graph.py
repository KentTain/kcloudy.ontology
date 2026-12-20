"""血缘图查询单元测试（P3 任务 4.2：编排/方向/截断/软删过滤）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
import ontology.entities  # noqa: F401
from ontology.common.exceptions import EntityNotFoundError
from ontology.models.asset import TableEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.lineage import lineage_service as ls
from ontology.services.lineage.lineage_service import lineage_service


def _table(fqn: str, table_id: str, deleted=False) -> TableEntity:
    entity = TableEntity(name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = table_id
    entity.version = Decimal("0.1")
    entity.deleted = deleted
    return entity


def _edge(from_id: str, to_id: str, columns=None) -> EntityRelationEdge:
    edge_json = {}
    if columns:
        edge_json["columns"] = columns
    return EntityRelationEdge(
        from_id=from_id,
        to_id=to_id,
        from_entity="table",
        to_entity="table",
        relation="lineage",
        edge_json=edge_json,
        tenant_id="t1",
    )


NODES = {
    "tbl-orders": _table("pg.crm.orders", "tbl-orders"),
    "tbl-customers": _table("pg.crm.customers", "tbl-customers"),
    "tbl-raw": _table("pg.crm.raw", "tbl-raw", deleted=True),
}
EDGES = [
    _edge("tbl-customers", "tbl-orders", columns=[{"fromColumn": "id", "toColumn": "customer_id"}]),
    _edge("tbl-raw", "tbl-customers"),
]


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def stubbed(monkeypatch):
    walk_calls: list[str] = []

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return NODES.get(f"tbl-{fqn.rsplit('.', 1)[-1]}")

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        return NODES.get(entity_id)

    async def fake_walk(session, seed_id, direction, max_depth):
        walk_calls.append(direction)
        # 下游：orders <- customers <- raw；上游：无
        if direction == "downstream":
            return {seed_id: 0, "tbl-customers": 1, "tbl-raw": 2}
        return {seed_id: 0}

    async def fake_edges(session, entity_id):
        return EDGES

    monkeypatch.setattr(ls.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(ls.EntityRepository, "get_by_id", fake_get_by_id)
    monkeypatch.setattr(lineage_service, "_walk", fake_walk)
    monkeypatch.setattr(lineage_service, "direct_edges", fake_edges)

    # get_lineage 中的边集合查询走 session.execute
    return walk_calls


def _session():
    session = AsyncMock()
    session.info = {}
    edge_result = MagicMock()
    edge_result.scalars.return_value.all.return_value = EDGES
    session.execute.return_value = edge_result
    return session


@pytest.mark.unit
class TestGetLineage:
    async def test_downstream_multi_level_with_column_detail(self, stubbed):
        result = await lineage_service.get_lineage(
            _session(), collection="tables", ref="pg.crm.orders",
            direction="downstream", depth=3,
        )
        fqns = [node["fullyQualifiedName"] for node in result["nodes"]]
        assert "pg.crm.orders" in fqns
        assert "pg.crm.customers" in fqns
        # 列级细节随边返回（归一化为 columnsLineage 形状）
        column_edges = [e for e in result["edges"] if e["edgeJson"].get("columnsLineage")]
        assert column_edges[0]["edgeJson"]["columnsLineage"][0]["toColumn"] == "customer_id"
        assert result["truncated"] is False

    async def test_depth_over_limit_truncated_flag(self, stubbed):
        result = await lineage_service.get_lineage(
            _session(), collection="tables", ref="pg.crm.orders", direction="downstream", depth=99
        )
        assert result["truncated"] is True
        assert result["maxDepth"] == 5

    async def test_deleted_nodes_hidden_by_default(self, stubbed):
        result = await lineage_service.get_lineage(
            _session(), collection="tables", ref="pg.crm.orders", direction="downstream", depth=3
        )
        fqns = [node["fullyQualifiedName"] for node in result["nodes"]]
        assert "pg.crm.raw" not in fqns
        assert all(node["deleted"] is False for node in result["nodes"])

    async def test_deleted_nodes_included_when_requested(self, stubbed):
        result = await lineage_service.get_lineage(
            _session(), collection="tables", ref="pg.crm.orders",
            direction="downstream", depth=3, include_deleted=True,
        )
        fqns = [node["fullyQualifiedName"] for node in result["nodes"]]
        assert "pg.crm.raw" in fqns
        raw_node = next(n for n in result["nodes"] if n["fullyQualifiedName"] == "pg.crm.raw")
        assert raw_node["deleted"] is True

    async def test_both_direction_walks_twice(self, stubbed):
        await lineage_service.get_lineage(
            _session(), collection="tables", ref="pg.crm.orders", direction="both", depth=3
        )
        assert sorted(stubbed) == ["downstream", "upstream"]

    async def test_unknown_direction_rejected(self, stubbed):
        with pytest.raises(EntityNotFoundError):
            await lineage_service.get_lineage(
                _session(), collection="tables", ref="pg.crm.orders", direction="sideways"
            )


def _result_mock(rows):
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    return result


def _pipeline_edge(edge_json=None) -> EntityRelationEdge:
    return EntityRelationEdge(
        from_id="tbl-a",
        to_id="tbl-b",
        from_entity="table",
        to_entity="table",
        relation="lineage",
        edge_json=edge_json
        or {
            "pipeline": {"id": "pipe-1", "type": "pipeline", "fullyQualifiedName": "pipe.nightly"},
            "source": "PipelineLineage",
        },
        tenant_id="t1",
    )


@pytest.mark.unit
class TestPlatformLineage:
    """平台血缘：管道驱动边一跳总览（C3 任务 3.1/3.4）"""

    def _entity_map(self):
        a = _table("pg.svc.a", "tbl-a")
        b = _table("pg.svc.b", "tbl-b")
        return {"tbl-a": (a, "table"), "tbl-b": (b, "table")}, a, b

    async def test_map_keyed_shape(self, monkeypatch):
        entities, _, _ = self._entity_map()
        monkeypatch.setattr(lineage_service, "_load_entity_map", AsyncMock(return_value=entities))
        session = AsyncMock()
        session.info = {}
        session.execute.return_value = _result_mock([_pipeline_edge()])
        result = await lineage_service.get_platform_lineage(session, view="all")
        assert set(result["nodes"]) == {"pg.svc.a", "pg.svc.b"}
        assert all(node["nodeDepth"] == 0 for node in result["nodes"].values())
        (doc_id,) = result["upstreamEdges"]
        assert doc_id == "tbl-a--->tbl-b"
        edge_value = result["upstreamEdges"][doc_id]
        assert edge_value["pipeline"]["fullyQualifiedName"] == "pipe.nightly"
        assert edge_value["source"] == "PipelineLineage"
        assert edge_value["fromEntity"]["fullyQualifiedName"] == "pg.svc.a"

    async def test_domain_view_requires_both_domains(self, monkeypatch):
        entities, a, b = self._entity_map()
        a.payload = {"domain": {"fullyQualifiedName": "Sales"}}
        monkeypatch.setattr(lineage_service, "_load_entity_map", AsyncMock(return_value=entities))
        session = AsyncMock()
        session.info = {}
        session.execute.return_value = _result_mock([_pipeline_edge()])
        result = await lineage_service.get_platform_lineage(session, view="domain")
        assert result["upstreamEdges"] == {}

        c = _table("pg.svc.c", "tbl-c")
        c.payload = {"domain": {"fullyQualifiedName": "Sales"}}
        d = _table("pg.svc.d", "tbl-d")
        d.payload = {"domain": {"fullyQualifiedName": "Sales"}}
        edge = _pipeline_edge()
        edge.from_id, edge.to_id = "tbl-c", "tbl-d"
        session.execute.return_value = _result_mock([edge])
        monkeypatch.setattr(
            lineage_service,
            "_load_entity_map",
            AsyncMock(return_value={"tbl-c": (c, "table"), "tbl-d": (d, "table")}),
        )
        result = await lineage_service.get_platform_lineage(session, view="domain")
        assert len(result["upstreamEdges"]) == 1

    async def test_data_product_view_port_intersection(self, monkeypatch):
        entities, _, _ = self._entity_map()
        monkeypatch.setattr(lineage_service, "_load_entity_map", AsyncMock(return_value=entities))
        session = AsyncMock()
        session.info = {}
        # 第一次 execute：管道边查询；第二次：portOf 端口实体集合（仅含 tbl-a）
        session.execute = AsyncMock(side_effect=[_result_mock([_pipeline_edge()]), _result_mock(["tbl-a"])])
        result = await lineage_service.get_platform_lineage(session, view="dataProduct")
        assert result["upstreamEdges"] == {}
        assert result["nodes"] == {}

    async def test_deleted_endpoint_edge_dropped(self, monkeypatch):
        entities, _, _ = self._entity_map()
        entities["tbl-b"][0].deleted = True
        monkeypatch.setattr(lineage_service, "_load_entity_map", AsyncMock(return_value=entities))
        session = AsyncMock()
        session.info = {}
        session.execute.return_value = _result_mock([_pipeline_edge()])
        result = await lineage_service.get_platform_lineage(session, view="all")
        assert result["upstreamEdges"] == {}
        # include_deleted=True 时保留
        result = await lineage_service.get_platform_lineage(session, view="all", include_deleted=True)
        assert len(result["upstreamEdges"]) == 1

    async def test_invalid_view_rejected(self):
        from ontology.common.exceptions import EntityValidationError

        session = AsyncMock()
        session.info = {}
        with pytest.raises(EntityValidationError):
            await lineage_service.get_platform_lineage(session, view="bogus")

    async def test_no_pipeline_edges_empty_map(self):
        session = AsyncMock()
        session.info = {}
        session.execute.return_value = _result_mock([])
        result = await lineage_service.get_platform_lineage(session, view="all")
        assert result == {"nodes": {}, "upstreamEdges": {}}


@pytest.mark.unit
class TestDataQualityLineage:
    """数据质量血缘：失败判定与传播子图（C3 任务 3.2/3.4）"""

    @staticmethod
    def _node(table_id: str, fqn: str) -> dict:
        return {
            "id": table_id,
            "entityType": "table",
            "name": fqn.rsplit(".", 1)[-1],
            "fullyQualifiedName": fqn,
            "deleted": False,
            "level": 0,
        }

    def _stubbed(self, monkeypatch, edges):
        nodes = [
            self._node("tbl-t0", "pg.t0"),
            self._node("tbl-t1", "pg.t1"),
            self._node("tbl-t2", "pg.t2"),
        ]

        async def fake_resolve(session, collection, ref):
            return _table("pg.t0", "tbl-t0")

        walk_depths: list[int] = []

        async def fake_walk(session, seed_id, direction, max_depth):
            walk_depths.append(max_depth)
            return {"tbl-t0": 0, "tbl-t1": 1, "tbl-t2": 2}

        async def fake_load_nodes(session, reached, type_by_id):
            return [node for node in nodes if node["id"] in reached]

        monkeypatch.setattr(lineage_service, "_resolve", fake_resolve)
        monkeypatch.setattr(lineage_service, "_walk", fake_walk)
        monkeypatch.setattr(lineage_service, "_load_nodes", fake_load_nodes)
        return walk_depths

    def _session(self, edges, case_rows, result_rows):
        session = AsyncMock()
        session.info = {}
        edge_result = MagicMock()
        edge_result.scalars.return_value.all.return_value = edges
        case_result = MagicMock()
        case_result.scalars.return_value.all.return_value = case_rows
        result_result = MagicMock()
        result_result.scalars.return_value.all.return_value = result_rows
        session.execute = AsyncMock(side_effect=[edge_result, case_result, result_result])
        return session

    @staticmethod
    def _case(case_fqn: str, entity_fqn: str):
        from ontology.entities import TEST_CASE_SPEC

        return TEST_CASE_SPEC.model(
            name=case_fqn.rsplit(".", 1)[-1],
            fully_qualified_name=case_fqn,
            payload={"entityLink": f"<#E::table::{entity_fqn}>"},
            tenant_id="t1",
        )

    @staticmethod
    def _result_row(case_fqn: str, status: str):
        from datetime import UTC, datetime

        from ontology.models.quality import OmTestCaseResult

        return OmTestCaseResult(
            case_fqn=case_fqn,
            timestamp=datetime.now(UTC),
            status=status,
        )

    def _chain_edges(self):
        t2_t1 = EntityRelationEdge(
            from_id="tbl-t2", to_id="tbl-t1", from_entity="table", to_entity="table",
            relation="lineage", edge_json={}, tenant_id="t1",
        )
        t1_t0 = EntityRelationEdge(
            from_id="tbl-t1", to_id="tbl-t0", from_entity="table", to_entity="table",
            relation="lineage", edge_json={}, tenant_id="t1",
        )
        return [t2_t1, t1_t0]

    async def test_failed_propagation_subgraph(self, monkeypatch):
        self._stubbed(monkeypatch, self._chain_edges())
        session = self._session(
            self._chain_edges(),
            [self._case("suite.c1", "pg.t1")],
            [self._result_row("suite.c1", "Failed")],
        )
        result = await lineage_service.get_data_quality_lineage(session, fqn="pg.t0")
        node_fqns = {node["fullyQualifiedName"] for node in result["nodes"]}
        assert node_fqns == {"pg.t0", "pg.t1"}
        assert result["nodesWithFailures"] == ["pg.t1"]
        failed_node = next(n for n in result["nodes"] if n["failed"])
        assert failed_node["fullyQualifiedName"] == "pg.t1"
        assert [(e["fromId"], e["toId"]) for e in result["edges"]] == [("tbl-t1", "tbl-t0")]

    async def test_no_failure_empty_subgraph(self, monkeypatch):
        self._stubbed(monkeypatch, self._chain_edges())
        session = self._session(
            self._chain_edges(),
            [self._case("suite.c1", "pg.t1")],
            [self._result_row("suite.c1", "Success")],
        )
        result = await lineage_service.get_data_quality_lineage(session, fqn="pg.t0")
        assert result["nodes"] == []
        assert result["edges"] == []
        assert result["nodesWithFailures"] == []

    async def test_depth_truncated_to_limit(self, monkeypatch):
        walk_depths = self._stubbed(monkeypatch, self._chain_edges())
        session = self._session(self._chain_edges(), [], [])
        await lineage_service.get_data_quality_lineage(session, fqn="pg.t0", upstream_depth=99)
        assert walk_depths == [5]


@pytest.mark.unit
class TestLineageExport:
    """血缘导出：20 列表头/子图行数/层切片（C3 任务 4.1/4.3）"""

    NODE_ROWS = [
        {"id": "tbl-t0", "entityType": "table", "name": "t0", "fullyQualifiedName": "pg.t0", "deleted": False, "level": 0},
        {"id": "tbl-u1", "entityType": "table", "name": "u1", "fullyQualifiedName": "pg.u1", "deleted": False, "level": 1},
        {"id": "tbl-d1", "entityType": "table", "name": "d1", "fullyQualifiedName": "pg.d1", "deleted": False, "level": 1},
    ]

    @staticmethod
    def _chain_edges():
        up = EntityRelationEdge(
            from_id="tbl-u1", to_id="tbl-t0", from_entity="table", to_entity="table",
            relation="lineage", edge_json={}, tenant_id="t1",
        )
        down = EntityRelationEdge(
            from_id="tbl-t0", to_id="tbl-d1", from_entity="table", to_entity="table",
            relation="lineage", edge_json={}, tenant_id="t1",
        )
        return [up, down]

    def _stubbed(self, monkeypatch, edges):
        async def fake_resolve(session, collection, ref):
            return _table("pg.t0", "tbl-t0")

        async def fake_walk(session, seed_id, direction, max_depth):
            if direction == "downstream":
                return {"tbl-t0": 0, "tbl-d1": 1}
            return {"tbl-t0": 0, "tbl-u1": 1}

        async def fake_load_nodes(session, reached, type_by_id):
            return [node for node in self.NODE_ROWS if node["id"] in reached]

        async def fake_entity_map(session, refs):
            return {
                node["id"]: (_table(node["fullyQualifiedName"], node["id"]), "table")
                for node in self.NODE_ROWS
            }

        monkeypatch.setattr(lineage_service, "_resolve", fake_resolve)
        monkeypatch.setattr(lineage_service, "_walk", fake_walk)
        monkeypatch.setattr(lineage_service, "_load_nodes", fake_load_nodes)
        monkeypatch.setattr(lineage_service, "_load_entity_map", fake_entity_map)
        session = AsyncMock()
        session.info = {}
        session.execute.return_value = _result_mock(edges)
        return session

    async def test_header_and_subgraph_rows(self, monkeypatch):
        session = self._stubbed(monkeypatch, self._chain_edges())
        csv_text = await lineage_service.export_csv(
            session, fqn="pg.t0", upstream_depth=1, downstream_depth=1
        )
        lines = csv_text.strip().splitlines()
        assert lines[0].split(",") == list(ls.EXPORT_CSV_HEADERS)
        assert len(lines[0].split(",")) == 20
        assert len(lines) == 3  # 表头 + 上游一条 + 下游一条

    async def test_upstream_only_excludes_downstream(self, monkeypatch):
        session = self._stubbed(monkeypatch, self._chain_edges())
        csv_text = await lineage_service.export_csv(
            session, fqn="pg.t0", upstream_depth=1, downstream_depth=0
        )
        lines = csv_text.strip().splitlines()
        assert len(lines) == 2
        assert lines[1].startswith("pg.u1,")

    async def test_pipeline_columns_backfilled(self, monkeypatch):
        edge = EntityRelationEdge(
            from_id="tbl-t0", to_id="tbl-d1", from_entity="table", to_entity="table",
            relation="lineage",
            edge_json={"pipeline": {"id": "p1", "type": "pipeline",
                                    "name": "nightly", "fullyQualifiedName": "pg.nightly"}},
            tenant_id="t1",
        )
        session = self._stubbed(monkeypatch, [edge])
        csv_text = await lineage_service.export_csv(
            session, fqn="pg.t0", upstream_depth=0, downstream_depth=1
        )
        row = csv_text.strip().splitlines()[1].split(",")
        assert row[12] == "pg.nightly"  # pipelineName
        assert row[13] == "nightly"  # pipelineDisplayName
        assert row[18] == "pg"  # pipelineServiceName

    async def test_layer_slice_upstream_depth_1(self, monkeypatch):
        session = self._stubbed(monkeypatch, self._chain_edges())
        csv_text = await lineage_service.export_csv_layer_slice(
            session, fqn="pg.t0", direction="Upstream", node_depth=1
        )
        lines = csv_text.strip().splitlines()
        assert len(lines) == 2
        assert lines[1].startswith("pg.u1,")

    async def test_layer_slice_from_size_window(self, monkeypatch):
        session = self._stubbed(monkeypatch, self._chain_edges())
        csv_text = await lineage_service.export_csv_layer_slice(
            session, fqn="pg.t0", direction="Downstream", node_depth=0, from_index=1, size=5
        )
        lines = csv_text.strip().splitlines()
        # 根层两条关联边（上游+下游），按端点 FQN 排序后 from=1 截取第二条
        assert len(lines) == 2
        assert lines[1].startswith("pg.u1,")

    async def test_invalid_direction_rejected(self, monkeypatch):
        from ontology.common.exceptions import EntityValidationError

        session = self._stubbed(monkeypatch, [])
        with pytest.raises(EntityValidationError):
            await lineage_service.export_csv_layer_slice(
                session, fqn="pg.t0", direction="Sideways", node_depth=1
            )

    async def test_export_endpoints_csv_equivalence(self, monkeypatch, entity_index=None):
        """export 与 exportAsync 同步等价：同参同 CSV 文本"""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from framework.database.dependencies import get_db_session
        from ontology.controllers.lineage.lineage_controller import router as lineage_router

        session = self._stubbed(monkeypatch, self._chain_edges())
        app = FastAPI()
        app.include_router(lineage_router, prefix="/ontology/api/v1")
        app.dependency_overrides[get_db_session] = lambda: session
        client = TestClient(app)
        params = {"fqn": "pg.t0", "upstreamDepth": 1, "downstreamDepth": 1}
        first = client.get("/ontology/api/v1/lineage/export", params=params)
        second = client.get("/ontology/api/v1/lineage/exportAsync", params=params)
        assert first.status_code == 200
        assert second.status_code == 200
        assert first.headers["content-type"].startswith("text/csv")
        assert first.text == second.text
        assert len(first.text.strip().splitlines()) == 3
