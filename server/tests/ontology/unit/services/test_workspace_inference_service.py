"""RDFS/OWL RL 推理服务单元测试（T21）

owlrl 两档推理真跑（RDFS subClassOf 物化 / OWL_RL disjointWith 一致性
错误捕获）、档位归一与未知档位 400、自定义内容与物化互斥 400、物化上限
（超限 400 / 非法区间 400）、物化写回契约（DROP 推断图 + INSERT nt）、
工作区模式双图合并（主图+本体图）。Fuseki 走注入替身。
"""

import pytest

from ontology.common.exceptions import EntityValidationError
from ontology.services.workspace.inference_service import (
    INFERRED_SUFFIX,
    normalize_level,
    OntologyInferenceService,
)
from ontology.services.workspace.model_service import workspace_graph

RDFS_TTL = (
    "@prefix ex: <http://example.org/> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "ex:Employee rdfs:subClassOf ex:Person .\n"
    "ex:alice a ex:Employee .\n"
)

DISJOINT_TTL = (
    "@prefix ex: <http://example.org/> .\n"
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "ex:Cat owl:disjointWith ex:Dog .\n"
    "ex:rex a ex:Cat , ex:Dog .\n"
)

GRAPH = workspace_graph("tenant-a")
INFERRED_GRAPH = GRAPH + INFERRED_SUFFIX


class StubFuseki:
    def __init__(self, workspace_ttl="", ontology_ttl=""):
        self.raw_queries: list[tuple[str, str]] = []
        self.updates: list[str] = []
        self.deleted_graphs: list[str] = []
        self._workspace_ttl = workspace_ttl
        self._ontology_ttl = ontology_ttl

    async def query_raw(self, sparql: str, accept: str) -> str:
        self.raw_queries.append((sparql, accept))
        return self._ontology_ttl if "/graph/ontology" in sparql else self._workspace_ttl

    async def update(self, sparql: str):
        self.updates.append(sparql)

    async def delete_graph(self, graph_uri: str):
        self.deleted_graphs.append(graph_uri)


def make_service(stub: StubFuseki) -> OntologyInferenceService:
    return OntologyInferenceService(stub)


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
class TestNormalizeLevel:
    def test_defaults_rdfs(self):
        assert normalize_level(None) == "RDFS"
        assert normalize_level("  ") == "RDFS"

    def test_aliases(self):
        assert normalize_level("owl") == "OWL_RL"
        assert normalize_level("OWL2RL") == "OWL_RL"

    def test_unknown_rejected(self):
        with pytest.raises(EntityValidationError, match="不支持的推理档位"):
            normalize_level("N3")


@pytest.mark.unit
@pytest.mark.asyncio
class TestInferenceRun:
    async def test_rdfs_materializes_subclass_type(self, tenant):
        report = await make_service(StubFuseki()).run({"content": RDFS_TTL})
        assert report["source"] == "REQUEST_DATA"
        assert report["inferenceLevel"] == "RDFS"
        assert report["baseTripleCount"] == 2
        assert report["inferredTripleCount"] >= 1
        sample = report["sampleInferredTriples"]
        assert {
            "subject": "http://example.org/alice",
            "predicate": "http://www.w3.org/1999/02/22-rdf-syntax-ns#type",
            "object": "http://example.org/Person",
        } in sample
        assert report["consistency"]["consistent"] is True

    async def test_owl_rl_disjoint_consistency_error(self, tenant):
        report = await make_service(StubFuseki()).run(
            {"content": DISJOINT_TTL, "inferenceLevel": "OWL_RL"}
        )
        assert report["consistency"]["consistent"] is False
        assert report["consistency"]["errors"]
        # 一致性错误行不计入推断三元组
        assert all(
            t["subject"].startswith("http://www.daml.org/") is False
            for t in report["sampleInferredTriples"]
        )

    async def test_content_with_materialize_rejected(self, tenant):
        with pytest.raises(EntityValidationError, match="无法物化写回"):
            await make_service(StubFuseki()).run(
                {"content": RDFS_TTL, "materialize": True}
            )

    async def test_workspace_mode_merges_two_graphs(self, tenant):
        stub = StubFuseki(workspace_ttl=RDFS_TTL)
        report = await make_service(stub).run({})
        assert report["source"] == "APPLICATION_WORKSPACE"
        assert len(stub.raw_queries) == 2
        assert f"GRAPH <{GRAPH}>" in stub.raw_queries[0][0]
        assert "/graph/ontology" in stub.raw_queries[1][0]
        assert stub.raw_queries[0][1] == "text/turtle"

    async def test_materialize_writes_inferred_graph(self, tenant):
        stub = StubFuseki(workspace_ttl=RDFS_TTL)
        report = await make_service(stub).run({"materialize": True})
        assert report["materialized"] is True
        assert report["materializedGraph"] == INFERRED_GRAPH
        assert report["materializedTriples"] == report["inferredTripleCount"]
        assert stub.deleted_graphs == [INFERRED_GRAPH]
        assert len(stub.updates) == 1
        assert f"INSERT DATA {{ GRAPH <{INFERRED_GRAPH}>" in stub.updates[0]

    async def test_materialize_over_limit_rejected(self, tenant):
        stub = StubFuseki(workspace_ttl=RDFS_TTL)
        with pytest.raises(EntityValidationError, match="超过物化上限"):
            await make_service(stub).run({"materialize": True, "maxMaterializedTriples": 1})
        assert not stub.deleted_graphs
        assert not stub.updates

    async def test_materialize_invalid_range_rejected(self, tenant):
        stub = StubFuseki(workspace_ttl=RDFS_TTL)
        for bad in (0, 50001):
            with pytest.raises(EntityValidationError, match="maxMaterializedTriples"):
                await make_service(stub).run({"materialize": True, "maxMaterializedTriples": bad})
        assert not stub.updates

    async def test_bad_syntax_content_rejected(self, tenant):
        with pytest.raises(EntityValidationError, match="不是合法的 TURTLE"):
            await make_service(StubFuseki()).run({"content": "not rdf"})
