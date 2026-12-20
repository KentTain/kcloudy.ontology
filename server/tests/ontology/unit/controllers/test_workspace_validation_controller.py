"""质量合规则控制器单元测试（T21）

6 端点参数传递（schema dump / limit 默认与边界 / 路径参数）与领域异常→
HTTP 状态码映射（400/404）。直接调 handler（工作区域同法），mock 服务层。
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.controllers.workspace import workspace_validation_controller as controller
from ontology.schemas.workspace.workspace import (
    WorkspaceInferenceRun,
    WorkspaceRdfValidate,
    WorkspaceShaclValidate,
)

HISTORY_ID = "c0000000-0000-4000-8000-000000000001"


@pytest.mark.unit
@pytest.mark.asyncio
class TestValidationController:
    async def test_rdf_validate_passes_schema_dump(self, monkeypatch):
        monkeypatch.setattr(
            controller, "validate_document", AsyncMock(return_value={"source": "REST_DRAFT_INPUT"})
        )
        schema = WorkspaceRdfValidate(content="@prefix ex: <http://example.org/> .\nex:a ex:b ex:c .\n")
        body = await controller.validate_workspace_rdf(schema)
        assert body["source"] == "REST_DRAFT_INPUT"
        controller.validate_document.assert_awaited_once_with(schema.model_dump())

    async def test_shacl_validate_passes_schema_dump(self, monkeypatch):
        report = {"conforms": True, "historyId": HISTORY_ID}
        mock = AsyncMock(return_value=report)
        monkeypatch.setattr(controller.ontology_shacl_service, "validate_and_record", mock)
        schema = WorkspaceShaclValidate(content="x", shapeContent="y")
        body = await controller.validate_workspace_shacl(schema)
        assert body["historyId"] == HISTORY_ID
        mock.assert_awaited_once_with(schema.model_dump())

    async def test_shacl_history_list_default_limit(self, monkeypatch):
        mock = AsyncMock(return_value=[])
        monkeypatch.setattr(controller.ontology_shacl_service, "history_list", mock)
        assert await controller.list_workspace_shacl_history(limit=None) == []
        mock.assert_awaited_once_with(50)

    async def test_shacl_history_list_rejects_limit_out_of_range(self):
        with pytest.raises(HTTPException) as exc_info:
            await controller.list_workspace_shacl_history(limit=201)
        assert exc_info.value.status_code == 400

    async def test_shacl_history_get_passes_id(self, monkeypatch):
        mock = AsyncMock(return_value={"historyId": HISTORY_ID})
        monkeypatch.setattr(controller.ontology_shacl_service, "history_get", mock)
        body = await controller.get_workspace_shacl_history(HISTORY_ID)
        assert body["historyId"] == HISTORY_ID
        mock.assert_awaited_once_with(HISTORY_ID)

    async def test_shacl_history_get_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_shacl_service,
            "history_get",
            AsyncMock(side_effect=EntityNotFoundError(f"校验记录不存在: {HISTORY_ID}")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.get_workspace_shacl_history(HISTORY_ID)
        assert exc_info.value.status_code == 404

    async def test_quality_report_passthrough(self, monkeypatch):
        mock = AsyncMock(return_value={"conforms": True})
        monkeypatch.setattr(controller.ontology_shacl_service, "quality_report", mock)
        assert await controller.get_workspace_quality_report() == {"conforms": True}

    async def test_inference_passes_schema_dump(self, monkeypatch):
        report = {"inferredTripleCount": 23, "source": "APPLICATION_WORKSPACE"}
        mock = AsyncMock(return_value=report)
        monkeypatch.setattr(controller.ontology_inference_service, "run", mock)
        schema = WorkspaceInferenceRun(inferenceLevel="OWL_RL", materialize=True)
        body = await controller.run_workspace_inference(schema)
        assert body["inferredTripleCount"] == 23
        mock.assert_awaited_once_with(schema.model_dump())

    async def test_inference_maps_400_on_conflict(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_inference_service,
            "run",
            AsyncMock(side_effect=EntityValidationError("填写了自定义推理内容时无法物化写回")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.run_workspace_inference(
                WorkspaceInferenceRun(content="x", materialize=True)
            )
        assert exc_info.value.status_code == 400
