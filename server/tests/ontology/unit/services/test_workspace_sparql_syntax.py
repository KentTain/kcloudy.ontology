"""workspace 服务生成 SPARQL 的语法回归（T21 冒烟暴露的花括号失衡）

SPARQL 模板多段拼接时收尾串漏写 f 前缀，`}}` 不折叠按字面输出、开合括号
失衡——真实 Fuseki 解析报 400，而各服务单测替身只记字符串不解析导致全绿
漏检。本文件驱动四个服务的语句生成路径，用 rdflib 解析器逐条校验语法。
"""

import pytest
from rdflib.plugins.sparql import prepareQuery, prepareUpdate

from ontology.common.exceptions import EntityNotFoundError
from ontology.services.workspace.artifact_service import OntologyArtifactService
from ontology.services.workspace.release_service import OntologyReleaseService
from ontology.services.workspace.rule_service import OntologyRuleService
from ontology.services.workspace.shacl_service import OntologyShaclService
from ontology.services.workspace.model_service import RESOURCE_BASE

UPDATE_KEYWORDS = ("INSERT", "DELETE", "LOAD", "CLEAR", "DROP", "COPY", "MOVE", "ADD")

ENTITY_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
TURTLE = "@prefix ex: <http://example.org/> .\nex:alice a ex:Thing .\n"
RULE_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
RULE_CONSTRUCT = 'PREFIX ex: <http://ex/>\nCONSTRUCT { ?s ex:tag "hot" } WHERE { ?s a ex:Type }'


def _lit(value):
    return {"type": "literal", "value": value}


def _uri(value):
    return {"type": "uri", "value": value}


class RecordingFuseki:
    """按查询形态返回最小结果的替身；所有语句只记录不执行"""

    def __init__(self, bindings=None, turtle="", diff_total=0):
        self.queries: list[str] = []
        self.raw_queries: list[str] = []
        self.updates: list[str] = []
        self._bindings = bindings or []
        self._turtle = turtle
        self._diff_total = diff_total

    async def query(self, sparql):
        self.queries.append(sparql)
        if "om:content" in sparql:
            return {"results": {"bindings": [{"content": _lit(RULE_CONSTRUCT)}]}}
        if "COUNT(*)" in sparql:
            total = self._diff_total if "NOT EXISTS" in sparql else 0
            return {"results": {"bindings": [{"total": _lit(str(total))}]}}
        if "SELECT ?s ?p ?o" in sparql:
            return {"results": {"bindings": []}}
        return {"results": {"bindings": list(self._bindings)}}

    async def query_raw(self, sparql, accept):
        self.raw_queries.append(sparql)
        return self._turtle

    async def update(self, sparql):
        self.updates.append(sparql)

    async def put_graph(self, *args):
        pass

    async def delete_graph(self, graph_uri):
        pass


def parse_all(stub: RecordingFuseki) -> None:
    for sparql in stub.queries + stub.raw_queries:
        prepareQuery(sparql)
    for sparql in stub.updates:
        prepareUpdate(sparql)


def _rule_row(status="ACTIVE"):
    return {
        "res": _uri(RESOURCE_BASE + RULE_ID),
        "id": _lit(RULE_ID),
        "name": _lit("规则"),
        "language": _lit("SPARQL"),
        "status": _lit(status),
        "version": _lit("1"),
        "updatedAt": _lit("2026-10-14T00:00:00+00:00"),
    }


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield
    TenantContext.clear()


pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


async def test_shacl_generated_sparql_parses(tenant):
    stub = RecordingFuseki()
    service = OntologyShaclService(stub)
    await service.validate_and_record(
        {
            "content": TURTLE,
            "shapeContent": (
                "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
                "@prefix ex: <http://example.org/> .\n"
                "ex:PersonShape a sh:NodeShape ; sh:targetClass ex:Thing ;\n"
                "  sh:property [ sh:path ex:name ; sh:minCount 1 ] .\n"
            ),
        }
    )
    await service.history_list(20)
    with pytest.raises(EntityNotFoundError):
        await service.history_get(ENTITY_ID)
    assert len(stub.updates) == 1
    assert "INSERT DATA" in stub.updates[0]
    parse_all(stub)


async def test_artifact_generated_sparql_parses(tenant):
    stub = RecordingFuseki()
    service = OntologyArtifactService(stub)
    await service.create_artifact({"artifactType": "ONTOLOGY", "format": "TURTLE", "content": TURTLE})
    await service.list_artifacts()
    with pytest.raises(EntityNotFoundError):
        await service.get_artifact(ENTITY_ID)
    with pytest.raises(EntityNotFoundError):
        await service.get_version(ENTITY_ID, 1)
    await service.list_history(ENTITY_ID)
    assert stub.updates
    parse_all(stub)


async def test_release_generated_sparql_parses(tenant):
    stub = RecordingFuseki()
    service = OntologyReleaseService(stub)
    await service.list_releases()
    with pytest.raises(EntityNotFoundError):
        await service.get_release(ENTITY_ID)
    await service.list_history(ENTITY_ID)
    parse_all(stub)


async def test_rule_generated_sparql_parses(tenant):
    stub = RecordingFuseki(bindings=[_rule_row()], turtle='<http://ex/a> <http://ex/tag> "hot" .\n', diff_total=1)
    service = OntologyRuleService(stub)
    await service.create_rule({"name": "热门标注", "content": RULE_CONSTRUCT})
    await service.list_rules()
    result = await service.execute_rule(RULE_ID)
    assert result["appliedTripleCount"] == 1
    assert any("WITH" in s and "INSERT" in s for s in stub.updates)
    parse_all(stub)
