"""图谱 resync 端点单元测试（P3 任务 4.7：锁互斥/重建/释放）"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from ontology.controllers.graph.graph_admin_controller import router as graph_admin_router


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("tenant-1")
    yield
    TenantContext.clear()


def _app(lock_result=object(), resync_result=None):
    app = FastAPI()
    app.include_router(graph_admin_router, prefix="/ontology/console/v1")

    provider = MagicMock()
    lock = MagicMock() if lock_result is not None else None
    provider.acquire = AsyncMock(return_value=lock)
    provider.release = AsyncMock(return_value=True)

    from framework.configs import get_settings

    real_get_settings = get_settings
    settings = MagicMock()
    settings.lock = MagicMock()
    import ontology.controllers.graph.graph_admin_controller as controller

    controller.get_settings = lambda: settings
    controller.get_lock_provider = lambda cfg: provider

    from ontology.services.graph import age_graph_service as ags

    ags.age_graph_service.resync = AsyncMock(
        return_value=resync_result or {"graph": "ontology_tenant_1", "nodes": 3}
    )

    session = AsyncMock()
    session.commit = AsyncMock()
    app.dependency_overrides[get_db_session] = lambda: session
    return TestClient(app, raise_server_exceptions=False), provider, real_get_settings


@pytest.mark.unit
class TestGraphResync:
    def test_resync_success(self):
        client, provider, _ = _app()
        response = client.post("/ontology/console/v1/graph/resync")
        assert response.status_code == 200
        assert response.json()["nodes"] == 3
        provider.acquire.assert_called_once()
        provider.release.assert_called_once()

    def test_concurrent_resync_rejected(self):
        client, provider, _ = _app(lock_result=None)
        response = client.post("/ontology/console/v1/graph/resync")
        assert response.status_code == 409
        assert "重建进行中" in response.json()["detail"]
        provider.release.assert_not_called()

    def test_lock_released_on_failure(self):
        client, provider, _ = _app()
        from ontology.services.graph import age_graph_service as ags

        ags.age_graph_service.resync = AsyncMock(side_effect=RuntimeError("重建失败"))
        response = client.post("/ontology/console/v1/graph/resync")
        assert response.status_code == 500
        provider.release.assert_called_once()
