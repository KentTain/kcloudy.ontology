"""版本发布流控制器单元测试（T20）

10 端点参数传递、limit 边界校验（list 1-500 / diff 1-1000）与领域异常→HTTP
状态码映射（400/404/409）。直接调 handler（工作区域同法），mock service 层。
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.workspace import workspace_release_controller as controller
from ontology.schemas.workspace.workspace import (
    WorkspaceReleaseApprove,
    WorkspaceReleaseCreate,
)

REL_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"


@pytest.mark.unit
@pytest.mark.asyncio
class TestReleaseController:
    async def test_list_default_limit(self, monkeypatch):
        mock = AsyncMock(return_value=[])
        monkeypatch.setattr(controller.ontology_release_service, "list_releases", mock)
        assert await controller.list_workspace_releases(limit=None) == []
        mock.assert_awaited_once_with(100)

    async def test_list_rejects_limit_out_of_range(self, monkeypatch):
        with pytest.raises(HTTPException) as exc_info:
            await controller.list_workspace_releases(limit=501)
        assert exc_info.value.status_code == 400

    async def test_create_passes_schema_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": REL_ID, "status": "SNAPSHOT"})
        monkeypatch.setattr(controller.ontology_release_service, "create_release", mock)
        schema = WorkspaceReleaseCreate(version="v1", notes="首发")
        body = await controller.create_workspace_release(schema)
        assert body["status"] == "SNAPSHOT"
        mock.assert_awaited_once_with(schema.model_dump())

    async def test_create_maps_400(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_release_service,
            "create_release",
            AsyncMock(side_effect=EntityValidationError("version 不能为空")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.create_workspace_release(WorkspaceReleaseCreate(version=" "))
        assert exc_info.value.status_code == 400

    async def test_get_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_release_service,
            "get_release",
            AsyncMock(side_effect=EntityNotFoundError(f"版本快照不存在: {REL_ID}")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.get_workspace_release(REL_ID)
        assert exc_info.value.status_code == 404

    async def test_delete_returns_deleted(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_release_service, "delete_release", AsyncMock()
        )
        assert await controller.delete_workspace_release(REL_ID) == {"deleted": REL_ID}

    async def test_download_passes_id(self, monkeypatch):
        mock = AsyncMock(return_value={"fileName": "x.ttl", "content": "c"})
        monkeypatch.setattr(controller.ontology_release_service, "download_release", mock)
        body = await controller.download_workspace_release(REL_ID)
        assert body["fileName"] == "x.ttl"
        mock.assert_awaited_once_with(REL_ID)

    async def test_diff_default_limit_and_passthrough(self, monkeypatch):
        mock = AsyncMock(return_value={"added": [], "removed": []})
        monkeypatch.setattr(controller.ontology_release_service, "diff_release", mock)
        await controller.diff_workspace_release(REL_ID, limit=None)
        mock.assert_awaited_once_with(REL_ID, 200)

    async def test_diff_rejects_limit_out_of_range(self, monkeypatch):
        with pytest.raises(HTTPException) as exc_info:
            await controller.diff_workspace_release(REL_ID, limit=1001)
        assert exc_info.value.status_code == 400

    async def test_validate_passes_id(self, monkeypatch):
        mock = AsyncMock(return_value={"validated": True})
        monkeypatch.setattr(controller.ontology_release_service, "validate_release", mock)
        assert await controller.validate_workspace_release(REL_ID) == {"validated": True}
        mock.assert_awaited_once_with(REL_ID)

    async def test_validate_maps_400_on_empty_snapshot(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_release_service,
            "validate_release",
            AsyncMock(side_effect=EntityValidationError("快照图为空，无法通过发布校验")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.validate_workspace_release(REL_ID)
        assert exc_info.value.status_code == 400

    async def test_approve_passes_id_and_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"status": "APPROVED"})
        monkeypatch.setattr(controller.ontology_release_service, "approve_release", mock)
        schema = WorkspaceReleaseApprove(reviewer="张三", comment="通过")
        body = await controller.approve_workspace_release(REL_ID, schema)
        assert body["status"] == "APPROVED"
        mock.assert_awaited_once_with(REL_ID, schema.model_dump())

    async def test_publish_maps_409_when_not_approved(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_release_service,
            "publish_release",
            AsyncMock(side_effect=EntityConflictError("仅 APPROVED 状态可发布，当前状态: SNAPSHOT")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.publish_workspace_release(REL_ID)
        assert exc_info.value.status_code == 409

    async def test_rollback_passes_id(self, monkeypatch):
        mock = AsyncMock(return_value={"rolledBack": True})
        monkeypatch.setattr(controller.ontology_release_service, "rollback_release", mock)
        assert await controller.rollback_workspace_release(REL_ID) == {"rolledBack": True}
        mock.assert_awaited_once_with(REL_ID)
