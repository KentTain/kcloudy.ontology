"""ai_tool_source 客户端单元测试（缺口②：规格拉取链）"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from ontology.services.integration import ai_tool_source


def _client_mock(status_code: int, json_body: dict | None = None, text: str = ""):
    return SimpleNamespace(
        get=AsyncMock(
            return_value=SimpleNamespace(
                status_code=status_code,
                json=lambda: json_body,
                text=text,
            )
        )
    )


@pytest.mark.asyncio
class TestFetchApiToolOpenapi:
    async def test_unwraps_envelope_and_returns_data(self):
        client = _client_mock(200, {"code": 200, "data": {"code": "demo", "schema": "{}"}})
        with patch.object(ai_tool_source, "_shared_http_client", return_value=client):
            data = await ai_tool_source.fetch_api_tool_openapi("tenant-1", "tool-1")

        assert data == {"code": "demo", "schema": "{}"}
        client.get.assert_awaited_once()
        request = client.get.await_args
        assert request.args[0] == "/ai/inner/v1/tool-bus/tools/tool-1/openapi"
        assert request.kwargs["headers"] == {"X-Tenant-Id": "tenant-1"}

    async def test_404_raises_runtime_error(self):
        """跨租户/不存在 → 404 fail-closed，消费方吞掉放弃"""
        client = _client_mock(404, text="not found")
        with patch.object(ai_tool_source, "_shared_http_client", return_value=client):
            with pytest.raises(RuntimeError, match="工具不存在或无导入来源"):
                await ai_tool_source.fetch_api_tool_openapi("tenant-1", "tool-1")

    async def test_business_failure_raises(self):
        client = _client_mock(200, {"code": 500, "msg": "boom"})
        with patch.object(ai_tool_source, "_shared_http_client", return_value=client):
            with pytest.raises(RuntimeError, match="boom"):
                await ai_tool_source.fetch_api_tool_openapi("tenant-1", "tool-1")

    async def test_missing_data_raises(self):
        client = _client_mock(200, {"code": 200})
        with patch.object(ai_tool_source, "_shared_http_client", return_value=client):
            with pytest.raises(RuntimeError, match="缺少 data"):
                await ai_tool_source.fetch_api_tool_openapi("tenant-1", "tool-1")
