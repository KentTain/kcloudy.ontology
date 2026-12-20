"""工作区推理规则服务单元测试（T16）

规则三元组构造（om:workspaceKind "RULE"）、SPARQL 形状校验（FROM/简写拒绝）、
FROM 注入数据集隔离（花括号配对跳过字符串/注释/IRI）、N-Triples/Turtle 透传
+ 服务端 NOT EXISTS 差集（dry-run/execute）、JENARULE/SWRL 执行降级 400、
ACTIVE 门控、maxAppliedTriples 保护、乐观版本。Fuseki 走注入替身，不真连。
"""

import httpx
import pytest

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.services.workspace import rule_service
from ontology.services.workspace.model_service import RESOURCE_BASE
from ontology.services.workspace.rule_service import OntologyRuleService

GRAPH = "http://kcloudy/ontology/tenant-a/default"
R1 = "33333333-3333-4333-8333-333333333333"

SAMPLE_CONSTRUCT = 'PREFIX ex: <http://ex/>\nCONSTRUCT { ?s ex:tag "hot" } WHERE { ?s a ex:Type }'


class StubFuseki:
    def __init__(self, bindings=None, turtle="", diff_total=0, base_total=0, diff_bindings=None):
        self.queries: list[str] = []
        self.updates: list[str] = []
        self.raw_queries: list[tuple[str, str]] = []
        self.deleted: list[str] = []
        self._bindings = bindings if bindings is not None else []
        self._turtle = turtle
        self._diff_total = diff_total
        self._base_total = base_total
        self._diff_bindings = diff_bindings if diff_bindings is not None else [_diff_row()]
        self._content = SAMPLE_CONSTRUCT

    async def query(self, sparql):
        self.queries.append(sparql)
        if "om:content" in sparql:
            return {"results": {"bindings": [{"content": _lit(self._content)}]}}
        if "COUNT(*)" in sparql:
            total = self._diff_total if "NOT EXISTS" in sparql else self._base_total
            return {"results": {"bindings": [{"total": {"type": "literal", "value": str(total)}}]}}
        if "SELECT ?s ?p ?o" in sparql:
            return {"results": {"bindings": list(self._diff_bindings)}}
        return {"results": {"bindings": list(self._bindings)}}

    async def query_raw(self, sparql, accept):
        self.raw_queries.append((sparql, accept))
        return self._turtle

    async def update(self, sparql):
        self.updates.append(sparql)

    async def put_graph(self, graph_uri, ttl):  # pragma: no cover - 本服务不触达
        raise AssertionError("rule service 不应使用 GSP put")

    async def delete_graph(self, graph_uri):
        self.deleted.append(graph_uri)

    async def ping(self):  # pragma: no cover
        return True


def _lit(value):
    return {"type": "literal", "value": value}


def _uri(value):
    return {"type": "uri", "value": value}


def _rule_row(res, entity_id, name, language="SPARQL", status="DRAFT", version=1, desc=None):
    row = {
        "res": _uri(res),
        "id": _lit(entity_id),
        "name": _lit(name),
        "language": _lit(language),
        "status": _lit(status),
        "version": _lit(str(version)),
        "updatedAt": _lit("2026-10-14T00:00:00+00:00"),
    }
    if desc is not None:
        row["description"] = _lit(desc)
    return row


def _diff_row():
    return {
        "s": _uri(f"{RESOURCE_BASE}acc1"),
        "p": _uri("https://kcloudy.ai/ontology/vocab/tag"),
        "o": _lit("hot"),
    }


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
class TestSparqlShape:
    def test_rejects_from_clause(self):
        with pytest.raises(EntityValidationError, match="FROM"):
            rule_service._check_sparql_shape("CONSTRUCT { ?s ?p ?o } FROM <http://g> WHERE { ?s ?p ?o }")

    def test_rejects_construct_where_shorthand(self):
        with pytest.raises(EntityValidationError, match="简写"):
            rule_service._check_sparql_shape("CONSTRUCT WHERE { ?s ?p ?o }")

    def test_rejects_non_construct(self):
        with pytest.raises(EntityValidationError, match="CONSTRUCT"):
            rule_service._check_sparql_shape("SELECT ?s WHERE { ?s ?p ?o }")

    def test_inject_from_between_template_and_where(self):
        plain = (
            'PREFIX ex: <http://ex/>\n'
            'CONSTRUCT { ?s ex:tag "brace}{not" }\n'
            "WHERE { ?s a ex:T }"
        )
        out = rule_service._inject_from(plain, GRAPH)
        assert "FROM <" + GRAPH + ">" in out
        assert out.index("FROM <" + GRAPH + ">") < out.index("WHERE {")
        assert '"brace}{not"' in out  # 字符串内的花括号未破坏配对

    def test_from_inside_comment_still_rejected_conservatively(self):
        # FROM 按原文匹配拒收（含注释中出现 FROM 的保守误伤，错误信息已说明）
        with pytest.raises(EntityValidationError, match="FROM"):
            rule_service._check_sparql_shape(
                'CONSTRUCT { ?s <http://ex/p> ?o } # derived from upstream\nWHERE { ?s <http://ex/p> ?o }'
            )

    def test_inject_from_survives_comment_and_iri(self):
        content = 'CONSTRUCT { ?s <http://ex/p> ?o } # 尾注释 } 不影响\nWHERE { ?s <http://ex/p> ?o }'
        out = rule_service._inject_from(content, GRAPH)
        assert "FROM <" + GRAPH + ">" in out

    def test_unbalanced_template_rejected(self):
        with pytest.raises(EntityValidationError, match="匹配"):
            rule_service._inject_from('CONSTRUCT { ?s ?p ?o WHERE { ?s ?p ?o }', GRAPH)

    def test_missing_template_rejected(self):
        with pytest.raises(EntityValidationError, match="模板"):
            rule_service._inject_from("PREFIX ex: <http://ex/> CONSTRUCT-nothing", GRAPH)


@pytest.mark.unit
@pytest.mark.asyncio
class TestRuleCrud:
    async def test_create_builds_rule_triples(self, tenant):
        stub = StubFuseki()
        service = OntologyRuleService(stub)
        item = await service.create_rule(
            {
                "name": "热门账户标注",
                "content": SAMPLE_CONSTRUCT,
                "description": " 高热账户打标 ",
            }
        )
        assert item["version"] == 1 and len(item["id"]) == 36
        assert item["language"] == "SPARQL" and item["status"] == "DRAFT"
        assert item["description"] == "高热账户打标"
        assert len(stub.updates) == 1
        sparql = stub.updates[0]
        assert f"GRAPH <{GRAPH}>" in sparql
        assert "INSERT DATA" in sparql
        assert 'om:workspaceKind "RULE"' in sparql
        assert "rdf:type om:InferenceRule" in sparql
        assert 'om:language "SPARQL"' in sparql
        assert 'om:status "DRAFT"' in sparql
        assert "om:version 1" in sparql
        assert "^^xsd:dateTime" in sparql

    async def test_create_escapes_content_injection(self, tenant):
        stub = StubFuseki()
        service = OntologyRuleService(stub)
        await service.create_rule({"name": "n", "content": 'CONSTRUCT { ?s ?p "a\\"b" } WHERE { ?s ?p ?o }'})
        assert "om:content" in stub.updates[0]

    async def test_create_rejects_bad_language_status_and_blank(self, tenant):
        service = OntologyRuleService(StubFuseki())
        with pytest.raises(EntityValidationError, match="language"):
            await service.create_rule({"name": "n", "language": "SPARQL*", "content": "x"})
        with pytest.raises(EntityValidationError, match="status"):
            await service.create_rule({"name": "n", "content": "x", "status": "PAUSED"})
        with pytest.raises(EntityValidationError):
            await service.create_rule({"name": " ", "content": "x"})
        with pytest.raises(EntityValidationError):
            await service.create_rule({"name": "n"})

    async def test_create_rejects_bad_sparql_shape(self, tenant):
        service = OntologyRuleService(StubFuseki())
        with pytest.raises(EntityValidationError, match="FROM"):
            await service.create_rule(
                {"name": "n", "content": "CONSTRUCT { ?s ?p ?o } FROM <http://g> WHERE { ?s ?p ?o }"}
            )
        with pytest.raises(EntityValidationError, match="CONSTRUCT"):
            await service.create_rule({"name": "n", "content": "INSERT { ?s ?p ?o } WHERE { ?s ?p ?o }"})

    async def test_list_graph_scoped_with_search(self, tenant):
        stub = StubFuseki(
            [
                _rule_row(RESOURCE_BASE + R1, R1, "规则一", desc="说明"),
                _rule_row(RESOURCE_BASE + "r2", "r2", "规则二"),
            ]
        )
        items = await OntologyRuleService(stub).list_rules("规则", limit=50)
        assert 'FILTER(CONTAINS(LCASE(STR(?name)), "规则"))' in stub.queries[0]
        assert f"GRAPH <{GRAPH}>" in stub.queries[0]
        assert "ORDER BY DESC(?updatedAt)" in stub.queries[0]
        assert "LIMIT 50" in stub.queries[0]
        assert len(items) == 2
        assert items[0]["description"] == "说明"

    async def test_get_fetches_metadata_and_content(self, tenant):
        stub = StubFuseki([_rule_row(RESOURCE_BASE + R1, R1, "规则一")])
        service = OntologyRuleService(stub)
        rule = await service.get_rule(R1)
        assert rule["id"] == R1
        assert rule["name"] == "规则一"
        assert rule["content"] == SAMPLE_CONSTRUCT
        assert f'FILTER(?id = "{R1}")' in stub.queries[0]
        assert f"<{RESOURCE_BASE}{R1}> om:content" in stub.queries[1]
        with pytest.raises(EntityValidationError):
            await service.get_rule("short")
        with pytest.raises(EntityNotFoundError):
            await OntologyRuleService(StubFuseki()).get_rule(R1)

    async def test_update_bumps_version_and_replaces(self, tenant):
        stub = StubFuseki([_rule_row(RESOURCE_BASE + R1, R1, "规则一", version=2)])
        service = OntologyRuleService(stub)
        item = await service.update_rule(
            R1,
            {"name": "规则一改", "content": SAMPLE_CONSTRUCT, "status": "ACTIVE", "expectedVersion": 2},
        )
        assert item["version"] == 3
        assert len(stub.updates) == 2
        assert "DELETE WHERE" in stub.updates[0] and f"<{RESOURCE_BASE}{R1}>" in stub.updates[0]
        assert "INSERT DATA" in stub.updates[1] and "om:version 3" in stub.updates[1]
        assert 'om:status "ACTIVE"' in stub.updates[1]

    async def test_update_version_conflict_and_missing_expected(self, tenant):
        stub = StubFuseki([_rule_row(RESOURCE_BASE + R1, R1, "规则一", version=2)])
        service = OntologyRuleService(stub)
        with pytest.raises(EntityConflictError):
            await service.update_rule(
                R1, {"name": "x", "content": SAMPLE_CONSTRUCT, "expectedVersion": 1}
            )
        with pytest.raises(EntityConflictError):
            await service.update_rule(R1, {"name": "x", "content": SAMPLE_CONSTRUCT})

    async def test_delete_requires_existing(self, tenant):
        stub = StubFuseki([_rule_row(RESOURCE_BASE + R1, R1, "规则一")])
        await OntologyRuleService(stub).delete_rule(R1)
        assert len(stub.updates) == 1 and "DELETE WHERE" in stub.updates[0]
        with pytest.raises(EntityNotFoundError):
            await OntologyRuleService(StubFuseki()).delete_rule(R1)


@pytest.mark.unit
@pytest.mark.asyncio
class TestDryRun:
    async def test_non_sparql_language_downgraded(self, tenant):
        stub = StubFuseki([_rule_row(RESOURCE_BASE + R1, R1, "Jena规则", language="JENARULE")])
        service = OntologyRuleService(stub)
        with pytest.raises(EntityValidationError, match="Jena 进程内"):
            await service.dry_run(R1)
        with pytest.raises(EntityValidationError, match="Jena 进程内"):
            await service.execute_rule(R1)

    async def test_dry_run_passes_turtle_through_and_cleans_up(self, tenant):
        rule = _rule_row(RESOURCE_BASE + R1, R1, "规则一")
        stub = StubFuseki(
            [rule], turtle='<http://ex/a> <http://ex/tag> "hot" .\n', diff_total=1
        )
        # 内容查询返回规则 SPARQL
        result = await OntologyRuleService(stub).dry_run(R1)
        # FROM 注入 + Turtle Accept
        sparql, accept = stub.raw_queries[0]
        assert accept == "text/turtle"
        assert f"FROM <{GRAPH}>" in sparql
        # 差集图 INSERT DATA + 清理
        assert len(stub.updates) == 1 and "INSERT DATA" in stub.updates[0]
        tmp_graph = stub.updates[0].split("GRAPH <")[1].split(">")[0]
        assert "-rule-diff-" in tmp_graph
        assert stub.deleted == [tmp_graph]
        # 差集查询与样本（queries 头两条是 get_rule 元数据+内容查询）
        assert any("FILTER NOT EXISTS" in q for q in stub.queries)
        assert result == {
            "status": "COMPLETED",
            "dryRun": True,
            "inferredTripleCount": 1,
            "truncated": False,
            "triples": [
                {
                    "subject": "acc1",
                    "predicate": "https://kcloudy.ai/ontology/vocab/tag",
                    "object": "hot",
                }
            ],
        }

    async def test_dry_run_truncation(self, tenant):
        stub = StubFuseki(
            [_rule_row(RESOURCE_BASE + R1, R1, "规则一")],
            turtle='<http://ex/a> <http://ex/tag> "hot" .\n',
            diff_total=3,
        )
        result = await OntologyRuleService(stub).dry_run(R1, limit=2)
        assert result["truncated"] is True
        assert result["inferredTripleCount"] == 3
        assert "LIMIT 3" in stub.queries[-1]

    async def test_dry_run_empty_derived_skips_insert(self, tenant):
        stub = StubFuseki([_rule_row(RESOURCE_BASE + R1, R1, "规则一")], turtle="")
        result = await OntologyRuleService(stub).dry_run(R1)
        assert stub.updates == []
        assert result["inferredTripleCount"] == 0
        assert result["triples"] == []

    async def test_dry_run_maps_fuseki_error_to_400(self, tenant):
        stub = StubFuseki([_rule_row(RESOURCE_BASE + R1, R1, "规则一")])
        request = httpx.Request("POST", "http://fuseki/sparql")
        response = httpx.Response(400, text="Parse error: unknown token", request=request)
        error = httpx.HTTPStatusError("client error", request=request, response=response)

        async def _boom(sparql, accept):
            raise error

        stub.query_raw = _boom
        with pytest.raises(EntityValidationError, match="Fuseki 返回 400"):
            await OntologyRuleService(stub).dry_run(R1)


@pytest.mark.unit
@pytest.mark.asyncio
class TestExecute:
    async def test_draft_rule_rejected(self, tenant):
        stub = StubFuseki([_rule_row(RESOURCE_BASE + R1, R1, "规则一", status="DRAFT")])
        with pytest.raises(EntityValidationError, match="ACTIVE"):
            await OntologyRuleService(stub).execute_rule(R1)

    async def test_execute_applies_diff_into_workspace(self, tenant):
        stub = StubFuseki(
            [_rule_row(RESOURCE_BASE + R1, R1, "规则一", status="ACTIVE")],
            turtle='<http://ex/a> <http://ex/tag> "hot" .\n',
            diff_total=2,
            base_total=10,
        )
        result = await OntologyRuleService(stub).execute_rule(R1)
        assert result["status"] == "APPLIED"
        assert result["appliedTripleCount"] == 2
        assert result["baseTripleCount"] == 10
        assert result["maxAppliedTriples"] == 5000
        assert "executedAt" in result
        # 第二条 update 是 WITH 增量写回
        assert "WITH <" + GRAPH + "> INSERT" in stub.updates[1]
        assert "FILTER NOT EXISTS" in stub.updates[1]
        # 基数查询 + 样本查询
        assert any("COUNT(*)" in q and "NOT EXISTS" not in q for q in stub.queries)
        assert stub.deleted

    async def test_execute_max_applied_guard(self, tenant):
        stub = StubFuseki(
            [_rule_row(RESOURCE_BASE + R1, R1, "规则一", status="ACTIVE")],
            turtle='<http://ex/a> <http://ex/tag> "hot" .\n',
            diff_total=6000,
        )
        with pytest.raises(EntityValidationError, match="maxAppliedTriples"):
            await OntologyRuleService(stub).execute_rule(R1)
        # 仅差集图写入，无 WITH 写回
        assert all("WITH <" not in u for u in stub.updates)
        assert stub.deleted  # 清理仍执行

    async def test_execute_custom_max_applied_bounds(self, tenant):
        stub = StubFuseki(
            [_rule_row(RESOURCE_BASE + R1, R1, "规则一", status="ACTIVE")], diff_total=5
        )
        result = await OntologyRuleService(stub).execute_rule(R1, {"maxAppliedTriples": 10})
        assert result["maxAppliedTriples"] == 10
        with pytest.raises(EntityValidationError, match="1-50000"):
            await OntologyRuleService(stub).execute_rule(R1, {"maxAppliedTriples": 99999})
