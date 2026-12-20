"""Fuseki 工作区持久图客户端单元测试"""

import httpx
import pytest

import ontology.services.workspace.fuseki_client as fc
from ontology.services.workspace.fuseki_client import (
    HttpxFusekiClient,
    get_fuseki_client,
    set_fuseki_client,
)

BASE = "http://fuseki-test:3030"


@pytest.fixture(autouse=True)
def _reset_singleton(monkeypatch):
    set_fuseki_client(None)
    # 请求类用例统一打到 BASE，配置读取语义由 TestConfigAndInjection 单独验证
    class OntologyCfg:
        fuseki_base_url = BASE
        fuseki_username = "kcloudy"
        fuseki_password = "kcloudy-secret"
        fuseki_dataset = "kcloudy"

    class Settings:
        ontology = OntologyCfg()

    monkeypatch.setattr(fc, "get_settings", lambda: Settings())
    yield
    set_fuseki_client(None)


_REAL_ASYNC_CLIENT = httpx.AsyncClient


def _transport_client_factory(handler):
    """用 MockTransport 替换 AsyncClient（fc.httpx 即全局 httpx 模块，须避开替身自身）"""

    def factory(**kwargs):
        return _REAL_ASYNC_CLIENT(transport=httpx.MockTransport(handler), **kwargs)

    return factory


@pytest.mark.unit
class TestHttpxFusekiClient:
    async def test_query_posts_sparql_json(self, monkeypatch):
        requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"results": {"bindings": []}})

        monkeypatch.setattr(fc.httpx, "AsyncClient", _transport_client_factory(handler))
        result = await HttpxFusekiClient().query("SELECT * WHERE { ?s ?p ?o }")

        assert result == {"results": {"bindings": []}}
        request = requests[0]
        assert request.method == "POST"
        assert str(request.url) == f"{BASE}/kcloudy/sparql"
        assert request.headers["Accept"] == "application/sparql-results+json"
        assert "query=SELECT" in request.content.decode()

    async def test_update_posts_form(self, monkeypatch):
        requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(204)

        monkeypatch.setattr(fc.httpx, "AsyncClient", _transport_client_factory(handler))
        await HttpxFusekiClient().update("INSERT DATA { GRAPH <urn:g> { <urn:s> <urn:p> 1 } }")

        request = requests[0]
        assert request.method == "POST"
        assert str(request.url) == f"{BASE}/kcloudy/update"
        assert "update=INSERT" in request.content.decode()

    async def test_put_graph_uses_graph_store(self, monkeypatch):
        requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(201)

        monkeypatch.setattr(fc.httpx, "AsyncClient", _transport_client_factory(handler))
        ttl = "<urn:s> <urn:p> <urn:o> ."
        await HttpxFusekiClient().put_graph("urn:kcloudy:t1:app1", ttl)

        request = requests[0]
        assert request.method == "PUT"
        assert str(request.url) == f"{BASE}/kcloudy/data?graph=urn%3Akcloudy%3At1%3Aapp1"
        assert request.headers["Content-Type"] == "text/turtle"
        assert request.content.decode() == ttl

    async def test_delete_graph(self, monkeypatch):
        requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200)

        monkeypatch.setattr(fc.httpx, "AsyncClient", _transport_client_factory(handler))
        await HttpxFusekiClient().delete_graph("urn:kcloudy:t1:app1")

        request = requests[0]
        assert request.method == "DELETE"
        assert str(request.url) == f"{BASE}/kcloudy/data?graph=urn%3Akcloudy%3At1%3Aapp1"

    async def test_ping_ok(self, monkeypatch):
        def handler(request: httpx.Request) -> httpx.Response:
            assert str(request.url) == f"{BASE}/$/ping"
            return httpx.Response(200)

        monkeypatch.setattr(fc.httpx, "AsyncClient", _transport_client_factory(handler))
        assert await HttpxFusekiClient().ping() is True

    async def test_ping_down_returns_false(self, monkeypatch):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("refused")

        monkeypatch.setattr(fc.httpx, "AsyncClient", _transport_client_factory(handler))
        assert await HttpxFusekiClient().ping() is False

    async def test_query_raises_on_http_error(self, monkeypatch):
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401)

        monkeypatch.setattr(fc.httpx, "AsyncClient", _transport_client_factory(handler))
        with pytest.raises(httpx.HTTPStatusError):
            await HttpxFusekiClient().query("SELECT 1")


@pytest.mark.unit
class TestConfigAndInjection:
    async def test_config_defaults(self, monkeypatch):
        monkeypatch.setattr(fc, "get_settings", lambda: object())
        base, username, password, dataset = fc._fuseki_config()
        assert base == "http://127.0.0.1:3030"
        assert username == "kcloudy"
        assert password == "kcloudy-secret"
        assert dataset == "kcloudy"

    async def test_config_from_ontology_section(self, monkeypatch):
        class OntologyCfg:
            fuseki_base_url = "http://fuseki.internal:3030"
            fuseki_username = "svc"
            fuseki_password = "pw"
            fuseki_dataset = "prod"

        class Settings:
            ontology = OntologyCfg()

        monkeypatch.setattr(fc, "get_settings", lambda: Settings())
        base, username, password, dataset = fc._fuseki_config()
        assert base == "http://fuseki.internal:3030"
        assert username == "svc"
        assert password == "pw"
        assert dataset == "prod"

    def test_injection_roundtrip(self):
        class StubClient:
            pass

        stub = StubClient()
        set_fuseki_client(stub)
        assert get_fuseki_client() is stub
        set_fuseki_client(None)
        assert isinstance(get_fuseki_client(), HttpxFusekiClient)
