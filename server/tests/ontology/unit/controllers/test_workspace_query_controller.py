"""工作区语义查询控制器单元测试（T15）

三端点参数传递与领域异常→HTTP 状态码映射（400/404）。直接调 handler
（workspace 建模域同法），mock service 层。
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.controllers.workspace import workspace_query_controller as controller
from ontology.schemas.workspace.workspace import (
    ExplainRequest,
    RelationshipRequest,
    SemanticQueryRequest,
)


@pytest.mark.unit
@pytest.mark.asyncio
class TestWorkspaceQueryController:
    async def test_semantic_passes_params(self, monkeypatch):
        mock = AsyncMock(return_value={"query": "客户", "returnedCount": 0, "results": []})
        monkeypatch.setattr(controller.ontology_semantic_query_service, "query", mock)
        schema = SemanticQueryRequest(
            query="客户", entityType="Class", limit=5, multiHop=True, maxHops=3
        )
        body = await controller.query_semantic(schema)
        assert body["query"] == "客户"
        mock.assert_awaited_once_with(
            "客户", entity_type="Class", limit=5, multi_hop=True, max_hops=3, include_shared=False
        )

    async def test_semantic_maps_400(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_semantic_query_service,
            "query",
            AsyncMock(side_effect=EntityValidationError("查询内容不能为空")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.query_semantic(SemanticQueryRequest(query=""))
        assert exc_info.value.status_code == 400

    async def test_explain_passes_params(self, monkeypatch):
        mock = AsyncMock(return_value={"entity": "e", "assertedTriples": []})
        monkeypatch.setattr(controller.ontology_explanation_service, "explain", mock)
        body = await controller.explain_entity(ExplainRequest(entity="e", limit=30))
        assert body["entity"] == "e"
        mock.assert_awaited_once_with("e", limit=30, include_shared=False)

    async def test_explain_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_explanation_service,
            "explain",
            AsyncMock(side_effect=EntityNotFoundError("实体在工作区图中无语句: e")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.explain_entity(ExplainRequest(entity="e"))
        assert exc_info.value.status_code == 404

    async def test_relationship_from_alias(self):
        schema = RelationshipRequest(**{"from": "a", "to": "b", "maxHops": 3, "limit": 2})
        assert schema.from_ == "a"
        assert (schema.to, schema.maxHops, schema.limit) == ("b", 3, 2)

    async def test_relationship_passes_params(self, monkeypatch):
        mock = AsyncMock(return_value={"paths": [], "pathCount": 0})
        monkeypatch.setattr(controller.ontology_relationship_service, "explain_relationship", mock)
        schema = RelationshipRequest(**{"from": "a", "to": "b"})
        body = await controller.explain_relationship(schema)
        assert body["pathCount"] == 0
        mock.assert_awaited_once_with("a", "b", max_hops=2, limit=5, include_shared=False)
