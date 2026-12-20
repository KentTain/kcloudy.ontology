"""Fuseki 工作区持久图客户端（③ 层存储，SPARQL Protocol 直连）"""

from typing import Any, Protocol

import httpx

from framework.configs import get_settings

# 服务端 assembler 已设 arq:queryTimeout/updateTimeout=50s，客户端超时须大于服务端
_TIMEOUT = 60


def _fuseki_config() -> tuple[str, str, str, str]:
    """(base_url, username, password, dataset)，配置缺省回落本地开发默认值"""
    settings = get_settings()
    ontology_cfg = getattr(settings, "ontology", None)
    base = getattr(ontology_cfg, "fuseki_base_url", None) or "http://127.0.0.1:3030"
    username = getattr(ontology_cfg, "fuseki_username", None) or "kcloudy"
    password = getattr(ontology_cfg, "fuseki_password", None) or "kcloudy-secret"
    dataset = getattr(ontology_cfg, "fuseki_dataset", None) or "kcloudy"
    return base, username, password, dataset


class FusekiClient(Protocol):
    """工作区持久图协议"""

    async def query(self, sparql: str) -> dict[str, Any]:
        ...

    async def query_raw(self, sparql: str, accept: str) -> str:
        """图结果查询（CONSTRUCT 等非 bindings 形态，按 Accept 返回序列化原文）"""
        ...

    async def update(self, sparql: str) -> None:
        ...

    async def put_graph(self, graph_uri: str, ttl: str, content_type: str = "text/turtle") -> None:
        ...

    async def delete_graph(self, graph_uri: str) -> None:
        ...

    async def ping(self) -> bool:
        ...


class HttpxFusekiClient:
    """默认实现：SPARQL Protocol + Graph Store Protocol

    连接池：实例级共享 AsyncClient（每请求新建客户端的 trust_env 代理探测 +
    连接握手开销单发 ~0.7s，建模页一次图投影 5-6 发查询即触前端 10s 超时）。
    客户端按事件循环绑定缓存，跨 loop（测试等场景）自动重建。
    """

    def __init__(self) -> None:
        self._http: httpx.AsyncClient | None = None
        self._loop_id: int | None = None

    def _client(self) -> httpx.AsyncClient:
        import asyncio

        loop = asyncio.get_running_loop()
        if self._http is None or self._http.is_closed or self._loop_id != id(loop):
            _, username, password, _ = _fuseki_config()
            self._http = httpx.AsyncClient(
                timeout=_TIMEOUT,
                auth=(username, password),
                # 本地 Fuseki 直连，禁用环境代理探测（trust_env 默认逐请求解析）
                trust_env=False,
            )
            self._loop_id = id(loop)
        return self._http

    async def query(self, sparql: str) -> dict[str, Any]:
        base, _, _, dataset = _fuseki_config()
        response = await self._client().post(
            f"{base}/{dataset}/sparql",
            data={"query": sparql},
            headers={"Accept": "application/sparql-results+json"},
        )
        response.raise_for_status()
        return response.json()

    async def query_raw(self, sparql: str, accept: str) -> str:
        base, _, _, dataset = _fuseki_config()
        response = await self._client().post(
            f"{base}/{dataset}/sparql",
            data={"query": sparql},
            headers={"Accept": accept},
        )
        response.raise_for_status()
        return response.text

    async def update(self, sparql: str) -> None:
        base, _, _, dataset = _fuseki_config()
        response = await self._client().post(
            f"{base}/{dataset}/update",
            data={"update": sparql},
        )
        response.raise_for_status()

    async def put_graph(
        self, graph_uri: str, ttl: str, content_type: str = "text/turtle"
    ) -> None:
        # Jena GSP 的 graph 参数仅收 http/https URI（urn: 报 Bad URI）
        base, _, _, dataset = _fuseki_config()
        response = await self._client().put(
            f"{base}/{dataset}/data",
            params={"graph": graph_uri},
            content=ttl,
            headers={"Content-Type": content_type},
        )
        response.raise_for_status()

    async def delete_graph(self, graph_uri: str) -> None:
        base, _, _, dataset = _fuseki_config()
        response = await self._client().delete(
            f"{base}/{dataset}/data",
            params={"graph": graph_uri},
        )
        # 删除不存在的图 = 幂等 no-op（GSP 返回 404），不视为错误
        if response.status_code == 404:
            return
        response.raise_for_status()

    async def ping(self) -> bool:
        base, _, _, _ = _fuseki_config()
        try:
            response = await self._client().get(f"{base}/$/ping")
            return response.status_code == 200
        except httpx.HTTPError:
            return False


_client: FusekiClient | None = None


def get_fuseki_client() -> FusekiClient:
    """当前持久图客户端（测试可注入替身）"""
    global _client
    if _client is None:
        _client = HttpxFusekiClient()
    return _client


def set_fuseki_client(client: FusekiClient | None) -> None:
    """注入/重置持久图客户端"""
    global _client
    _client = client
