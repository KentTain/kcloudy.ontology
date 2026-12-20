"""工作区推理规则控制器单元测试（T16）

七端点参数传递与领域异常→HTTP 状态码映射（400/404/409）。直接调 handler
（workspace 建模/查询域同法），mock service 层。
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.controllers.workspace import workspace_rule_controller as controller
from ontology.schemas.workspace.workspace import (
    WorkspaceRuleCreate,
    WorkspaceRuleExecute,
    WorkspaceRuleUpdate,
)

RULE_ID = "33333333-3333-4333-8333-333333333333"


@pytest.mark.unit
@pytest.mark.asyncio
class TestWorkspaceRuleController:
    async def test_list_passes_params(self, monkeypatch):
        mock = AsyncMock(return_value=[])
        monkeypatch.setattr(controller.ontology_rule_service, "list_rules", mock)
        body = await controller.list_workspace_rules(search="规则", limit=25)
        assert body == []
        mock.assert_awaited_once_with("规则", 25)

    async def test_create_passes_schema_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": RULE_ID})
        monkeypatch.setattr(controller.ontology_rule_service, "create_rule", mock)
        schema = WorkspaceRuleCreate(name="规则", content="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }")
        body = await controller.create_workspace_rule(schema)
        assert body["id"] == RULE_ID
        mock.assert_awaited_once_with(schema.model_dump())

    async def test_create_maps_400(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_rule_service,
            "create_rule",
            AsyncMock(side_effect=EntityValidationError("name 不能为空")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.create_workspace_rule(WorkspaceRuleCreate(name=" ", content="x"))
        assert exc_info.value.status_code == 400

    async def test_get_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_rule_service,
            "get_rule",
            AsyncMock(side_effect=EntityNotFoundError(f"规则不存在: {RULE_ID}")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.get_workspace_rule(RULE_ID)
        assert exc_info.value.status_code == 404

    async def test_update_maps_409(self, monkeypatch):
        from ontology.common.exceptions import EntityConflictError

        monkeypatch.setattr(
            controller.ontology_rule_service,
            "update_rule",
            AsyncMock(side_effect=EntityConflictError("版本冲突：当前 v2，请求基于 v1")),
        )
        schema = WorkspaceRuleUpdate(name="n", content="x", expectedVersion=1)
        with pytest.raises(HTTPException) as exc_info:
            await controller.update_workspace_rule(RULE_ID, schema)
        assert exc_info.value.status_code == 409

    async def test_delete_returns_deleted(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_rule_service, "delete_rule", AsyncMock(return_value=None)
        )
        body = await controller.delete_workspace_rule(RULE_ID)
        assert body == {"deleted": RULE_ID}

    async def test_dry_run_passes_limit(self, monkeypatch):
        mock = AsyncMock(return_value={"status": "COMPLETED", "dryRun": True})
        monkeypatch.setattr(controller.ontology_rule_service, "dry_run", mock)
        body = await controller.dry_run_workspace_rule(RULE_ID, limit=7)
        assert body["dryRun"] is True
        mock.assert_awaited_once_with(RULE_ID, 7)

    async def test_execute_passes_optional_body(self, monkeypatch):
        mock = AsyncMock(return_value={"status": "APPLIED"})
        monkeypatch.setattr(controller.ontology_rule_service, "execute_rule", mock)
        body = await controller.execute_workspace_rule(RULE_ID)
        assert body["status"] == "APPLIED"
        mock.assert_awaited_once_with(RULE_ID, None)
        mock.reset_mock()
        schema = WorkspaceRuleExecute(maxAppliedTriples=100)
        await controller.execute_workspace_rule(RULE_ID, schema)
        mock.assert_awaited_once_with(RULE_ID, {"maxAppliedTriples": 100})
