"""工作区 TBox 建模控制器单元测试（T14）

契约形态（裸数组/裸体/{deleted} 信封）、领域异常→HTTP 状态码映射
（404/409/400）。直接调 handler（公告域同法），mock service 层。
"""

from unittest.mock import ANY, AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.workspace import workspace_model_controller as controller
from ontology.schemas.workspace.workspace import (
    WorkspaceClassCreate,
    WorkspaceClassUpdate,
    WorkspacePropertyCreate,
)


@pytest.mark.unit
@pytest.mark.asyncio
class TestWorkspaceModelController:
    async def test_list_returns_bare_array(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_model_service,
            "list_classes",
            AsyncMock(return_value=[{"id": "c1", "label": "客户"}]),
        )
        body = await controller.list_workspace_classes(search="客")
        assert isinstance(body, list) and body[0]["label"] == "客户"
        controller.ontology_model_service.list_classes.assert_awaited_with("客")

    async def test_create_class_passes_model_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": "c1", "name": "Customer"})
        monkeypatch.setattr(controller.ontology_model_service, "create_class", mock)
        body = await controller.create_workspace_class(
            WorkspaceClassCreate(name="Customer", label="客户", parentClass=["p1"]),
            session=object(),
        )
        assert body == {"id": "c1", "name": "Customer"}
        mock.assert_awaited_once_with(
            {
                "name": "Customer",
                "label": "客户",
                "comment": None,
                "parentClass": ["p1"],
                "glossaryTerms": None,
                "refreshGlossaryTerms": False,
            },
            ANY,
        )

    async def test_get_class_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_model_service,
            "get_class",
            AsyncMock(side_effect=EntityNotFoundError("类不存在: x")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.get_workspace_class("x")
        assert exc_info.value.status_code == 404

    async def test_update_class_maps_409(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_model_service,
            "update_class",
            AsyncMock(side_effect=EntityConflictError("版本冲突")),
        )
        schema = WorkspaceClassUpdate(
            name="C", label="类", expectedVersion=1, parentClass=[]
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.update_workspace_class("x", schema)
        assert exc_info.value.status_code == 409

    async def test_create_property_maps_400(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_model_service,
            "create_property",
            AsyncMock(side_effect=EntityValidationError("propertyType 须为 DATATYPE 或 OBJECT")),
        )
        schema = WorkspacePropertyCreate(
            name="x", label="y", propertyType="DATATYPE"
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.create_workspace_property(schema)
        assert exc_info.value.status_code == 400

    async def test_delete_returns_deleted_envelope(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_model_service, "delete_property", AsyncMock(return_value=None)
        )
        body = await controller.delete_workspace_property("p1")
        assert body == {"deleted": "p1"}
