"""工作区映射与推荐控制器单元测试（T18）

6 端点参数传递与领域异常→HTTP 状态码映射（400/404/409）。直接调 handler
（workspace 概念/规则域同法），mock service 层；suggest 的 DB 会话传桩。
"""

from unittest.mock import AsyncMock

import pytest
from unittest.mock import ANY
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.workspace import workspace_mapping_controller as controller
from ontology.schemas.workspace.workspace import (
    WorkspaceMappingCreate,
    WorkspaceMappingSuggest,
    WorkspaceMappingSuggestField,
    WorkspaceMappingUpdate,
)

MAPPING_ID = "11111111-1111-4111-8111-111111111111"


@pytest.mark.unit
@pytest.mark.asyncio
class TestMappingController:
    async def test_list_passes_params(self, monkeypatch):
        mock = AsyncMock(return_value=[])
        monkeypatch.setattr(controller.ontology_mapping_service, "list_mappings", mock)
        body = await controller.list_workspace_mappings(search="订单", limit=25)
        assert body == []
        mock.assert_awaited_once_with("订单", 25)

    async def test_suggest_passes_session_and_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"suggestions": [], "candidateSource": "x", "persisted": False})
        monkeypatch.setattr(controller.ontology_mapping_service, "suggest_mappings", mock)
        schema = WorkspaceMappingSuggest(fields=[WorkspaceMappingSuggestField(name="total_amount")])
        session = object()
        body = await controller.suggest_workspace_mappings(schema, session)
        assert body["persisted"] is False
        mock.assert_awaited_once_with(session, schema.model_dump())

    async def test_create_passes_schema_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": MAPPING_ID})
        monkeypatch.setattr(controller.ontology_mapping_service, "create_mapping", mock)
        schema = WorkspaceMappingCreate(sourceField="f", targetProperty="p1")
        body = await controller.create_workspace_mapping(schema)
        assert body["id"] == MAPPING_ID
        # 第二参数为操作人（直调形态下是 Depends 占位对象，运行时为用户 ID）
        mock.assert_awaited_once_with(schema.model_dump(), ANY)

    async def test_create_maps_400(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_mapping_service,
            "create_mapping",
            AsyncMock(side_effect=EntityValidationError("未知本体属性")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.create_workspace_mapping(
                WorkspaceMappingCreate(sourceField="f", targetProperty="ghost")
            )
        assert exc_info.value.status_code == 400

    async def test_get_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_mapping_service,
            "get_mapping",
            AsyncMock(side_effect=EntityNotFoundError(f"映射不存在: {MAPPING_ID}")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.get_workspace_mapping(MAPPING_ID)
        assert exc_info.value.status_code == 404

    async def test_update_maps_409(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_mapping_service,
            "update_mapping",
            AsyncMock(side_effect=EntityConflictError("版本冲突：当前 v2，请求基于 v1")),
        )
        schema = WorkspaceMappingUpdate(
            sourceField="f", targetProperty="p1", expectedVersion=1
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.update_workspace_mapping(MAPPING_ID, schema)
        assert exc_info.value.status_code == 409

    async def test_update_passes_id_and_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": MAPPING_ID, "version": 3})
        monkeypatch.setattr(controller.ontology_mapping_service, "update_mapping", mock)
        schema = WorkspaceMappingUpdate(
            sourceField="f", targetProperty="p1", expectedVersion=2
        )
        body = await controller.update_workspace_mapping(MAPPING_ID, schema)
        assert body["version"] == 3
        mock.assert_awaited_once_with(MAPPING_ID, schema.model_dump(), ANY)

    async def test_delete_returns_deleted(self, monkeypatch):
        monkeypatch.setattr(controller.ontology_mapping_service, "delete_mapping", AsyncMock())
        body = await controller.delete_workspace_mapping(MAPPING_ID)
        assert body == {"deleted": MAPPING_ID}

    async def test_delete_maps_400(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_mapping_service,
            "delete_mapping",
            AsyncMock(side_effect=EntityValidationError("id 必须为 36 位 UUID")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.delete_workspace_mapping("m1")
        assert exc_info.value.status_code == 400
