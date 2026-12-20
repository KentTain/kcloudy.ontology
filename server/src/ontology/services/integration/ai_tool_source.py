"""ai inner 接口库工具规格客户端（缺口②：导入事件 → 目录收编）

ontology 收编 ApiToolImported 事件时经 ai inner HTTP 拉取工具的 OpenAPI
导入来源——事件只带 tool_id，规格归 ai 侧（接口库是唯一工具注册面）。
基地址解析：``AI_INNER_BASE`` 环境变量 > 本体 server.port 推导（对齐
hermes adapters/ai_inner_client 先例；ontology 无专属配置段，从简）。

按事件循环缓存客户端（弱引用）：与 hermes 先例同因——跨 loop 复用
连接池会炸，按 loop 隔离既修污染又保留同 loop 内连接复用。
"""

from __future__ import annotations

import asyncio
import os
from typing import Any
from weakref import WeakKeyDictionary

import httpx

_TIMEOUT_SECONDS = 30.0

_clients_by_loop: WeakKeyDictionary[
    asyncio.AbstractEventLoop, httpx.AsyncClient
] = WeakKeyDictionary()


def _default_ai_inner_base() -> str:
    """ai inner 基地址：环境变量 > 本体 server.port 推导。"""
    env_base = os.getenv("AI_INNER_BASE")
    if env_base:
        return env_base.rstrip("/")
    try:
        from framework.configs import get_settings

        return f"http://127.0.0.1:{get_settings().server.port}"
    except Exception:
        return "http://127.0.0.1:8080"


def _shared_http_client() -> httpx.AsyncClient:
    """当前运行事件循环专属客户端（每 loop 独立连接池）。"""
    loop = asyncio.get_running_loop()
    client = _clients_by_loop.get(loop)
    if client is None:
        client = httpx.AsyncClient(base_url=_default_ai_inner_base())
        _clients_by_loop[loop] = client
    return client


def reset_shared_http_client() -> None:
    """测试辅助：清空按 loop 缓存的客户端（下次请求按当前 loop 重建）。"""
    _clients_by_loop.clear()


async def fetch_api_tool_openapi(tenant_id: str, tool_id: str) -> dict[str, Any]:
    """拉取工具 OpenAPI 导入来源：``{code, name, url, schema, schema_type}``。

    X-Tenant-Id 贯通（ai 侧按租户 fail-closed，跨租户 tool_id 404）；
    响应按 ApiResponse 包络解包，非 200 抛 RuntimeError（消费方吞掉放弃）。
    """
    client = _shared_http_client()
    path = f"/ai/inner/v1/tool-bus/tools/{tool_id}/openapi"
    try:
        response = await client.get(
            path, headers={"X-Tenant-Id": tenant_id}, timeout=_TIMEOUT_SECONDS
        )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"ai inner 接口不可达（{path}）：{exc}") from exc
    if response.status_code == 404:
        raise RuntimeError(f"工具不存在或无导入来源（{path}）")
    if response.status_code >= 400:
        raise RuntimeError(
            f"ai inner 接口失败（{path}）：HTTP {response.status_code} {response.text[:200]}"
        )
    body = response.json()
    if isinstance(body, dict) and body.get("code") not in (200, 0, None):
        raise RuntimeError(f"ai inner 接口业务失败（{path}）：{body.get('msg')}")
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        raise RuntimeError(f"ai inner 接口返回异常（{path}）：缺少 data")
    return data
