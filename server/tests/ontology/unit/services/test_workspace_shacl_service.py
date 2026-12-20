"""SHACL 语义校验服务单元测试（T21）

形状三来源（内联 shapeContent / T19 工件 / 共享形状图）、数据两来源
（内联 content / CONSTRUCT 工作区导出）、pyshacl 真跑（违规捕获与
conforms 判定）、校验历史落图（reportJson 转义持久化）与历史读取
（列表 int 还原 / 详情 JSON 回填 / 404 / 非法 id）。Fuseki 走注入替身。
"""

import pytest

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.services.workspace.shacl_service import OntologyShaclService

DATA_TTL = (
    "@prefix ex: <http://example.org/> .\n"
    "ex:alice a ex:Person ; ex:worksFor ex:acme .\n"
)

CONFORMING_TTL = (
    "@prefix ex: <http://example.org/> .\n"
    "ex:alice a ex:Person ; ex:name \"Alice\" .\n"
)

SHAPES_TTL = (
    "@prefix ex: <http://example.org/> .\n"
    "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
    "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
    "ex:PersonShape a sh:NodeShape ;\n"
    "  sh:targetClass ex:Person ;\n"
    "  sh:property [\n"
    "    sh:path ex:name ;\n"
    "    sh:minCount 1 ;\n"
    "    sh:minLength 1 ;\n"
    "  ] .\n"
)

HISTORY_ID = "c0000000-0000-4000-8000-000000000001"

HISTORY_ROW = {
    "res": {"type": "uri", "value": "https://kcloudy.ai/ontology/resource/" + HISTORY_ID},
    "workspaceId": {"type": "literal", "value": HISTORY_ID},
    "generatedAt": {"type": "literal", "value": "2026-10-14T00:00:00+00:00"},
    "conforms": {"type": "literal", "value": "false"},
    "violations": {"type": "literal", "value": "2"},
    "warnings": {"type": "literal", "value": "1"},
    "resultCount": {"type": "literal", "value": "3"},
    "checkedTriples": {"type": "literal", "value": "12"},
    "shapeSource": {"type": "literal", "value": "SHARED_SHAPES"},
    "dataSource": {"type": "literal", "value": "APPLICATION_WORKSPACE"},
}

REPORT_JSON = '{"conforms": false, "violations": 2, "quote": "引\\"号"}'


class StubFuseki:
    def __init__(self, data_ttl=DATA_TTL, shapes_ttl=SHAPES_TTL, history_rows=None, report_rows=None):
        self.queries: list[str] = []
        self.raw_queries: list[str] = []
        self.updates: list[str] = []
        self._data_ttl = data_ttl
        self._shapes_ttl = shapes_ttl
        self._history_rows = history_rows or []
        self._report_rows = report_rows or []

    async def query(self, sparql: str):
        self.queries.append(sparql)
        return {"results": {"bindings": list(self._history_rows if "om:workspaceId ?workspaceId" in sparql else self._report_rows)}}

    async def query_raw(self, sparql: str, accept: str) -> str:
        self.raw_queries.append(sparql)
        return self._shapes_ttl if "/graph/shapes" in sparql else self._data_ttl

    async def update(self, sparql: str):
        self.updates.append(sparql)


def make_service(stub: StubFuseki) -> OntologyShaclService:
    return OntologyShaclService(stub)


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
@pytest.mark.asyncio
class TestShaclValidate:
    async def test_conforming_inline_data(self, tenant):
        report = await make_service(StubFuseki()).validate(
            {"content": CONFORMING_TTL, "shapeContent": SHAPES_TTL}
        )
        assert report["conforms"] is True
        assert report["violations"] == 0
        assert report["dataSource"] == "REQUEST_DATA"
        assert report["shapeSource"] == "REQUEST_SHAPE_CONTENT"
        assert report["checkedTriples"] == 2
        assert report["shapeCount"] > 0
        assert report["generatedAt"]

    async def test_violation_captured(self, tenant):
        report = await make_service(StubFuseki()).validate(
            {"content": DATA_TTL, "shapeContent": SHAPES_TTL}
        )
        assert report["conforms"] is False
        assert report["violations"] == 1
        entry = report["results"][0]
        assert entry["severity"] == "Violation"
        assert entry["focusNode"].endswith("alice")
        assert entry["path"].endswith("name")
        assert entry["sourceConstraintComponent"].endswith("MinCountConstraintComponent")

    async def test_workspace_data_and_shared_shapes(self, tenant):
        stub = StubFuseki()
        report = await make_service(stub).validate({})
        assert report["dataSource"] == "APPLICATION_WORKSPACE"
        assert report["shapeSource"] == "SHARED_SHAPES"
        assert len(stub.raw_queries) == 2
        assert "GRAPH <https://kcloudy.ai/ontology/graph/shapes>" in stub.raw_queries[1]

    async def test_shape_artifact_source(self, tenant, monkeypatch):
        async def fake_get_artifact(artifact_id):
            return {"id": artifact_id, "name": "人员形状", "artifactType": "SHACL", "format": "TURTLE", "content": SHAPES_TTL, "updatedAt": "2026-10-14T00:00:00+00:00"}

        monkeypatch.setattr(
            "ontology.services.workspace.shacl_service.ontology_artifact_service.get_artifact",
            fake_get_artifact,
        )
        report = await make_service(StubFuseki()).validate(
            {"content": CONFORMING_TTL, "shapeArtifactId": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"}
        )
        assert report["shapeSource"] == "APPLICATION_ARTIFACT:aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
        assert report["conforms"] is True

    async def test_quality_report_delegates_to_workspace_validate(self, tenant):
        report = await make_service(StubFuseki()).quality_report()
        assert report["dataSource"] == "APPLICATION_WORKSPACE"
        assert report["shapeSource"] == "SHARED_SHAPES"


@pytest.mark.unit
@pytest.mark.asyncio
class TestShaclRecordAndHistory:
    async def test_validate_and_record_persists_history(self, tenant):
        stub = StubFuseki()
        report = await make_service(stub).validate_and_record(
            {"content": DATA_TTL, "shapeContent": SHAPES_TTL}
        )
        assert report["historyId"]
        assert report["historyPersisted"] is True
        assert len(stub.updates) == 1
        update = stub.updates[0]
        assert "INSERT DATA" in update
        assert "om:ShaclValidationReport" in update
        assert 'om:workspaceKind "SHACL_VALIDATION"' in update
        assert f'om:workspaceId "{report["historyId"]}"' in update
        assert 'om:conforms "false"' in update
        assert "om:violations 1" in update
        assert "om:reportJson" in update

    async def test_history_list_maps_rows(self, tenant):
        stub = StubFuseki(history_rows=[HISTORY_ROW])
        items = await make_service(stub).history_list(20)
        assert items == [
            {
                "historyId": HISTORY_ID,
                "generatedAt": "2026-10-14T00:00:00+00:00",
                "conforms": False,
                "violations": 2,
                "warnings": 1,
                "resultCount": 3,
                "checkedTriples": 12,
                "shapeSource": "SHARED_SHAPES",
                "dataSource": "APPLICATION_WORKSPACE",
            }
        ]
        assert "ORDER BY DESC(?generatedAt)" in stub.queries[0]
        assert "LIMIT 20" in stub.queries[0]
        assert "om:ShaclValidationReport" in stub.queries[0]

    async def test_history_get_returns_report_json(self, tenant):
        stub = StubFuseki(report_rows=[{"reportJson": {"type": "literal", "value": REPORT_JSON}}])
        report = await make_service(stub).history_get(HISTORY_ID)
        assert report["conforms"] is False
        assert report["violations"] == 2
        assert report["quote"] == '引"号'
        assert report["historyId"] == HISTORY_ID

    async def test_history_get_missing_maps_404(self, tenant):
        with pytest.raises(EntityNotFoundError, match=HISTORY_ID):
            await make_service(StubFuseki()).history_get(HISTORY_ID)

    async def test_history_get_rejects_non_uuid(self, tenant):
        with pytest.raises(EntityValidationError, match="36 位 UUID"):
            await make_service(StubFuseki()).history_get("h1")
