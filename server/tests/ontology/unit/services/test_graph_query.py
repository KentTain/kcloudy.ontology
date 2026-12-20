"""图查询单元测试（P3 任务 4.6：AGE 成功/回退/类型过滤/路径/子图）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
import ontology.entities  # noqa: F401
from ontology.controllers.graph.graph_controller import router as graph_router
from ontology.models.glossary import GlossaryTermEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.graph import graph_query_service as gqs
from ontology.services.graph.graph_query_service import graph_query_service


def _node(entity_id: str, name: str) -> GlossaryTermEntity:
    entity = GlossaryTermEntity(
        name=name, fully_qualified_name=f"crm.{name}", tenant_id="t1", payload={}
    )
    entity.id = entity_id
    entity.version = Decimal("0.1")
    return entity


NODES = {"n1": _node("n1", "orders"), "n2": _node("n2", "customers"), "n3": _node("n3", "vip")}
EDGES = [
    EntityRelationEdge(from_id="n2", to_id="n1", from_entity="glossaryTerm",
                       to_entity="glossaryTerm", relation="lineage", edge_json={}, tenant_id="t1"),
    EntityRelationEdge(from_id="n2", to_id="n3", from_entity="glossaryTerm",
                       to_entity="glossaryTerm", relation="tagOf", edge_json={}, tenant_id="t1"),
]


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def repos_stub(monkeypatch):
    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        return NODES.get(entity_id)

    monkeypatch.setattr(gqs.EntityRepository, "get_by_id", fake_get_by_id)


def _row_result(rows):
    result = MagicMock()
    result.all.return_value = rows
    return result


def _scalars_result(rows):
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    return result


def _session(execute_results=None, age_rows=None, age_raises=False):
    session = AsyncMock()
    session.info = {}
    queue = list(execute_results or [])

    async def fake_execute(query, params=None):
        if age_raises and "cypher" in str(query):
            raise RuntimeError("AGE 不可用")
        if age_rows is not None and "cypher" in str(query):
            return _row_result(age_rows)
        if queue:
            return queue.pop(0)
        return _scalars_result(EDGES)

    session.execute = fake_execute
    return session


@pytest.mark.unit
class TestNeighbors:
    async def test_age_success(self, repos_stub):
        session = _session(
            age_rows=[('"n2"', '"customers"', '"crm.customers"', "false")]
        )
        result = await graph_query_service.neighbors(session, "n1")
        assert result["source"] == "age"
        assert result["nodes"][0]["fullyQualifiedName"] == "crm.customers"
        assert result["nodes"][0]["deleted"] is False

    async def test_age_failure_falls_back(self, repos_stub):
        session = _session(age_raises=True)
        result = await graph_query_service.neighbors(session, "n2")
        assert result["source"] == "fallback"
        names = {node["name"] for node in result["nodes"]}
        assert names == {"orders", "vip"}

    async def test_type_filter_on_fallback(self, repos_stub):
        session = _session(age_raises=True)
        result = await graph_query_service.neighbors(
            session, "n2", entity_type_filter="tag"
        )
        # 边类型为 glossaryTerm，tag 过滤后为空
        assert result["nodes"] == []


@pytest.mark.unit
class TestPaths:
    async def test_bfs_finds_path(self, repos_stub):
        session = _session()
        result = await graph_query_service.paths(session, "n3", "n1", max_hops=3)
        assert result["paths"], "应找到 n3->n2->n1 路径"
        first = result["paths"][0]["nodeIds"]
        assert first[0] == "n3" and first[-1] == "n1"
        ids = {node["id"] for node in result["nodes"]}
        assert {"n3", "n2", "n1"} <= ids

    async def test_no_path(self, repos_stub):
        session = _session()
        result = await graph_query_service.paths(session, "n3", "ghost", max_hops=3)
        assert result["paths"] == []
        assert result["nodes"] == []


@pytest.mark.unit
class TestSubgraph:
    async def test_depth_one_induced_subgraph(self, repos_stub):
        session = _session()
        result = await graph_query_service.subgraph(session, "n2", depth=1)
        ids = {node["id"] for node in result["nodes"]}
        assert ids == {"n2", "n1", "n3"}
        assert len(result["edges"]) == 2

    async def test_depth_reaches_two_hops(self, repos_stub):
        session = _session()
        result = await graph_query_service.subgraph(session, "n3", depth=2)
        ids = {node["id"] for node in result["nodes"]}
        assert ids == {"n3", "n2", "n1"}


@pytest.mark.unit
class TestGraphEndpoints:
    def _client(self, session):
        app = FastAPI()
        app.include_router(graph_router, prefix="/ontology/api/v1")
        app.dependency_overrides[get_db_session] = lambda: session
        return TestClient(app)

    def test_neighbors_endpoint(self, repos_stub):
        client = self._client(_session(age_raises=True))
        response = client.get("/ontology/api/v1/graph/neighbors/n2?type=tag")
        assert response.status_code == 200
        body = response.json()
        assert body["source"] == "fallback"

    def test_paths_endpoint(self, repos_stub):
        client = self._client(_session())
        response = client.get("/ontology/api/v1/graph/paths?from=n3&to=n1")
        assert response.status_code == 200
        assert response.json()["paths"]

    def test_subgraph_endpoint(self, repos_stub):
        client = self._client(_session())
        response = client.get("/ontology/api/v1/graph/subgraph/n2?depth=1")
        assert response.status_code == 200
        assert len(response.json()["nodes"]) == 3
