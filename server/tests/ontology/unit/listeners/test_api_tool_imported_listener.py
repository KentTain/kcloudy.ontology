"""ApiToolImported 监听器单元测试（缺口②：接口库导入 → 目录收编）"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

import metadata_ingestion.entities  # noqa: F401  mi 实体注册（apiService 经注册表解析）

from framework.tenant.context import TenantContext

from ontology.listeners.services.events.api_tool_imported_listener import (
    ensure_api_service,
    handle_api_tool_imported,
)

TENANT_ID = "tenant-1"


class _SessionCtx:
    """get_listener_session 替身：异步上下文管理器产出 session"""

    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *exc):
        return False


@pytest.fixture(autouse=True)
def _clear_tenant():
    yield
    TenantContext.clear()


class TestEnsureApiService:
    async def test_existing_service_reused(self):
        """apiService 已存在（FQN=工具 code）→ 复用 FQN，不再创建"""
        existing = SimpleNamespace(fully_qualified_name="petstore-api")
        with (
            patch(
                "framework.entity.repository.EntityRepository.get_by_fqn",
                new=AsyncMock(return_value=existing),
            ),
            patch(
                "framework.clients.metadata_ingestion_client.MetadataIngestionClient.service_create",
                new=AsyncMock(),
            ) as mock_create,
        ):
            fqn = await ensure_api_service(
                None, {"code": "petstore-api", "name": "宠物商店"}
            )

        assert fqn == "petstore-api"
        mock_create.assert_not_awaited()

    async def test_missing_service_created_with_openapi_connection(self):
        """不存在 → 建 apiService：OpenAPI 连接指向导入 URL，凭证双轨不落密文"""
        created = SimpleNamespace(fully_qualified_name="petstore-api")
        with (
            patch(
                "framework.entity.repository.EntityRepository.get_by_fqn",
                new=AsyncMock(return_value=None),
            ),
            patch(
                "framework.clients.metadata_ingestion_client.MetadataIngestionClient.service_create",
                new=AsyncMock(return_value=created),
            ) as mock_create,
        ):
            fqn = await ensure_api_service(
                None,
                {
                    "code": "petstore-api",
                    "name": "宠物商店",
                    "url": "https://api.example.com/openapi.json",
                },
            )

        assert fqn == "petstore-api"
        mock_create.assert_awaited_once()
        kwargs = mock_create.await_args.kwargs
        assert kwargs["service_type"] == "apiService"
        body = kwargs["body"]
        assert body["name"] == "petstore-api"
        assert body["displayName"] == "宠物商店"
        assert body["serviceType"] == "OpenAPI"
        assert body["connection"]["config"]["openAPISchemaConnection"] == {
            "openAPISchemaURL": "https://api.example.com/openapi.json"
        }


class TestHandleApiToolImported:
    async def test_missing_fields_skips_fetch(self):
        """坏消息（缺 tenant_id/tool_id）→ 直接放弃，不触发拉取"""
        with patch(
            "ontology.services.integration.ai_tool_source.fetch_api_tool_openapi",
            new=AsyncMock(),
        ) as mock_fetch:
            await handle_api_tool_imported({"data": "{}"})

        mock_fetch.assert_not_awaited()

    async def test_happy_path_ingests_and_commits(self):
        """主链：拉规格 → 确保 apiService → 幂等收编 → 提交"""
        session = SimpleNamespace(commit=AsyncMock())
        source = {
            "code": "petstore-api",
            "name": "宠物商店",
            "url": "https://x",
            "schema": '{"openapi": "3.0.0"}',
            "schema_type": "openapi",
        }
        with (
            patch(
                "ontology.services.integration.ai_tool_source.fetch_api_tool_openapi",
                new=AsyncMock(return_value=source),
            ) as mock_fetch,
            patch(
                "framework.database.dependencies.get_listener_session",
                return_value=_SessionCtx(session),
            ),
            patch(
                "ontology.listeners.services.events.api_tool_imported_listener.ensure_api_service",
                new=AsyncMock(return_value="petstore-api"),
            ) as mock_ensure,
            patch(
                "metadata_ingestion.services.api_ingest.ingest_openapi",
                new=AsyncMock(
                    return_value={
                        "collections": 1,
                        "endpoints": 2,
                        "skipped_collections": 0,
                        "skipped_endpoints": 0,
                    }
                ),
            ) as mock_ingest,
        ):
            await handle_api_tool_imported(
                {"data": '{"tenant_id": "tenant-1", "tool_id": "tool-1"}'}
            )

        mock_fetch.assert_awaited_once_with(TENANT_ID, "tool-1")
        assert TenantContext.get_tenant_id() == TENANT_ID
        mock_ensure.assert_awaited_once()
        mock_ingest.assert_awaited_once_with(
            session,
            service_fqn="petstore-api",
            content='{"openapi": "3.0.0"}',
            skip_existing=True,
        )
        session.commit.assert_awaited_once()

    async def test_fetch_failure_swallowed(self):
        """拉取失败（跨租户 404/网络）→ 吞掉放弃不重试"""
        with patch(
            "ontology.services.integration.ai_tool_source.fetch_api_tool_openapi",
            new=AsyncMock(side_effect=RuntimeError("ai inner 接口不可达")),
        ):
            # 不抛错即通过（消费侧 ack 语义）
            await handle_api_tool_imported(
                {"data": '{"tenant_id": "tenant-1", "tool_id": "tool-1"}'}
            )

    async def test_source_without_schema_skips_ingest(self):
        """规格为空（工具无导入来源）→ 跳过收编不落库"""
        with (
            patch(
                "ontology.services.integration.ai_tool_source.fetch_api_tool_openapi",
                new=AsyncMock(return_value={"code": "x", "schema": None}),
            ),
            patch(
                "framework.database.dependencies.get_listener_session",
                return_value=_SessionCtx(SimpleNamespace(commit=AsyncMock())),
            ) as mock_session_factory,
            patch(
                "metadata_ingestion.services.api_ingest.ingest_openapi", new=AsyncMock()
            ) as mock_ingest,
        ):
            await handle_api_tool_imported(
                {"data": '{"tenant_id": "tenant-1", "tool_id": "tool-1"}'}
            )

        mock_ingest.assert_not_awaited()
        mock_session_factory.assert_not_called()
