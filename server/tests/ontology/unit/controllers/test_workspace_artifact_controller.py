"""本体文件库控制器单元测试（T19）

8 端点参数传递与领域异常→HTTP 状态码映射（400/404/409）。直接调 handler
（映射控制器同法），mock service 层。
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.workspace import workspace_artifact_controller as controller
from ontology.schemas.workspace.workspace import (
    WorkspaceArtifactCreate,
    WorkspaceArtifactUpdate,
)

ART_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


@pytest.mark.unit
@pytest.mark.asyncio
class TestArtifactController:
    async def test_list_passes_through(self, monkeypatch):
        mock = AsyncMock(return_value=[])
        monkeypatch.setattr(controller.ontology_artifact_service, "list_artifacts", mock)
        assert await controller.list_workspace_artifacts() == []
        mock.assert_awaited_once_with()

    async def test_create_passes_schema_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": ART_ID, "version": 1})
        monkeypatch.setattr(controller.ontology_artifact_service, "create_artifact", mock)
        schema = WorkspaceArtifactCreate(name="订单本体", content="<a> <b> <c> .")
        body = await controller.create_workspace_artifact(schema)
        assert body["id"] == ART_ID
        mock.assert_awaited_once_with(schema.model_dump())

    async def test_create_maps_400(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_artifact_service,
            "create_artifact",
            AsyncMock(side_effect=EntityValidationError("content 不是合法的 TURTLE 格式 RDF")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.create_workspace_artifact(
                WorkspaceArtifactCreate(content="broken")
            )
        assert exc_info.value.status_code == 400

    async def test_get_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_artifact_service,
            "get_artifact",
            AsyncMock(side_effect=EntityNotFoundError(f"本体工件不存在: {ART_ID}")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.get_workspace_artifact(ART_ID)
        assert exc_info.value.status_code == 404

    async def test_update_passes_id_and_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": ART_ID, "version": 3})
        monkeypatch.setattr(controller.ontology_artifact_service, "update_artifact", mock)
        schema = WorkspaceArtifactUpdate(content="c", expectedVersion=2)
        body = await controller.update_workspace_artifact(ART_ID, schema)
        assert body["version"] == 3
        mock.assert_awaited_once_with(ART_ID, schema.model_dump())

    async def test_update_maps_409(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_artifact_service,
            "update_artifact",
            AsyncMock(side_effect=EntityConflictError("版本冲突：当前 v2，请求基于 v1")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.update_workspace_artifact(
                ART_ID, WorkspaceArtifactUpdate(content="c", expectedVersion=1)
            )
        assert exc_info.value.status_code == 409

    async def test_delete_returns_deleted(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_artifact_service, "delete_artifact", AsyncMock()
        )
        assert await controller.delete_workspace_artifact(ART_ID) == {"deleted": ART_ID}

    async def test_history_passes_id(self, monkeypatch):
        mock = AsyncMock(return_value=[])
        monkeypatch.setattr(controller.ontology_artifact_service, "list_history", mock)
        assert await controller.list_workspace_artifact_history(ART_ID) == []
        mock.assert_awaited_once_with(ART_ID)

    async def test_get_version_passes_id_and_version(self, monkeypatch):
        mock = AsyncMock(return_value={"version": 2})
        monkeypatch.setattr(controller.ontology_artifact_service, "get_version", mock)
        assert await controller.get_workspace_artifact_version(ART_ID, 2) == {"version": 2}
        mock.assert_awaited_once_with(ART_ID, 2)

    async def test_download_passes_optional_version(self, monkeypatch):
        mock = AsyncMock(return_value={"fileName": "x.ttl", "mediaType": "text/turtle", "content": "c"})
        monkeypatch.setattr(controller.ontology_artifact_service, "download_artifact", mock)
        body = await controller.download_workspace_artifact(ART_ID, version=2)
        assert body["fileName"] == "x.ttl"
        mock.assert_awaited_once_with(ART_ID, 2)

    async def test_download_default_version_passes_none(self, monkeypatch):
        mock = AsyncMock(return_value={"fileName": "x.ttl", "mediaType": "text/turtle", "content": "c"})
        monkeypatch.setattr(controller.ontology_artifact_service, "download_artifact", mock)
        await controller.download_workspace_artifact(ART_ID, version=None)
        mock.assert_awaited_once_with(ART_ID, None)
