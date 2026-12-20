"""工作区 SKOS 概念控制器单元测试（T17）

11 端点参数传递与领域异常→HTTP 状态码映射（400/404/409）。直接调 handler
（workspace 建模/规则域同法），mock service 层。
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.controllers.workspace import workspace_concept_controller as controller
from ontology.schemas.workspace.workspace import (
    WorkspaceConceptCreate,
    WorkspaceConceptSchemeCreate,
    WorkspaceConceptSchemeUpdate,
    WorkspaceConceptUpdate,
)

SCHEME_ID = "11111111-1111-4111-8111-111111111111"
CONCEPT_ID = "22222222-2222-4222-8222-222222222222"


@pytest.mark.unit
@pytest.mark.asyncio
class TestConceptSchemeController:
    async def test_list_passes_params(self, monkeypatch):
        mock = AsyncMock(return_value=[])
        monkeypatch.setattr(controller.ontology_concept_scheme_service, "list_schemes", mock)
        body = await controller.list_workspace_concept_schemes(search="客户", limit=25)
        assert body == []
        mock.assert_awaited_once_with("客户", 25)

    async def test_create_passes_schema_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": SCHEME_ID})
        monkeypatch.setattr(controller.ontology_concept_scheme_service, "create_scheme", mock)
        schema = WorkspaceConceptSchemeCreate(prefLabel="客户域")
        body = await controller.create_workspace_concept_scheme(schema)
        assert body["id"] == SCHEME_ID
        mock.assert_awaited_once_with(schema.model_dump())

    async def test_create_maps_400(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_concept_scheme_service,
            "create_scheme",
            AsyncMock(side_effect=EntityValidationError("prefLabel 不能为空")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.create_workspace_concept_scheme(
                WorkspaceConceptSchemeCreate(prefLabel=" ")
            )
        assert exc_info.value.status_code == 400

    async def test_get_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_concept_scheme_service,
            "get_scheme",
            AsyncMock(side_effect=EntityNotFoundError(f"体系不存在: {SCHEME_ID}")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.get_workspace_concept_scheme(SCHEME_ID)
        assert exc_info.value.status_code == 404

    async def test_update_maps_409(self, monkeypatch):
        from ontology.common.exceptions import EntityConflictError

        monkeypatch.setattr(
            controller.ontology_concept_scheme_service,
            "update_scheme",
            AsyncMock(side_effect=EntityConflictError("版本冲突：当前 v2，请求基于 v1")),
        )
        schema = WorkspaceConceptSchemeUpdate(prefLabel="n", expectedVersion=1)
        with pytest.raises(HTTPException) as exc_info:
            await controller.update_workspace_concept_scheme(SCHEME_ID, schema)
        assert exc_info.value.status_code == 409

    async def test_delete_returns_deleted(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_concept_scheme_service, "delete_scheme", AsyncMock(return_value=None)
        )
        body = await controller.delete_workspace_concept_scheme(SCHEME_ID)
        assert body == {"deleted": SCHEME_ID}


@pytest.mark.unit
@pytest.mark.asyncio
class TestConceptController:
    async def test_list_passes_params(self, monkeypatch):
        mock = AsyncMock(return_value=[])
        monkeypatch.setattr(controller.ontology_concept_service, "list_concepts", mock)
        body = await controller.list_workspace_concepts(search="员工", limit=7)
        assert body == []
        mock.assert_awaited_once_with("员工", 7)

    async def test_import_passes_schema_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"schemeId": SCHEME_ID, "glossary": "hr", "imported": 1})
        monkeypatch.setattr(
            controller.ontology_concept_service, "import_from_glossary", mock
        )
        from ontology.schemas.workspace.workspace import WorkspaceConceptImport

        schema = WorkspaceConceptImport(glossaryName="hr", terms=[])
        body = await controller.import_workspace_concepts_from_glossary(schema)
        assert body["imported"] == 1
        mock.assert_awaited_once_with(schema.model_dump())

    async def test_create_passes_schema_dump(self, monkeypatch):
        mock = AsyncMock(return_value={"id": CONCEPT_ID})
        monkeypatch.setattr(controller.ontology_concept_service, "create_concept", mock)
        schema = WorkspaceConceptCreate(prefLabel="客户")
        body = await controller.create_workspace_concept(schema)
        assert body["id"] == CONCEPT_ID
        mock.assert_awaited_once_with(schema.model_dump())

    async def test_get_maps_404(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_concept_service,
            "get_concept",
            AsyncMock(side_effect=EntityNotFoundError(f"概念不存在: {CONCEPT_ID}")),
        )
        with pytest.raises(HTTPException) as exc_info:
            await controller.get_workspace_concept(CONCEPT_ID)
        assert exc_info.value.status_code == 404

    async def test_update_maps_409(self, monkeypatch):
        from ontology.common.exceptions import EntityConflictError

        monkeypatch.setattr(
            controller.ontology_concept_service,
            "update_concept",
            AsyncMock(side_effect=EntityConflictError("版本冲突：当前 v2，请求基于 v1")),
        )
        schema = WorkspaceConceptUpdate(prefLabel="n", expectedVersion=1)
        with pytest.raises(HTTPException) as exc_info:
            await controller.update_workspace_concept(CONCEPT_ID, schema)
        assert exc_info.value.status_code == 409

    async def test_delete_returns_deleted(self, monkeypatch):
        monkeypatch.setattr(
            controller.ontology_concept_service, "delete_concept", AsyncMock(return_value=None)
        )
        body = await controller.delete_workspace_concept(CONCEPT_ID)
        assert body == {"deleted": CONCEPT_ID}
