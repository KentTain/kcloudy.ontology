"""工作区语义查询服务单元测试（T15）

三服务（语义查询/关系路径/证据链）的 SPARQL 构造、BFS 路径语义、
断言/推理分组、引用三级解析、边界校验。Fuseki 走注入替身，不真连。
"""

import pytest

from ontology.common.exceptions import (
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.model_service import RESOURCE_BASE
from ontology.services.workspace.query_service import (
    OntologyExplanationService,
    OntologyRelationshipService,
    OntologySemanticQueryService,
)


class StubFuseki:
    """按 sparql 特征分发 bindings 的查询替身（T15 服务只读不 update）"""

    def __init__(self, responder=None):
        self.queries: list[str] = []
        self._responder = responder

    async def query(self, sparql):
        self.queries.append(sparql)
        rows = self._responder(sparql) if self._responder else []
        return {"results": {"bindings": rows}}

    async def update(self, sparql):  # pragma: no cover - 查询面不触达
        raise AssertionError("query service 不应写图")

    async def put_graph(self, graph_uri, ttl):  # pragma: no cover
        raise AssertionError("query service 不应使用 GSP")

    async def delete_graph(self, graph_uri):  # pragma: no cover
        raise AssertionError("query service 不应使用 GSP")

    async def ping(self):  # pragma: no cover
        return True


def _lit(value):
    return {"type": "literal", "value": value}


def _uri(value):
    return {"type": "uri", "value": value}


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
class TestSemanticQuery:
    GRAPH = "http://kcloudy/ontology/tenant-a/default"

    def test_single_hop_sparql_shape(self):
        service = OntologySemanticQueryService(StubFuseki())
        sparql = service._single_hop_sparql([self.GRAPH], "客户", None, 10)
        assert f"GRAPH <{self.GRAPH}>" in sparql
        assert 'CONTAINS(LCASE(STR(?name)), LCASE("客户"))' in sparql
        assert "COALESCE(?localName, ?label" in sparql
        assert "LIMIT 10" in sparql
        assert "UNION" not in sparql

    @pytest.mark.asyncio
    async def test_result_envelope_flattened(self, tenant):
        stub = StubFuseki(
            lambda sparql: [
                {
                    "entity": _uri(f"{RESOURCE_BASE}c1"),
                    "entityType": _uri("http://www.w3.org/2002/07/owl#Class"),
                    "name": _lit("Customer"),
                    "description": _lit("客户"),
                }
            ]
        )
        result = await OntologySemanticQueryService(stub).query("客户", limit=5)
        assert result["returnedCount"] == 1
        assert result["multiHop"] is False
        assert "maxHops" not in result
        assert result["results"][0] == {
            "entity": "c1",
            "entityType": "Class",
            "name": "Customer",
            "description": "客户",
        }

    @pytest.mark.asyncio
    async def test_multi_hop_row_flattened(self, tenant):
        stub = StubFuseki(
            lambda sparql: [
                {
                    "start": _uri(f"{RESOURCE_BASE}c1"),
                    "entityType": _uri("http://www.w3.org/2002/07/owl#Class"),
                    "end": _uri(f"{RESOURCE_BASE}c2"),
                    "hopCount": _lit("1"),
                    "p1": _uri("http://www.w3.org/2000/01/rdf-schema#subClassOf"),
                    "node1": _uri(f"{RESOURCE_BASE}c2"),
                }
            ]
        )
        result = await OntologySemanticQueryService(stub).query("客户", multi_hop=True, max_hops=2)
        row = result["results"][0]
        assert row["start"] == "c1" and row["end"] == "c2" and row["hopCount"] == 1
        assert row["edges"] == [{"predicate": "subClassOf", "node": "c2"}]
        assert result["multiHop"] is True and result["maxHops"] == 2

    def test_multi_hop_union_branches(self):
        service = OntologySemanticQueryService(StubFuseki())
        sparql = service._multi_hop_sparql([self.GRAPH], "客户", None, 10, 3)
        assert sparql.count("UNION") == 2  # 三分支两连接
        for hop in (1, 2, 3):
            assert f"?p{hop} ?node{hop}" in sparql
            assert f"BIND({hop} AS ?hopCount)" in sparql
        assert "?p1 != rdf:type" in sparql
        assert "LIMIT 10" in sparql

    def test_entity_type_filter(self):
        service = OntologySemanticQueryService(StubFuseki())
        sparql = service._single_hop_sparql([self.GRAPH], "客户", "Class", 10)
        assert 'regex(str(?entityType), "Class$", "i")' in sparql

    @pytest.mark.asyncio
    async def test_empty_query_rejected(self, tenant):
        with pytest.raises(EntityValidationError):
            await OntologySemanticQueryService(StubFuseki()).query("  ")

    @pytest.mark.asyncio
    async def test_limit_out_of_range(self, tenant):
        service = OntologySemanticQueryService(StubFuseki())
        with pytest.raises(EntityValidationError):
            await service.query("x", limit=0)
        with pytest.raises(EntityValidationError):
            await service.query("x", limit=51)

    @pytest.mark.asyncio
    async def test_max_hops_out_of_range(self, tenant):
        service = OntologySemanticQueryService(StubFuseki())
        with pytest.raises(EntityValidationError):
            await service.query("x", multi_hop=True, max_hops=4)

    @pytest.mark.asyncio
    async def test_missing_tenant_fails_loud(self):
        service = OntologySemanticQueryService(StubFuseki())
        with pytest.raises(TenantContextMissingError):
            await service.query("x")


@pytest.mark.unit
@pytest.mark.asyncio
class TestRelationship:
    async def _find(self, edges, from_ref, to_ref, max_hops=2, limit=5):
        def responder(sparql):
            if "?s ?p ?o" in sparql:
                return [
                    {"s": _uri(s), "p": _uri(p), "o": _uri(o)} for s, p, o in edges
                ]
            return []

        stub = StubFuseki(responder)
        service = OntologyRelationshipService(stub)
        return await service.explain_relationship(from_ref, to_ref, max_hops=max_hops, limit=limit)

    async def test_two_hop_forward_path(self, tenant):
        a, b, c = f"{RESOURCE_BASE}a", f"{RESOURCE_BASE}b", f"{RESOURCE_BASE}c"
        result = await self._find(
            [(a, "https://kcloudy.ai/ontology/rel/owns", b), (b, "https://kcloudy.ai/ontology/rel/owns", c)],
            "a",
            "c",
        )
        assert result["pathCount"] == 1
        path = result["paths"][0]
        assert path["hops"] == 2
        assert path["summary"] == "-[owns]-> -[owns]->"
        assert all(edge["direction"] == "forward" and edge["asserted"] is True for edge in path["edges"])
        assert path["edges"][0]["subject"] == "a" and path["edges"][1]["object"] == "c"

    async def test_inverse_direction(self, tenant):
        a, b = f"{RESOURCE_BASE}a", f"{RESOURCE_BASE}b"
        result = await self._find([(a, "https://kcloudy.ai/ontology/rel/owns", b)], "b", "a")
        path = result["paths"][0]
        assert path["edges"][0]["direction"] == "inverse"
        assert path["summary"] == "<-[owns]-"

    async def test_parallel_paths_share_middle_node(self, tenant):
        """fork 同律：visited 逐路径独立，共享中间节点的两条路径都返回"""
        a, b, c, d = (f"{RESOURCE_BASE}{x}" for x in "abcd")
        result = await self._find(
            [
                (a, "http://x/p1", b),
                (b, "http://x/p2", c),
                (a, "http://x/p3", d),
                (d, "http://x/p4", c),
            ],
            "a",
            "c",
        )
        assert result["pathCount"] == 2

    async def test_no_path_within_hops(self, tenant):
        a, b, c = (f"{RESOURCE_BASE}{x}" for x in "abc")
        result = await self._find([(a, "http://x/p", b), (b, "http://x/p", c)], "a", "c", max_hops=1)
        assert result["paths"] == []
        assert result["pathCount"] == 0

    async def test_bare_id_resolved_to_resource(self, tenant):
        """裸 id 入站拼 RESOURCE_BASE 后参与 BFS（两跳路径命中即证明解析生效）"""
        a, b, c = f"{RESOURCE_BASE}a", f"{RESOURCE_BASE}b", f"{RESOURCE_BASE}c"

        def responder(sparql):
            if "?s ?p ?o" in sparql:
                return [{"s": _uri(a), "p": _uri("http://x/p"), "o": _uri(b)}]
            return []

        result = await OntologyRelationshipService(StubFuseki(responder)).explain_relationship(
            "a", "b"
        )
        assert result["pathCount"] == 1
        assert result["paths"][0]["edges"][0] == {
            "subject": "a",
            "predicate": "http://x/p",
            "object": "b",
            "direction": "forward",
            "asserted": True,
        }

    async def test_same_endpoints_rejected(self, tenant):
        with pytest.raises(EntityValidationError):
            await self._find([], "a", "a")

    async def test_edge_cap_rejected(self, tenant):
        def responder(sparql):
            if "?s ?p ?o" in sparql:
                return [
                    {"s": _uri(f"{RESOURCE_BASE}n{i}"), "p": _uri("http://x/p"), "o": _uri(f"{RESOURCE_BASE}m{i}")}
                    for i in range(20001)
                ]
            return []

        service = OntologyRelationshipService(StubFuseki(responder))
        with pytest.raises(EntityValidationError):
            await service.explain_relationship("a", "b")


@pytest.mark.unit
@pytest.mark.asyncio
class TestExplain:
    async def _explain(self, subject_rows=(), object_rows=(), **kwargs):
        def responder(sparql):
            if "-inferred" in sparql:
                return []  # 推断图未物化时 Fuseki 恒空图
            if f"<{RESOURCE_BASE}e> ?p ?o" in sparql:
                return list(subject_rows)
            if "?s ?p <" in sparql:
                return list(object_rows)
            return []

        return await OntologyExplanationService(StubFuseki(responder)).explain("e", **kwargs)

    async def test_asserted_merge_both_sides(self, tenant):
        result = await self._explain(
            subject_rows=[{"p": _uri("http://www.w3.org/2000/01/rdf-schema#label"), "o": _lit("客户")}],
            object_rows=[{"s": _uri(f"{RESOURCE_BASE}p1"), "p": _uri("http://www.w3.org/2000/01/rdf-schema#domain")}],
        )
        assert result["assertedCount"] == 2
        assert {"subject": "e", "predicate": "http://www.w3.org/2000/01/rdf-schema#label", "object": "客户"} in result[
            "assertedTriples"
        ]
        assert {"subject": "p1", "predicate": "http://www.w3.org/2000/01/rdf-schema#domain", "object": "e"} in result[
            "assertedTriples"
        ]
        assert result["inferredTriples"] == [] and result["inferredCount"] == 0

    async def test_limit_truncates(self, tenant):
        rows = [{"p": _uri(f"http://x/p{i}"), "o": _lit(str(i))} for i in range(5)]
        result = await self._explain(subject_rows=rows, limit=3)
        assert len(result["assertedTriples"]) == 3
        assert result["assertedCount"] == 5
        assert result["truncated"] is True

    async def test_no_statements_404(self, tenant):
        with pytest.raises(EntityNotFoundError):
            await self._explain()

    async def test_empty_entity_rejected(self, tenant):
        service = OntologyExplanationService(StubFuseki())
        with pytest.raises(EntityValidationError):
            await service.explain(" ")
ENTRY_ID = "44444444-4444-4444-8444-444444444444"
ENTRY_GRAPH = f"https://kcloudy.ai/ontology/graph/shared-ontology/entry/{ENTRY_ID}"


class SharedDispatchStub:
    """共享条目查询回条目行，其余回主查询绑定"""

    def __init__(self, main_bindings=None, entry_ids=()):
        self.queries: list[str] = []
        self.updates: list[str] = []
        self.main = main_bindings or []
        self.entry_ids = list(entry_ids)

    async def query(self, sparql):
        self.queries.append(sparql)
        if "SELECT ?entryId" in sparql:
            return {"results": {"bindings": [{"entryId": _lit(e)} for e in self.entry_ids]}}
        return {"results": {"bindings": list(self.main)}}

    async def update(self, sparql):
        self.updates.append(sparql)


def _search_row():
    return {
        "entity": _uri("https://kcloudy.ai/ontology/resource/c1"),
        "entityType": _uri("https://kcloudy.ai/ontology/resource/cls"),
        "name": _lit("客户类"),
        "description": _lit("共享词表类"),
    }


@pytest.mark.unit
@pytest.mark.asyncio
class TestIncludeShared:
    async def _patch_shared(self, monkeypatch, stub):
        from ontology.services.workspace.shared_library_service import ontology_shared_library_service

        monkeypatch.setattr(ontology_shared_library_service, "_client", stub)
        yield
        monkeypatch.setattr(ontology_shared_library_service, "_client", None)

    async def test_include_shared_single_hop_hits_entry_graphs(self, tenant, monkeypatch):
        stub = SharedDispatchStub(main_bindings=[_search_row()], entry_ids=[ENTRY_ID])
        monkeypatch.setattr(
            "ontology.services.workspace.shared_library_service.ontology_shared_library_service._client", stub
        )
        service = OntologySemanticQueryService(stub)
        result = await service.query("客户", include_shared=True)
        sparql = stub.queries[-1]
        assert "VALUES ?g {" in sparql and ENTRY_GRAPH in sparql
        assert result["includeShared"] is True and result["returnedCount"] == 1
        shared_query = next(q for q in stub.queries if "SELECT ?entryId" in q)
        assert 'om:sourceTenant "tenant-a"' in shared_query

    async def test_default_single_graph_regression(self, tenant, monkeypatch):
        stub = SharedDispatchStub(main_bindings=[], entry_ids=[ENTRY_ID])
        monkeypatch.setattr(
            "ontology.services.workspace.shared_library_service.ontology_shared_library_service._client", stub
        )
        service = OntologySemanticQueryService(stub)
        result = await service.query("客户")
        sparql = stub.queries[-1]
        assert "GRAPH <http://kcloudy/ontology/tenant-a/default>" in sparql
        assert "VALUES ?g" not in sparql
        assert result["includeShared"] is False
        assert not any("SELECT ?entryId" in q for q in stub.queries)

    async def test_relationship_include_shared_queries_multi_graph(self, tenant, monkeypatch):
        from ontology.services.workspace.query_service import OntologyRelationshipService

        stub = SharedDispatchStub(main_bindings=[], entry_ids=[ENTRY_ID])
        monkeypatch.setattr(
            "ontology.services.workspace.shared_library_service.ontology_shared_library_service._client", stub
        )
        service = OntologyRelationshipService(stub)
        result = await service.explain_relationship(
            RESOURCE_BASE + "a", RESOURCE_BASE + "b", include_shared=True
        )
        edge_query = next(q for q in stub.queries if "SELECT DISTINCT ?s ?p ?o" in q)
        assert "VALUES ?g {" in edge_query and ENTRY_GRAPH in edge_query
        assert result["includeShared"] is True

    async def test_explain_include_shared_dedupes_cross_graph_triples(self, tenant, monkeypatch):
        from ontology.services.workspace.query_service import OntologyExplanationService

        class ExplainStub(SharedDispatchStub):
            def __init__(self):
                super().__init__(entry_ids=[ENTRY_ID])

            async def query(self, sparql):
                if "SELECT DISTINCT ?p ?o" in sparql:
                    row = {"p": _uri("https://kcloudy.ai/ontology/prop"), "o": _lit("v")}
                    self.queries.append(sparql)
                    return {"results": {"bindings": [dict(row), dict(row)]}}
                return await super().query(sparql)

        stub = ExplainStub()
        monkeypatch.setattr(
            "ontology.services.workspace.shared_library_service.ontology_shared_library_service._client", stub
        )
        result = await OntologyExplanationService(stub).explain("c1", include_shared=True)
        assert result["assertedCount"] == 1
        assert result["includeShared"] is True

    async def test_include_shared_without_entries_falls_back_single_graph(self, tenant, monkeypatch):
        stub = SharedDispatchStub(main_bindings=[], entry_ids=[])
        monkeypatch.setattr(
            "ontology.services.workspace.shared_library_service.ontology_shared_library_service._client", stub
        )
        service = OntologySemanticQueryService(stub)
        await service.query("客户", include_shared=True)
        sparql = stub.queries[-1]
        assert "GRAPH <http://kcloudy/ontology/tenant-a/default>" in sparql
        assert "VALUES ?g" not in sparql
