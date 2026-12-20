"""治理知识导出控制器单元测试（缺口③：kind→既有读码动态鉴权）"""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.controllers.governance.governance_export_controller import (
    create_governance_export,
)


@pytest.fixture
def mock_session():
    return AsyncMock(spec=AsyncSession)


@pytest.mark.asyncio
class TestGovernanceExportController:
    async def test_invalid_kind_400(self, mock_session):
        from ontology.controllers.governance.governance_export_controller import (
            GovernanceExportRequest,
        )

        with pytest.raises(HTTPException) as exc_info:
            await create_governance_export(
                GovernanceExportRequest(kind="unknown"), session=mock_session
            )
        assert exc_info.value.status_code == 400

    async def test_requires_login(self, mock_session):
        from ontology.controllers.governance.governance_export_controller import (
            GovernanceExportRequest,
        )

        with patch(
            "ontology.controllers.governance.governance_export_controller.get_user_id",
            return_value=None,
        ):
            with pytest.raises(HTTPException) as exc_info:
                await create_governance_export(
                    GovernanceExportRequest(kind="glossary"), session=mock_session
                )
        assert exc_info.value.status_code == 401

    @pytest.mark.parametrize(
        ("kind", "permission"),
        [
            ("glossary", "ontology:glossary:read"),
            ("table_schema", "ontology:asset:read"),
            ("quality_runbook", "ontology:quality:read"),
        ],
    )
    async def test_kind_permission_mapping(self, mock_session, kind, permission):
        """kind → 既有读码一一对应（权限不足 403）"""
        from ontology.controllers.governance.governance_export_controller import (
            GovernanceExportRequest,
        )

        with (
            patch(
                "ontology.controllers.governance.governance_export_controller.get_user_id",
                return_value="user-1",
            ),
            patch(
                "iam.services.permission_check_service.has_permission",
                new=AsyncMock(return_value=False),
            ) as mock_has,
        ):
            with pytest.raises(HTTPException) as exc_info:
                await create_governance_export(
                    GovernanceExportRequest(kind=kind), session=mock_session
                )
        assert exc_info.value.status_code == 403
        mock_has.assert_awaited_once_with(mock_session, "user-1", permission)

    async def test_happy_path_returns_data(self, mock_session):
        from ontology.controllers.governance.governance_export_controller import (
            GovernanceExportRequest,
        )

        with (
            patch(
                "ontology.controllers.governance.governance_export_controller.get_user_id",
                return_value="user-1",
            ),
            patch(
                "iam.services.permission_check_service.has_permission",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "ontology.controllers.governance.governance_export_controller.export_governance_knowledge",
                new=AsyncMock(
                    return_value={
                        "document_id": "doc-1",
                        "library_id": "lib-1",
                        "name": "术语库-x.md",
                    }
                ),
            ) as mock_export,
        ):
            response = await create_governance_export(
                GovernanceExportRequest(kind="glossary"), session=mock_session
            )

        mock_export.assert_awaited_once_with(mock_session, "glossary")
        assert response["data"]["document_id"] == "doc-1"
