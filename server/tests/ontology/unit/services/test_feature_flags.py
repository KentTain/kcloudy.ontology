"""租户开关与用户偏好接线单元测试（P4 任务 5.6/5.7）"""

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from unittest.mock import MagicMock

from framework.entity import feature_flags as ff
from ontology.services.entity.feature_flags import FeatureDisabledError, get_feature_flags, require_flag


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


def _session():
    session = AsyncMock()
    session.info = {}
    return session




def _stub_client(monkeypatch, values=None, raises=False):
    client = MagicMock()
    if raises:
        client.get_system_setting = AsyncMock(side_effect=RuntimeError("配置中心不可达"))
    else:
        client.get_system_setting = AsyncMock(return_value=values)
    monkeypatch.setattr(ff, "get_iam_client", lambda: client)
    return client

@pytest.mark.unit
class TestFeatureFlags:
    async def test_defaults_when_setting_missing(self, monkeypatch):
        _stub_client(monkeypatch, values=None)
        flags = await get_feature_flags(_session())
        assert flags == ff.DEFAULT_FLAGS

    async def test_config_center_unreachable_falls_back(self, monkeypatch):
        _stub_client(monkeypatch, raises=True)
        flags = await get_feature_flags(_session())
        assert flags["insights_enabled"] is True

    async def test_overrides_from_setting(self, monkeypatch):
        _stub_client(monkeypatch, values={"insights_enabled": False, "ingestion_max_concurrency": 8})
        flags = await get_feature_flags(_session())
        assert flags["insights_enabled"] is False
        assert flags["ingestion_max_concurrency"] == 8
        assert flags["quality_enabled"] is True  # 未配置回落默认

    async def test_task_automation_defaults_off(self, monkeypatch):
        """C14 任务自动触发：默认关闭（防自动建任务风暴），租户可覆盖开启"""
        _stub_client(monkeypatch, values=None)
        flags = await get_feature_flags(_session())
        assert flags["task_automation_enabled"] is False

    async def test_task_automation_tenant_override(self, monkeypatch):
        _stub_client(monkeypatch, values={"task_automation_enabled": True})
        flags = await get_feature_flags(_session())
        assert flags["task_automation_enabled"] is True

    async def test_require_flag_disabled_raises(self, monkeypatch):
        _stub_client(monkeypatch, values={"quality_enabled": False})
        with pytest.raises(FeatureDisabledError):
            await require_flag(_session(), "quality_enabled")


@pytest.mark.unit
class TestFlagGating:
    def _client(self, monkeypatch, values):
        _stub_client(monkeypatch, values=values)
        from ontology.controllers.insights.insights_events_controller import (
            router as insights_router,
        )
        from ontology.services.insights import insights_service as isvc

        async def fake_overview(session):
            return {"totalAssets": 1}

        monkeypatch.setattr(isvc.insights_service, "overview", fake_overview)

        app = FastAPI()
        app.include_router(insights_router, prefix="/ontology/api/v1")
        session = _session()
        app.dependency_overrides[get_db_session] = lambda: session
        return TestClient(app)

    def test_insights_disabled_returns_403(self, monkeypatch):
        client = self._client(monkeypatch, {"insights_enabled": False})
        response = client.get("/ontology/api/v1/insights/overview")
        assert response.status_code == 403

    def test_insights_enabled_passes(self, monkeypatch):
        client = self._client(monkeypatch, {"insights_enabled": True})
        response = client.get("/ontology/api/v1/insights/overview")
        assert response.status_code == 200


@pytest.mark.unit
class TestUserPreferenceTemplate:
    def test_ontology_preference_in_defaults(self):
        from iam.services.user_setting_service import DEFAULT_USER_SETTINGS

        entry = next(
            (item for item in DEFAULT_USER_SETTINGS if item["code"] == "ontology_preference"),
            None,
        )
        assert entry is not None
        names = {attr["name"] for attr in entry["attributes"]}
        assert names == {"explore_columns", "lineage_default_depth", "graph_density"}
        # options 须为 label/value 结构（前端 DynamicForm 声明式下拉契约，对齐 theme 先例）
        density = next(attr for attr in entry["attributes"] if attr["name"] == "graph_density")
        options = density["ext_data"]["options"]
        assert all(set(item) == {"label", "value"} for item in options)
        assert {item["value"] for item in options} == {"compact", "comfortable", "spacious"}


@pytest.mark.unit
class TestSystemSettingSeed:
    def test_ontology_features_in_seed(self):
        from iam.migrations.seeds.system_setting_seed import DEFAULT_SETTINGS

        entry = next(
            (item for item in DEFAULT_SETTINGS if item["code"] == "ontology_features"), None
        )
        assert entry is not None
        names = {attr["name"] for attr in entry["attributes"]}
        assert names == {
            "quality_enabled",
            "insights_enabled",
            "explorer_enabled",
            "rule_inference_enabled",
            "task_automation_enabled",
            "ingestion_max_concurrency",
        }
        # C14：任务自动触发默认关闭（种子 value 与 DEFAULT_FLAGS 同口径）
        automation = next(
            attr for attr in entry["attributes"] if attr["name"] == "task_automation_enabled"
        )
        assert automation["value"] == "false"
