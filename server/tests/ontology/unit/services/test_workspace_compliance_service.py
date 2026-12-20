"""RDF/OWL 结构合规校验单元测试（T21）

normalize_rdf_format 归一与未知格式 400、parse_rdf 解析失败 400、
validate_rdf 五类结构检查（空文档/非法语法/本体声明/versionInfo 警告/
资源宾语约束）、validate_document 双来源信封（内联内容/工作区导出）。
校验引擎纯内存真跑（rdflib），不真连 Fuseki。
"""

import pytest

from ontology.common.exceptions import (
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.compliance_service import (
    normalize_rdf_format,
    parse_rdf,
    validate_document,
    validate_rdf,
)

VALID_ONTOLOGY_TTL = (
    "@prefix ex: <http://example.org/> .\n"
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "ex:hr a owl:Ontology ; owl:versionInfo \"v1\" .\n"
    "ex:Person a owl:Class .\n"
)


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
class TestNormalizeFormat:
    def test_none_defaults_turtle(self):
        assert normalize_rdf_format(None) == "TURTLE"
        assert normalize_rdf_format("  ") == "TURTLE"

    def test_aliases_normalized(self):
        assert normalize_rdf_format("ttl") == "TURTLE"
        assert normalize_rdf_format("RDF/XML") == "RDFXML"
        assert normalize_rdf_format("xml") == "RDFXML"
        assert normalize_rdf_format("json-ld") == "JSONLD"
        assert normalize_rdf_format("nt") == "NTRIPLES"

    def test_unknown_format_rejected(self):
        with pytest.raises(EntityValidationError, match="不支持的 RDF 格式"):
            normalize_rdf_format("csv")


@pytest.mark.unit
class TestParseRdf:
    def test_valid_turtle_parses(self):
        graph = parse_rdf(VALID_ONTOLOGY_TTL)
        assert len(graph) == 3

    def test_bad_syntax_maps_400(self):
        with pytest.raises(EntityValidationError, match="不是合法的 TURTLE"):
            parse_rdf("not rdf")

    def test_empty_content_returns_empty_graph(self):
        assert len(parse_rdf(None)) == 0


@pytest.mark.unit
class TestValidateRdf:
    def test_empty_document_invalid(self):
        report = validate_rdf("  ", None)
        assert report["valid"] is False
        assert report["errors"][0]["code"] == "EMPTY_DOCUMENT"
        assert report["tripleCount"] == 0
        assert report["counts"]["classes"] == 0

    def test_invalid_syntax_reported(self):
        report = validate_rdf("not rdf", None)
        assert report["valid"] is False
        assert report["errors"][0]["code"] == "INVALID_RDF"

    def test_valid_ontology_profile_and_counts(self):
        report = validate_rdf(VALID_ONTOLOGY_TTL, None)
        assert report["valid"] is True
        assert report["profile"] == "OWL_RDF"
        assert report["counts"]["ontologies"] == 1
        assert report["counts"]["classes"] == 1
        assert report["tripleCount"] == 3

    def test_plain_rdf_profile(self):
        report = validate_rdf("@prefix ex: <http://example.org/> .\nex:a ex:b ex:c .\n", None)
        assert report["profile"] == "RDF"

    def test_missing_version_info_warns(self):
        content = (
            "@prefix ex: <http://example.org/> .\n"
            "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
            "ex:hr a owl:Ontology .\n"
        )
        report = validate_rdf(content, None)
        assert report["valid"] is True
        assert report["warnings"][0]["code"] == "MISSING_VERSION_INFO"

    def test_require_ontology_declaration(self):
        report = validate_rdf("@prefix ex: <http://example.org/> .\nex:a ex:b ex:c .\n", None, True)
        assert report["valid"] is False
        assert report["errors"][0]["code"] == "MISSING_ONTOLOGY_DECLARATION"

    def test_multiple_ontologies_warn(self):
        content = (
            "@prefix ex: <http://example.org/> .\n"
            "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
            "ex:a a owl:Ontology ; owl:versionInfo \"v1\" .\n"
            "ex:b a owl:Ontology ; owl:versionInfo \"v2\" .\n"
        )
        report = validate_rdf(content, None)
        assert report["valid"] is True
        assert report["warnings"][0]["code"] == "MULTIPLE_ONTOLOGY_DECLARATIONS"

    def test_literal_range_object_rejected(self):
        content = (
            "@prefix ex: <http://example.org/> .\n"
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
            "ex:worksFor rdfs:range \"客户\" .\n"
        )
        report = validate_rdf(content, None)
        assert report["valid"] is False
        assert report["errors"][0]["code"] == "INVALID_RANGE_OBJECT"
        assert report["errors"][0]["subject"].endswith("worksFor")


@pytest.mark.unit
@pytest.mark.asyncio
class TestValidateDocument:
    async def test_inline_content_envelope(self, tenant):
        body = await validate_document({"content": VALID_ONTOLOGY_TTL, "format": None})
        assert body["source"] == "REST_DRAFT_INPUT"
        assert body["persisted"] is False
        assert body["validation"]["valid"] is True

    async def test_workspace_export_source(self, tenant):
        class StubFuseki:
            def __init__(self):
                self.raw_queries = []

            async def query_raw(self, sparql, accept):
                self.raw_queries.append((sparql, accept))
                return VALID_ONTOLOGY_TTL

        stub = StubFuseki()
        body = await validate_document({}, client=stub)
        assert body["source"] == "APPLICATION_WORKSPACE"
        assert body["validation"]["valid"] is True
        assert "CONSTRUCT" in stub.raw_queries[0][0]
        assert stub.raw_queries[0][1] == "text/turtle"

    async def test_missing_tenant_fails_loud(self):
        from framework.tenant.context import TenantContext

        TenantContext.clear()
        with pytest.raises(TenantContextMissingError):
            await validate_document({})
