"""本体文件库服务单元测试（T19）

工件元数据三元组（om:OntologyArtifact + om:sourceContent）、GSP PUT 解析入
内容图（按格式 Content-Type；失败回滚元数据行抛 400）、版本快照（更新前落
不可变 om:OntologyArtifactVersion 行）、乐观版本（409）、删除清历史行与内容
图、download 文件名/媒体类型映射。Fuseki 走注入替身，不真连。
"""

import httpx
import pytest

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.artifact_service import OntologyArtifactService

GRAPH = "http://kcloudy/ontology/tenant-a/default"
CONTENT_GRAPH = GRAPH + "/artifact/" + "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
ART_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


class StubFuseki:
    def __init__(self, artifact_rows=None, version_rows=None, history_rows=None, put_error=None):
        self.queries: list[str] = []
        self.updates: list[str] = []
        self.puts: list[tuple[str, str, str]] = []
        self.deleted_graphs: list[str] = []
        self._artifact_rows = artifact_rows if artifact_rows is not None else []
        self._version_rows = version_rows if version_rows is not None else []
        self._history_rows = history_rows if history_rows is not None else []
        self._put_error = put_error

    async def query(self, sparql: str):
        self.queries.append(sparql)
        if "SELECT ?id ?name" in sparql:
            rows = self._artifact_rows
        elif "om:OntologyArtifactVersion" in sparql:
            rows = self._version_rows if "sourceContent" in sparql else self._history_rows
        else:
            rows = self._artifact_rows
        return {"results": {"bindings": list(rows)}}

    async def update(self, sparql: str):
        self.updates.append(sparql)

    async def put_graph(self, graph_uri: str, content: str, content_type: str = "text/turtle"):
        if self._put_error is not None:
            raise self._put_error
        self.puts.append((graph_uri, content, content_type))

    async def delete_graph(self, graph_uri: str):
        self.deleted_graphs.append(graph_uri)


def _lit(value):
    return {"type": "literal", "value": value}


def _artifact_row(artifact_id=ART_ID, name="订单本体", fmt="TURTLE", version=2):
    row = {
        "id": _lit(artifact_id),
        "artifactType": _lit("ONTOLOGY"),
        "format": _lit(fmt),
        "version": _lit(str(version)),
        "updatedAt": _lit("2026-10-14T00:00:00+00:00"),
        "content": _lit("<a> <b> <c> ."),
    }
    if name is not None:
        row["name"] = _lit(name)
    return row


def _version_row(version=1, fmt="TURTLE", with_content=True):
    row = {
        "artifactId": _lit(ART_ID),
        "format": _lit(fmt),
        "version": _lit(str(version)),
        "updatedAt": _lit("2026-10-13T00:00:00+00:00"),
    }
    if with_content:
        row["content"] = _lit("<old> <p> <o> .")
    return row


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


def make_service(stub: StubFuseki) -> OntologyArtifactService:
    return OntologyArtifactService(stub)


@pytest.mark.unit
@pytest.mark.asyncio
class TestArtifactCrud:
    async def test_create_inserts_metadata_and_parses_into_content_graph(self, tenant):
        stub = StubFuseki()
        item = await make_service(stub).create_artifact(
            {"name": "订单本体", "artifactType": "ONTOLOGY", "format": "TURTLE", "content": "<a> <b> <c> ."}
        )
        assert item["version"] == 1
        assert item["name"] == "订单本体"
        assert len(stub.updates) == 1
        body = stub.updates[0]
        assert f"GRAPH <{GRAPH}>" in body
        assert "rdf:type om:OntologyArtifact" in body
        assert 'om:workspaceKind "ARTIFACT"' in body
        assert "om:version 1" in body
        assert "om:sourceContent \"<a> <b> <c> .\"" in body
        # 解析入内容图（内容图 id 跟随服务端生成 uuid）：按格式带 Content-Type
        assert stub.puts == [(GRAPH + "/artifact/" + item["id"], "<a> <b> <c> .", "text/turtle")]

    async def test_create_escapes_newlines_in_content(self, tenant):
        stub = StubFuseki()
        await make_service(stub).create_artifact(
            {"format": "TURTLE", "content": '<a> <rdfs:label> "行一\n行二\t缩进" .'}
        )
        assert '\\n' in stub.updates[0]
        assert "\n行二" not in stub.updates[0]
        assert "\\t缩进" in stub.updates[0]

    async def test_create_rejects_unknown_format(self, tenant):
        stub = StubFuseki()
        with pytest.raises(EntityValidationError, match="format 须为"):
            await make_service(stub).create_artifact({"format": "RDFJSON", "content": "{}"})
        assert not stub.updates

    async def test_create_rejects_blank_content(self, tenant):
        stub = StubFuseki()
        with pytest.raises(EntityValidationError, match="content"):
            await make_service(stub).create_artifact({"content": "   "})
        assert not stub.updates

    async def test_create_put_failure_rolls_back_metadata(self, tenant):
        stub = StubFuseki(put_error=httpx.HTTPError("400 Bad Request"))
        with pytest.raises(EntityValidationError, match="不是合法的 TURTLE"):
            await make_service(stub).create_artifact({"content": "broken"})
        assert len(stub.updates) == 2
        assert "INSERT DATA" in stub.updates[0]
        assert "DELETE WHERE" in stub.updates[1]

    async def test_create_jsonld_uses_media_type(self, tenant):
        stub = StubFuseki()
        await make_service(stub).create_artifact(
            {"format": "JSONLD", "content": '{"@id": "http://x"}'}
        )
        assert stub.puts[0][2] == "application/ld+json"

    async def test_get_returns_item(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row()])
        item = await make_service(stub).get_artifact(ART_ID)
        assert item["id"] == ART_ID
        assert item["name"] == "订单本体"
        assert item["version"] == 2
        assert item["content"] == "<a> <b> <c> ."

    async def test_get_missing_maps_404(self, tenant):
        with pytest.raises(EntityNotFoundError):
            await make_service(StubFuseki()).get_artifact(ART_ID)

    async def test_get_rejects_non_uuid(self, tenant):
        with pytest.raises(EntityValidationError, match="36 位 UUID"):
            await make_service(StubFuseki()).get_artifact("a1")

    async def test_list_orders_by_updated_at(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row()])
        await make_service(stub).list_artifacts()
        assert "ORDER BY DESC(?updatedAt)" in stub.queries[0]
        assert "om:sourceContent" not in stub.queries[0]


@pytest.mark.unit
@pytest.mark.asyncio
class TestArtifactUpdate:
    async def test_version_conflict(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row(version=2)])
        with pytest.raises(EntityConflictError, match="版本冲突"):
            await make_service(stub).update_artifact(
                ART_ID,
                {"name": "x", "artifactType": "ONTOLOGY", "format": "TURTLE", "content": "c", "expectedVersion": 1},
            )

    async def test_update_snapshots_then_rewrites(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row(version=2)])
        item = await make_service(stub).update_artifact(
            ART_ID,
            {
                "name": "新名",
                "artifactType": "ONTOLOGY",
                "format": "RDFXML",
                "content": "<a/>",
                "expectedVersion": 2,
            },
        )
        assert item["version"] == 3
        # ① 快照 INSERT（不可变历史行）→ ② PUT 新格式（puts）→ ③ DELETE 旧主语 → ④ INSERT 新版本
        assert len(stub.updates) == 3
        assert "om:OntologyArtifactVersion" in stub.updates[0]
        assert "om:version 2" in stub.updates[0]
        assert stub.puts == [(CONTENT_GRAPH, "<a/>", "application/rdf+xml")]
        assert f"DELETE WHERE {{ GRAPH <{GRAPH}> {{ <https://kcloudy.ai/ontology/resource/{ART_ID}> ?p ?o }} }}" == stub.updates[1]
        assert "om:version 3" in stub.updates[2]

    async def test_update_blank_name_keeps_old(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row(version=1, name="旧名")])
        item = await make_service(stub).update_artifact(
            ART_ID,
            {"artifactType": "ONTOLOGY", "format": "TURTLE", "content": "c", "expectedVersion": 1},
        )
        assert item["name"] == "旧名"

    async def test_update_put_failure_rolls_back_snapshot(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row(version=1)], put_error=httpx.HTTPError("400"))
        with pytest.raises(EntityValidationError, match="不是合法的 TURTLE"):
            await make_service(stub).update_artifact(
                ART_ID,
                {"format": "TURTLE", "content": "broken", "expectedVersion": 1},
            )
        # 快照行回滚，旧主语保留
        assert len(stub.updates) == 2
        assert "om:OntologyArtifactVersion" in stub.updates[0]
        assert "DELETE WHERE" in stub.updates[1]
        assert "om:version 2" not in "".join(stub.updates)


@pytest.mark.unit
@pytest.mark.asyncio
class TestArtifactDeleteAndHistory:
    async def test_delete_missing_maps_404(self, tenant):
        with pytest.raises(EntityNotFoundError):
            await make_service(StubFuseki()).delete_artifact(ART_ID)

    async def test_delete_removes_subject_history_and_content_graph(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row()])
        await make_service(stub).delete_artifact(ART_ID)
        assert len(stub.updates) == 2
        assert "DELETE WHERE" in stub.updates[0]
        assert "om:OntologyArtifactVersion" in stub.updates[1]
        assert stub.deleted_graphs == [CONTENT_GRAPH]

    async def test_history_orders_by_version_desc(self, tenant):
        stub = StubFuseki(history_rows=[_version_row(version=2, with_content=False)])
        items = await make_service(stub).list_history(ART_ID)
        assert items[0]["version"] == 2
        assert "ORDER BY DESC(?version)" in stub.queries[0]
        assert "sourceContent" not in stub.queries[0]

    async def test_get_version_returns_content(self, tenant):
        stub = StubFuseki(version_rows=[_version_row(version=1)])
        item = await make_service(stub).get_version(ART_ID, 1)
        assert item["content"] == "<old> <p> <o> ."
        assert item["version"] == 1

    async def test_get_version_missing_maps_404(self, tenant):
        with pytest.raises(EntityNotFoundError):
            await make_service(StubFuseki()).get_version(ART_ID, 9)


@pytest.mark.unit
@pytest.mark.asyncio
class TestArtifactDownload:
    async def test_download_current_uses_name_and_format(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row(fmt="RDFXML")])
        body = await make_service(stub).download_artifact(ART_ID)
        assert body == {
            "fileName": "订单本体.rdf",
            "mediaType": "application/rdf+xml",
            "content": "<a> <b> <c> .",
        }

    async def test_download_without_name_falls_back_to_id(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row(name=None)])
        body = await make_service(stub).download_artifact(ART_ID)
        assert body["fileName"] == f"{ART_ID}.ttl"
        assert body["mediaType"] == "text/turtle"

    async def test_download_specific_version_uses_version_row(self, tenant):
        stub = StubFuseki(
            artifact_rows=[_artifact_row(fmt="TURTLE")],
            version_rows=[_version_row(version=1, fmt="NTRIPLES")],
        )
        body = await make_service(stub).download_artifact(ART_ID, 1)
        assert body["fileName"] == "订单本体.nt"
        assert body["mediaType"] == "application/n-triples"
        assert body["content"] == "<old> <p> <o> ."

    async def test_download_missing_version_maps_404(self, tenant):
        stub = StubFuseki(artifact_rows=[_artifact_row()], version_rows=[])
        with pytest.raises(EntityNotFoundError):
            await make_service(stub).download_artifact(ART_ID, 9)


@pytest.mark.unit
@pytest.mark.asyncio
class TestTenantContext:
    async def test_missing_tenant_context(self):
        from framework.tenant.context import TenantContext

        TenantContext.clear()
        with pytest.raises(TenantContextMissingError):
            await make_service(StubFuseki()).list_artifacts()


@pytest.mark.unit
def test_delete_versions_sparql_parses():
    """回归：_delete_versions 曾漏 om:/rdf: 前缀声明（Jena 解析 400）——
    rdflib 解析级钉住（StubFuseki 不解析 SPARQL 抓不住）"""
    from rdflib.plugins.sparql import prepareUpdate

    from ontology.services.workspace.artifact_service import _delete_versions

    prepareUpdate(_delete_versions(GRAPH, ART_ID))
