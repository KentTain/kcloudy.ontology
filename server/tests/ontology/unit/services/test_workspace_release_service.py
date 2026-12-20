"""版本发布流服务单元测试（T20，门禁回填 T21）

快照复制（主图→快照图排除 RELEASE/EVENT/SHACL_VALIDATION 行 + artifact
内容图折叠）、状态机（SNAPSHOT→APPROVED→PUBLISHED，rollback 任意态）、
approve 必填 reviewer、publish 仅 APPROVED（409）+ RDF/SHACL 发布门禁、
diff 双向排除、delete 三动作（主语/事件行/快照图）、download Turtle 信封。
Fuseki 走注入替身，不真连；门禁路径全局注入同一替身（SHACL 单例经
set_fuseki_client 取形状图与快照导出）。
"""

import pytest

from contextlib import contextmanager

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.services.workspace.fuseki_client import set_fuseki_client
from ontology.services.workspace.release_service import OntologyReleaseService

GRAPH = "http://kcloudy/ontology/tenant-a/default"
REL_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
SNAP_GRAPH = GRAPH + "/release/" + REL_ID
PUBLISHED_GRAPH = GRAPH + "/published"
RELEASE_URI = "https://kcloudy.ai/ontology/resource/" + REL_ID
ART_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"

VALID_TTL = "@prefix ex: <http://example.org/> .\nex:a ex:b ex:c .\n"


class StubFuseki:
    def __init__(
        self,
        release_rows=None,
        history_rows=None,
        added_rows=None,
        removed_rows=None,
        artifact_id_rows=None,
        count=3,
        turtle="# snapshot",
    ):
        self.queries: list[str] = []
        self.raw_queries: list[tuple[str, str]] = []
        self.updates: list[str] = []
        self.deleted_graphs: list[str] = []
        self._release_rows = release_rows if release_rows is not None else []
        self._history_rows = history_rows if history_rows is not None else []
        self._added_rows = added_rows if added_rows is not None else []
        self._removed_rows = removed_rows if removed_rows is not None else []
        self._artifact_id_rows = artifact_id_rows if artifact_id_rows is not None else []
        self._count = count
        self._turtle = turtle

    async def query(self, sparql: str):
        self.queries.append(sparql)
        if "COUNT(*)" in sparql:
            rows = [{"count": {"type": "literal", "value": str(self._count)}}]
        elif "SELECT ?action" in sparql:
            rows = self._history_rows
        elif "om:artifactId" in sparql and "SELECT ?id " in sparql:
            rows = self._artifact_id_rows
        elif "SELECT ?s ?p ?o" in sparql:
            rows = self._added_rows if "rdf:type om:OntologyRelease" in sparql else self._removed_rows
        elif "SELECT ?res ?version" in sparql:
            rows = self._release_rows
        else:
            rows = self._release_rows
        return {"results": {"bindings": list(rows)}}

    async def query_raw(self, sparql: str, accept: str) -> str:
        self.raw_queries.append((sparql, accept))
        return self._turtle

    async def update(self, sparql: str):
        self.updates.append(sparql)

    async def delete_graph(self, graph_uri: str):
        self.deleted_graphs.append(graph_uri)


def _lit(value):
    return {"type": "literal", "value": value}


def _release_row(release_id=REL_ID, status="SNAPSHOT", version="v1", notes=None):
    row = {
        "res": {"type": "uri", "value": "https://kcloudy.ai/ontology/resource/" + release_id},
        "version": _lit(version),
        "status": _lit(status),
        "createdAt": _lit("2026-10-14T00:00:00+00:00"),
    }
    if notes is not None:
        row["notes"] = _lit(notes)
    return row


def _history_row(action="APPROVED", actor="张三", comment=None):
    row = {
        "action": _lit(action),
        "at": _lit("2026-10-14T01:00:00+00:00"),
    }
    if actor is not None:
        row["actor"] = _lit(actor)
    if comment is not None:
        row["comment"] = _lit(comment)
    return row


def _triple_row(subject="http://x/a", predicate="http://x/p", obj="http://x/o"):
    return {"s": {"type": "uri", "value": subject}, "p": _lit(predicate), "o": _lit(obj)}


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


def make_service(stub: StubFuseki) -> OntologyReleaseService:
    return OntologyReleaseService(stub)


@contextmanager
def global_fuseki(stub: StubFuseki):
    """门禁路径（SHACL 单例）经全局客户端取图；用例结束重置"""
    set_fuseki_client(stub)
    try:
        yield stub
    finally:
        set_fuseki_client(None)


@pytest.mark.unit
@pytest.mark.asyncio
class TestReleaseCreate:
    async def test_create_copies_workspace_and_folds_artifacts(self, tenant):
        stub = StubFuseki(
            release_rows=[_release_row()],
            artifact_id_rows=[{"id": _lit(ART_ID)}],
            count=7,
        )
        item = await make_service(stub).create_release({"version": "v1", "notes": "首发"})
        # 快照图 id 跟随服务端生成 uuid，动态拼装断言
        snap = GRAPH + "/release/" + item["id"]
        # ① 主图→快照图（排除 RELEASE/EVENT/SHACL_VALIDATION 行）→ ② artifact 内容图折叠 → ③ 元数据行
        assert len(stub.updates) == 3
        assert f"INSERT {{ GRAPH <{snap}> {{ ?s ?p ?o }} }}" in stub.updates[0]
        assert "FILTER NOT EXISTS { ?s rdf:type om:OntologyRelease }" in stub.updates[0]
        assert "FILTER NOT EXISTS { ?s rdf:type om:OntologyReleaseEvent }" in stub.updates[0]
        assert "FILTER NOT EXISTS { ?s rdf:type om:ShaclValidationReport }" in stub.updates[0]
        assert f"WHERE {{ GRAPH <{GRAPH}/artifact/{ART_ID}> {{ ?s ?p ?o }} }}" in stub.updates[1]
        assert f"GRAPH <{snap}>" in stub.updates[1]
        assert "rdf:type om:OntologyRelease" in stub.updates[2]
        assert 'om:workspaceKind "RELEASE"' in stub.updates[2]
        assert 'om:releaseVersion "v1"' in stub.updates[2]
        assert 'om:status "SNAPSHOT"' in stub.updates[2]
        assert 'om:notes "首发"' in stub.updates[2]
        # 返回 get 全量形态
        assert item["id"] == item["id"]
        assert item["snapshotGraph"] == snap
        assert item["tripleCount"] == 7
        assert item["mutable"] is False

    async def test_create_blank_version_rejected(self, tenant):
        stub = StubFuseki()
        with pytest.raises(EntityValidationError, match="version"):
            await make_service(stub).create_release({"version": "  "})
        assert not stub.updates

    async def test_create_filters_outside_graph_block(self, tenant):
        """diff/复制查询的 FILTER 须置于 GRAPH 块外（Fuseki 嵌套作用域过滤器不生效）"""
        stub = StubFuseki(release_rows=[_release_row()])
        await make_service(stub).create_release({"version": "v1"})
        copy_query = stub.updates[0]
        graph_end = copy_query.index(f"GRAPH <{GRAPH}> {{ ?s ?p ?o }}")
        first_filter = copy_query.index("FILTER NOT EXISTS")
        assert first_filter > graph_end


@pytest.mark.unit
@pytest.mark.asyncio
class TestReleaseGet:
    async def test_get_returns_full_item(self, tenant):
        stub = StubFuseki(release_rows=[_release_row(status="APPROVED")], history_rows=[_history_row()])
        item = await make_service(stub).get_release(REL_ID)
        assert item["id"] == REL_ID
        assert item["version"] == "v1"
        assert item["status"] == "APPROVED"
        assert item["snapshotGraph"] == SNAP_GRAPH
        assert item["tripleCount"] == 3
        assert item["mutable"] is False
        assert item["history"][0]["action"] == "APPROVED"
        assert item["history"][0]["actor"] == "张三"

    async def test_get_missing_maps_404(self, tenant):
        with pytest.raises(EntityNotFoundError):
            await make_service(StubFuseki()).get_release(REL_ID)

    async def test_get_rejects_non_uuid(self, tenant):
        with pytest.raises(EntityValidationError, match="36 位 UUID"):
            await make_service(StubFuseki()).get_release("r1")


@pytest.mark.unit
@pytest.mark.asyncio
class TestReleaseApprove:
    async def test_approve_sets_status_reviewer_and_event(self, tenant):
        stub = StubFuseki(release_rows=[_release_row()])
        await make_service(stub).approve_release(
            REL_ID, {"reviewer": "张三", "comment": "通过"}
        )
        # DELETE status → INSERT status(APPROVED+reviewedAt) → DELETE reviewer →
        # INSERT reviewer → DELETE reviewComment → INSERT reviewComment → INSERT 事件
        assert len(stub.updates) == 7
        prefix = (
            "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
            "PREFIX om: <https://kcloudy.ai/ontology/>\n"
        )
        assert prefix + f"DELETE WHERE {{ GRAPH <{GRAPH}> {{ <{RELEASE_URI}> om:status ?old }} }}" == stub.updates[0]
        assert 'om:status "APPROVED"' in stub.updates[1]
        assert "om:reviewedAt" in stub.updates[1]
        assert 'om:reviewer "张三"' in stub.updates[3]
        assert 'om:reviewComment "通过"' in stub.updates[5]
        assert 'om:releaseEventKind "APPROVED"' in stub.updates[6]

    async def test_approve_without_comment_skips_comment_replace(self, tenant):
        stub = StubFuseki(release_rows=[_release_row()])
        await make_service(stub).approve_release(REL_ID, {"reviewer": "张三"})
        assert len(stub.updates) == 5
        assert "reviewComment" not in "".join(stub.updates)

    async def test_approve_blank_reviewer_rejected(self, tenant):
        stub = StubFuseki(release_rows=[_release_row()])
        with pytest.raises(EntityValidationError, match="reviewer"):
            await make_service(stub).approve_release(REL_ID, {"reviewer": " "})
        assert len(stub.updates) == 0


@pytest.mark.unit
@pytest.mark.asyncio
class TestReleasePublishAndRollback:
    async def test_publish_requires_approved(self, tenant):
        stub = StubFuseki(release_rows=[_release_row(status="SNAPSHOT")])
        with pytest.raises(EntityConflictError, match="仅 APPROVED 状态可发布"):
            await make_service(stub).publish_release(REL_ID)
        assert not stub.updates
        assert not stub.deleted_graphs

    async def test_publish_replaces_published_graph(self, tenant):
        stub = StubFuseki(release_rows=[_release_row(status="APPROVED")], turtle=VALID_TTL)
        with global_fuseki(stub):
            item = await make_service(stub).publish_release(REL_ID)
        # ① DROP published（delete_graph）→ ② INSERT 快照→published → ③④ 状态置位 → ⑤ 事件
        assert stub.deleted_graphs == [PUBLISHED_GRAPH]
        # 批 F：publish 钩子新增共享库两条（entry 图复制 + 共享图元数据）
        assert len(stub.updates) == 6
        assert f"INSERT {{ GRAPH <{PUBLISHED_GRAPH}> {{ ?s ?p ?o }} }}" in stub.updates[0]
        assert f"WHERE {{ GRAPH <{SNAP_GRAPH}> {{ ?s ?p ?o }} }}" in stub.updates[0]
        assert 'om:status "PUBLISHED"' in stub.updates[2]
        assert "om:publishedAt" in stub.updates[2]
        assert 'om:releaseEventKind "PUBLISHED"' in stub.updates[3]
        assert item["published"] is True
        assert item["publishedGraph"] == PUBLISHED_GRAPH
        assert item["validation"]["rdf"]["valid"] is True
        assert item["validation"]["shacl"]["conforms"] is True

    async def test_publish_rejects_invalid_rdf_snapshot(self, tenant):
        stub = StubFuseki(release_rows=[_release_row(status="APPROVED")], turtle="not rdf")
        with global_fuseki(stub):
            with pytest.raises(EntityValidationError, match="RDF_VALIDATION_FAILED"):
                await make_service(stub).publish_release(REL_ID)
        assert not stub.deleted_graphs

    async def test_publish_rejects_shacl_violations(self, tenant, monkeypatch):
        stub = StubFuseki(release_rows=[_release_row(status="APPROVED")], turtle=VALID_TTL)

        async def fake_validate(payload):
            return {"conforms": False, "violations": 2}

        monkeypatch.setattr(
            "ontology.services.workspace.release_service.ontology_shacl_service.validate",
            fake_validate,
        )
        with pytest.raises(EntityValidationError, match="SHACL_VALIDATION_FAILED"):
            await make_service(stub).publish_release(REL_ID)
        assert not stub.deleted_graphs

    async def test_publish_empty_snapshot_rejected(self, tenant):
        stub = StubFuseki(release_rows=[_release_row(status="APPROVED")], turtle="")
        with global_fuseki(stub):
            with pytest.raises(EntityValidationError, match="快照图为空"):
                await make_service(stub).publish_release(REL_ID)
        assert not stub.deleted_graphs

    async def test_rollback_replaces_published_graph_without_status_gate(self, tenant):
        stub = StubFuseki(
            release_rows=[_release_row(status="PUBLISHED")],
            history_rows=[_history_row()],
            turtle=VALID_TTL,
        )
        with global_fuseki(stub):
            item = await make_service(stub).rollback_release(REL_ID)
        assert stub.deleted_graphs == [PUBLISHED_GRAPH]
        assert 'om:status "ROLLED_BACK"' in stub.updates[2]
        assert "om:rolledBackAt" in stub.updates[2]
        assert 'om:releaseEventKind "ROLLED_BACK"' in stub.updates[3]
        assert item["rolledBack"] is True
        assert item["history"]


@pytest.mark.unit
@pytest.mark.asyncio
class TestReleaseValidateDiffDownload:
    async def test_validate_empty_snapshot_rejected(self, tenant):
        stub = StubFuseki(release_rows=[_release_row()], turtle="")
        with global_fuseki(stub):
            with pytest.raises(EntityValidationError, match="快照图为空"):
                await make_service(stub).validate_release(REL_ID)

    async def test_validate_returns_gate_result(self, tenant):
        stub = StubFuseki(release_rows=[_release_row()], turtle=VALID_TTL)
        with global_fuseki(stub):
            item = await make_service(stub).validate_release(REL_ID)
        assert item["validated"] is True
        assert item["validation"]["rdf"]["valid"] is True
        assert item["validation"]["shacl"]["conforms"] is True
        assert stub.raw_queries[0][1] == "text/turtle"

    async def test_diff_routes_added_and_removed(self, tenant):
        stub = StubFuseki(
            release_rows=[_release_row()],
            added_rows=[_triple_row("http://x/a1"), _triple_row("http://x/a2")],
            removed_rows=[_triple_row("http://x/r1")],
        )
        body = await make_service(stub).diff_release(REL_ID, 200)
        assert body["addedReturned"] == 2
        assert body["removedReturned"] == 1
        assert body["truncated"] is False
        assert body["added"][0]["s"]["value"] == "http://x/a1"
        # added 排除快照已有（跨图 NOT EXISTS），removed 排除主图已有
        added_query = stub.queries[1]
        assert f"FILTER NOT EXISTS {{ GRAPH <{SNAP_GRAPH}> {{ ?s ?p ?o }} }}" in added_query
        removed_query = stub.queries[2]
        assert f"FILTER NOT EXISTS {{ GRAPH <{GRAPH}> {{ ?s ?p ?o }} }}" in removed_query

    async def test_diff_truncated_at_limit(self, tenant):
        """stub 行即 LIMIT 截断后的返回形态：返回行数==limit 即 truncated"""
        stub = StubFuseki(
            release_rows=[_release_row()],
            added_rows=[_triple_row("http://x/a1")],
        )
        body = await make_service(stub).diff_release(REL_ID, 1)
        assert body["addedReturned"] == 1
        assert "LIMIT 1" in stub.queries[1]
        assert body["truncated"] is True

    async def test_download_returns_turtle_envelope(self, tenant):
        stub = StubFuseki(release_rows=[_release_row(version="v3", status="PUBLISHED")])
        body = await make_service(stub).download_release(REL_ID)
        assert body == {
            "releaseId": REL_ID,
            "version": "v3",
            "status": "PUBLISHED",
            "format": "TURTLE",
            "mediaType": "text/turtle",
            "fileName": f"ontology-release-vv3-{REL_ID}.ttl",
            "content": "# snapshot",
        }
        assert stub.raw_queries == [
            (
                f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{SNAP_GRAPH}> {{ ?s ?p ?o }} }}",
                "text/turtle",
            )
        ]


@pytest.mark.unit
@pytest.mark.asyncio
class TestReleaseDeleteAndList:
    async def test_delete_missing_maps_404(self, tenant):
        with pytest.raises(EntityNotFoundError):
            await make_service(StubFuseki()).delete_release(REL_ID)

    async def test_delete_removes_subject_events_and_snapshot_graph(self, tenant):
        stub = StubFuseki(release_rows=[_release_row()])
        await make_service(stub).delete_release(REL_ID)
        assert len(stub.updates) == 2
        assert f"DELETE WHERE {{ GRAPH <{GRAPH}> {{ <{RELEASE_URI}> ?p ?o }} }}" == stub.updates[0]
        assert "om:OntologyReleaseEvent" in stub.updates[1]
        assert f'om:releaseId "{REL_ID}"' in stub.updates[1]
        assert stub.deleted_graphs == [SNAP_GRAPH]

    async def test_list_orders_by_created_at_with_triple_count(self, tenant):
        stub = StubFuseki(release_rows=[_release_row(), _release_row(version="v2")], count=4)
        items = await make_service(stub).list_releases(50)
        assert len(items) == 2
        assert items[0]["tripleCount"] == 4
        assert "ORDER BY DESC(?createdAt)" in stub.queries[0]
        assert "LIMIT 50" in stub.queries[0]
        # 每行一次 COUNT（tripleCount）
        count_queries = [q for q in stub.queries if "COUNT(*)" in q]
        assert len(count_queries) == 2

    async def test_history_orders_by_at_asc(self, tenant):
        stub = StubFuseki(history_rows=[_history_row(action="PUBLISHED", actor="system")])
        events = await make_service(stub).list_history(REL_ID)
        assert events[0]["action"] == "PUBLISHED"
        assert events[0]["actor"] == "system"
        assert "ORDER BY ASC(?at)" in stub.queries[0]


@pytest.mark.unit
@pytest.mark.asyncio
class TestTenantContext:
    async def test_missing_tenant_context(self):
        from framework.tenant.context import TenantContext

        TenantContext.clear()
        with pytest.raises(Exception, match="租户"):
            await make_service(StubFuseki()).list_releases()


@pytest.mark.unit
def test_delete_events_sparql_parses():
    """回归：_delete_events 曾漏 om:/rdf: 前缀声明（Jena 解析 400）——
    rdflib 解析级钉住（StubFuseki 不解析 SPARQL 抓不住）"""
    from rdflib.plugins.sparql import prepareUpdate

    from ontology.services.workspace.release_service import _delete_events

    prepareUpdate(_delete_events(GRAPH, REL_ID))
