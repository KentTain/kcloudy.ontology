"""应用图投影 scope 单元测试（双中心差异补齐批 A2/A3/A5）

三档投影（workspace/application/all）、source 标记、引用闭包、
unresolved/omitted/sourceTruncated、旧默认回归。Fuseki 走注入替身。
"""

import re

import pytest

from ontology.common.exceptions import EntityValidationError
from ontology.services.workspace import application_service as application_service_module
from ontology.services.workspace.application_service import OntologyApplicationService
from ontology.services.workspace.graph_naming import shared_entry_graph, workspace_graph
from ontology.services.workspace.shared_library_service import ontology_shared_library_service

TENANT = "tenant-a"
APP = "app1"
WS_GRAPH = workspace_graph(TENANT, APP)
ENTRY_ID = "33333333-3333-4333-8333-333333333333"
ENTRY_GRAPH = shared_entry_graph(ENTRY_ID)

SHARED_CLASS_URI = "https://kcloudy.ai/ontology/resource/sc1"
UNKNOWN_URI = "https://kcloudy.ai/ontology/resource/ghost"


def _lit(value):
    return {"type": "literal", "value": value}


def _uri(value):
    return {"type": "uri", "value": value}


def _class_binding(graph, res, entity_id, name, label, parents=()):
    row = {
        "g": _uri(graph),
        "res": _uri(res),
        "id": _lit(entity_id),
        "name": _lit(name),
        "label": _lit(label),
    }
    if parents:
        row["ref"] = _uri(parents[0])
    return row


def _property_binding(graph, res, entity_id, name, label, domain=None, range_=None):
    row = {
        "g": _uri(graph),
        "res": _uri(res),
        "id": _lit(entity_id),
        "name": _lit(name),
        "label": _lit(label),
    }
    if domain is not None:
        row["ref"] = _uri(domain)
    if range_ is not None:
        row["ref2"] = _uri(range_)
    return row


def _individual_binding(graph, res, entity_id, name, label, classes=()):
    row = {
        "g": _uri(graph),
        "res": _uri(res),
        "id": _lit(entity_id),
        "name": _lit(name),
        "label": _lit(label),
    }
    for i, cls in enumerate(classes):
        row["ref" if i == 0 else f"ref{i + 1}"] = _uri(cls)
    return row


class StubFuseki:
    """按 (graph, kind) 注册绑定行；COUNT 由行数聚合；entryId 查询单独分发"""

    def __init__(self):
        self.queries: list[str] = []
        self._rows: dict[tuple[str, str], list[dict]] = {}
        self.entry_bindings: list[dict] = []

    def add(self, graph, kind, rows):
        self._rows.setdefault((graph, kind), []).extend(rows)

    async def query(self, sparql):
        self.queries.append(sparql)
        if "?entryId ?sourceTenant" in sparql or "SELECT ?entryId" in sparql:
            return {"results": {"bindings": list(self.entry_bindings)}}
        kind = re.search(r'om:workspaceKind "(\w+)"', sparql).group(1)
        values = re.search(r"VALUES \?g \{ ([^}]*) \}", sparql)
        graphs = re.findall(r"<([^>]+)>", values.group(1)) if values else []
        if "COUNT(DISTINCT" in sparql:
            count = sum(len(self._rows.get((g, kind), [])) for g in graphs)
            return {"results": {"bindings": [{"count": {"value": str(count)}}]}}
        bindings: list[dict] = []
        for graph in graphs:
            bindings.extend(self._rows.get((graph, kind), []))
        return {"results": {"bindings": bindings}}


def _service(monkeypatch, stub: StubFuseki) -> OntologyApplicationService:
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id(TENANT)
    monkeypatch.setattr(application_service_module, "get_fuseki_client", lambda: stub)
    ontology_shared_library_service._client = stub
    service = OntologyApplicationService()

    async def fake_get_row(session, name):
        return None

    monkeypatch.setattr(service, "get_application_row", fake_get_row)
    return service


@pytest.fixture(autouse=True)
def _restore_shared_client():
    yield
    ontology_shared_library_service._client = None
    from framework.tenant.context import TenantContext

    TenantContext.clear()


@pytest.mark.unit
@pytest.mark.asyncio
class TestGraphScope:
    async def test_workspace_scope_ignores_shared(self, monkeypatch):
        stub = StubFuseki()
        stub.add(WS_GRAPH, "CLASS", [_class_binding(WS_GRAPH, "https://x/ws1", "ws1", "WsClass", "工作区类", parents=(SHARED_CLASS_URI,))])
        stub.add(ENTRY_GRAPH, "CLASS", [_class_binding(ENTRY_GRAPH, SHARED_CLASS_URI, "sc1", "SharedClass", "共享类")])
        service = _service(monkeypatch, stub)

        result = await service.application_graph(None, APP, scope="workspace")

        uris = {node["uri"] for node in result["graph"]["nodes"]}
        assert uris == {"https://x/ws1"}
        assert result["graph"]["nodes"][0]["source"] == "workspace"
        assert result["unresolvedReferences"] == [
            {"uri": SHARED_CLASS_URI, "status": "outsideAvailableVocabulary"}
        ]
        assert not any(ENTRY_GRAPH in query for query in stub.queries)

    async def test_application_scope_closure_pulls_shared_ancestors(self, monkeypatch):
        stub = StubFuseki()
        stub.add(WS_GRAPH, "CLASS", [_class_binding(WS_GRAPH, "https://x/ws1", "ws1", "WsClass", "工作区类", parents=(SHARED_CLASS_URI,))])
        stub.add(ENTRY_GRAPH, "CLASS", [_class_binding(ENTRY_GRAPH, SHARED_CLASS_URI, "sc1", "SharedClass", "共享类")])
        stub.entry_bindings = [{"entryId": _lit(ENTRY_ID)}]
        service = _service(monkeypatch, stub)

        result = await service.application_graph(None, APP, scope="application")

        nodes = {node["uri"]: node for node in result["graph"]["nodes"]}
        assert nodes[SHARED_CLASS_URI]["source"] == "shared"
        assert nodes["https://x/ws1"]["source"] == "workspace"
        relations = {(edge["source"], edge["relation"]) for edge in result["graph"]["edges"]}
        assert ("https://x/ws1", "subClassOf") in relations
        assert result["sourceTruncated"] is False
        assert result["countsExact"] is True

    async def test_all_scope_includes_unrefenced_shared(self, monkeypatch):
        stub = StubFuseki()
        stub.add(WS_GRAPH, "CLASS", [_class_binding(WS_GRAPH, "https://x/ws1", "ws1", "WsClass", "工作区类")])
        stub.add(ENTRY_GRAPH, "CLASS", [_class_binding(ENTRY_GRAPH, SHARED_CLASS_URI, "sc1", "SharedClass", "共享类")])
        stub.entry_bindings = [{"entryId": _lit(ENTRY_ID)}]
        service = _service(monkeypatch, stub)

        excluded = await service.application_graph(None, APP, scope="application")
        assert SHARED_CLASS_URI not in {node["uri"] for node in excluded["graph"]["nodes"]}

        included = await service.application_graph(None, APP, scope="all")
        assert SHARED_CLASS_URI in {node["uri"] for node in included["graph"]["nodes"]}

    async def test_data_mode_individuals_reference_shared_class(self, monkeypatch):
        stub = StubFuseki()
        stub.add(WS_GRAPH, "INDIVIDUAL", [_individual_binding(WS_GRAPH, "https://x/ind1", "ind1", "实例一", "实例一", classes=(SHARED_CLASS_URI,))])
        stub.add(ENTRY_GRAPH, "CLASS", [_class_binding(ENTRY_GRAPH, SHARED_CLASS_URI, "sc1", "SharedClass", "共享类")])
        stub.entry_bindings = [{"entryId": _lit(ENTRY_ID)}]
        service = _service(monkeypatch, stub)

        result = await service.application_graph(None, APP, scope="application", mode="data")

        uris = {node["uri"] for node in result["graph"]["nodes"]}
        assert SHARED_CLASS_URI in uris
        kinds = {node["uri"]: node["kind"] for node in result["graph"]["nodes"]}
        assert kinds[SHARED_CLASS_URI] == "CLASS"

    async def test_unresolved_reference_reported_once(self, monkeypatch):
        stub = StubFuseki()
        stub.add(WS_GRAPH, "CLASS", [_class_binding(WS_GRAPH, "https://x/ws1", "ws1", "WsClass", "工作区类", parents=(UNKNOWN_URI,))])
        stub.add(WS_GRAPH, "PROPERTY", [_property_binding(WS_GRAPH, "https://x/pr1", "pr1", "pr", "属性", domain=UNKNOWN_URI)])
        service = _service(monkeypatch, stub)

        result = await service.application_graph(None, APP, scope="workspace")

        assert result["unresolvedReferences"] == [
            {"uri": UNKNOWN_URI, "status": "outsideAvailableVocabulary"}
        ]

    async def test_source_truncated_flags_counts_inexact(self, monkeypatch):
        monkeypatch.setattr(application_service_module, "SOURCE_ROW_LIMIT", 1)
        stub = StubFuseki()
        stub.add(WS_GRAPH, "CLASS", [_class_binding(WS_GRAPH, "https://x/ws1", "ws1", "WsClass", "工作区类")])
        stub.add(ENTRY_GRAPH, "CLASS", [
            _class_binding(ENTRY_GRAPH, SHARED_CLASS_URI, "sc1", "SharedClass", "共享类"),
            _class_binding(ENTRY_GRAPH, "https://kcloudy.ai/ontology/resource/sc2", "sc2", "Shared2", "共享类2"),
        ])
        stub.entry_bindings = [{"entryId": _lit(ENTRY_ID)}]
        service = _service(monkeypatch, stub)

        result = await service.application_graph(None, APP, scope="all")
        assert result["sourceTruncated"] is True
        assert result["countsExact"] is False

    async def test_default_scope_is_application(self, monkeypatch):
        stub = StubFuseki()
        stub.add(WS_GRAPH, "CLASS", [_class_binding(WS_GRAPH, "https://x/ws1", "ws1", "WsClass", "工作区类")])
        stub.add(WS_GRAPH, "PROPERTY", [_property_binding(WS_GRAPH, "https://x/pr1", "pr1", "pr", "属性")])
        service = _service(monkeypatch, stub)

        result = await service.application_graph(None, APP)
        assert result["scope"] == "application"
        assert result["mode"] == "model"
        assert {node["kind"] for node in result["graph"]["nodes"]} == {"CLASS", "PROPERTY"}

    async def test_invalid_scope_rejected(self, monkeypatch):
        service = _service(monkeypatch, StubFuseki())
        with pytest.raises(EntityValidationError):
            await service.application_graph(None, APP, scope="bogus")
