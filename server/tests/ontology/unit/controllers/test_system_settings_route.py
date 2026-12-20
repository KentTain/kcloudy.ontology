"""system/settings 读面挂载契约测试（2026-11-10 监视轮 ㉜；批 G 改配置中心数据源）

profiler/auto-classification 管线构建时 vendor ometa 回读
GET /system/settings/profilerConfiguration（server_mixin.get_profiler_config_settings
→ Settings.model_validate）——平台缺该路由 404 → HTTPError 打断管线构建。
数据源 iam 配置中心 `profilerConfiguration` 块；未配置/不可达回落静态缺省。

回归（2026-11-10 真机冒烟）：config_value 给 `{}` 时 vendor Settings 大
Union 里全可空的 TaskNotificationConfiguration 排在 ProfilerConfiguration
之前，smart-union 误命中前者 → sampler 读 sampleDataConfig 报 AttributeError
打断 hr_pg_autoClassification。响应须携带 ProfilerConfiguration 独有键强制
Union 落对成员——本测试以「union 分支类型」为断言，非仅校验通过。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from ontology.controllers.graph import rdf_ontology_controller as rdf

FALLBACK_CONFIG_VALUE = {"sampleDataConfig": None}


def _make_client(monkeypatch=None, values=None, raises=False):
    session = AsyncMock()
    session.info = {}
    if monkeypatch is not None:
        client = MagicMock()
        if raises:
            client.get_system_setting = AsyncMock(side_effect=RuntimeError("配置中心不可达"))
        else:
            client.get_system_setting = AsyncMock(return_value=values)
        monkeypatch.setattr(rdf, "get_iam_client", lambda: client)

    app = FastAPI()
    app.include_router(rdf.router, prefix="/ontology/api/v1")
    app.dependency_overrides[get_db_session] = lambda: session
    return TestClient(app)


@pytest.fixture(autouse=True)
def _tenant_cleanup():
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestProfilerConfigurationSettingsRoute:
    def test_fallback_without_tenant_context(self):
        """场景：回落态（无租户上下文）
        WHEN: GET /system/settings/profilerConfiguration
        THEN: 200 且为静态缺省（config_type + config_value 含独有键）
        """
        resp = _make_client().get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["config_type"] == "profilerConfiguration"
        assert body["config_value"] == FALLBACK_CONFIG_VALUE

    def test_fallback_when_setting_missing(self, monkeypatch):
        """场景：回落态（租户未配置该块，配置中心返回 None）"""
        TenantContext.set_tenant_id("t1")
        resp = _make_client(monkeypatch, values=None).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        assert resp.json()["config_value"] == FALLBACK_CONFIG_VALUE

    def test_fallback_when_config_center_unreachable(self, monkeypatch):
        """场景：回落态（配置中心不可达 fail-open，管线构建不炸）"""
        TenantContext.set_tenant_id("t1")
        resp = _make_client(monkeypatch, raises=True).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        assert resp.json()["config_value"] == FALLBACK_CONFIG_VALUE

    def test_configured_values_passed_through(self, monkeypatch):
        """场景：配置态（采样开关 + 指标裁剪透传 vendor 形态）"""
        TenantContext.set_tenant_id("t1")
        values = {
            "storeSampleData": False,
            "readSampleData": True,
            "metricConfiguration": [{"metrics": ["rowCount"], "disabled": True}],
        }
        resp = _make_client(monkeypatch, values=values).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        config_value = resp.json()["config_value"]
        assert config_value == {
            "sampleDataConfig": {"storeSampleData": False, "readSampleData": True},
            "metricConfiguration": [{"metrics": ["rowCount"], "disabled": True}],
        }

    def test_configured_all_none_sample_only(self, monkeypatch):
        """场景：配置态边界（块存在但采样键全 None → sampleDataConfig 仍回 null 占位独有键）"""
        TenantContext.set_tenant_id("t1")
        values = {"storeSampleData": None, "readSampleData": None, "metricConfiguration": None}
        resp = _make_client(monkeypatch, values=values).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        assert resp.json()["config_value"] == FALLBACK_CONFIG_VALUE

    def test_configured_metric_configuration_non_list_ignored(self, monkeypatch):
        """场景：配置态边界（metricConfiguration 畸形非列表 → 忽略不下发，防 vendor 校验炸）"""
        TenantContext.set_tenant_id("t1")
        values = {"storeSampleData": False, "metricConfiguration": "not-a-list"}
        resp = _make_client(monkeypatch, values=values).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        assert resp.json()["config_value"] == {
            "sampleDataConfig": {"storeSampleData": False}
        }

    def test_metric_configuration_malformed_items_dropped(self, monkeypatch):
        """场景：配置态边界（项级失形丢弃——代码审查发现 iam 保存侧只验 JSON
        可解析，失形项透传会让 vendor MetricConfigurationDefinition
        extra='forbid'/枚举校验在管线构建期炸）

        未知名键/非法 metrics 枚举值/非法 dataType 枚举值/非 dict 项全部丢弃，
        合法项保留。
        """
        TenantContext.set_tenant_id("t1")
        values = {
            "metricConfiguration": [
                {"metrics": ["rowCount"], "disabled": True},
                {"unknownKey": 1},
                {"metrics": ["rowCounts"]},
                {"dataType": "NUMBR", "metrics": ["rowCount"]},
                "not-a-dict",
                {"dataType": 123},
            ],
        }
        resp = _make_client(monkeypatch, values=values).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        assert resp.json()["config_value"] == {
            "sampleDataConfig": None,
            "metricConfiguration": [{"metrics": ["rowCount"], "disabled": True}],
        }

    def test_metric_configuration_all_malformed_ignored(self, monkeypatch):
        """场景：配置态边界（全部项失形 → 不下发 metricConfiguration 键）"""
        TenantContext.set_tenant_id("t1")
        values = {
            "storeSampleData": True,
            "metricConfiguration": [{"unknownKey": 1}, {"metrics": ["nope"]}],
        }
        resp = _make_client(monkeypatch, values=values).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        assert resp.json()["config_value"] == {"sampleDataConfig": {"storeSampleData": True}}

    def test_filtered_metric_configuration_vendor_parseable(self, monkeypatch):
        """场景：过滤产物 vendor 回读（Settings.model_validate 过 = 失形过滤完整）"""
        TenantContext.set_tenant_id("t1")
        values = {
            "storeSampleData": False,
            "metricConfiguration": [
                {"dataType": "NUMBER", "metrics": ["rowCount", "mean"], "disabled": False},
                {"metrics": ["bogus"]},
            ],
        }
        resp = _make_client(monkeypatch, values=values).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        body = resp.json()
        assert body["config_value"]["metricConfiguration"] == [
            {"dataType": "NUMBER", "metrics": ["rowCount", "mean"], "disabled": False}
        ]
        ensure_vendor = __import__(
            "metadata_ingestion.vendor_bootstrap", fromlist=["ensure_vendor_on_path"]
        )
        ensure_vendor.ensure_vendor_on_path()
        from metadata.generated.schema.configuration.profilerConfiguration import (
            ProfilerConfiguration,
        )
        from metadata.generated.schema.settings.settings import Settings

        settings = Settings.model_validate(body)
        assert isinstance(settings.config_value, ProfilerConfiguration)
        assert settings.config_value.metricConfiguration[0].dataType.value == "NUMBER"


@pytest.mark.unit
class TestOmetaSettingsRoundtrip:
    """vendor 回读校验（server_mixin 消费形状）——配置态与回落态都必须命中
    ProfilerConfiguration 分支（落在 TaskNotificationConfiguration 即为回归）。"""

    def _assert_union_branch(self, body: dict) -> None:
        ensure_vendor = __import__(
            "metadata_ingestion.vendor_bootstrap", fromlist=["ensure_vendor_on_path"]
        )
        ensure_vendor.ensure_vendor_on_path()
        from metadata.generated.schema.configuration.profilerConfiguration import (
            ProfilerConfiguration,
        )
        from metadata.generated.schema.configuration.taskNotificationConfiguration import (
            TaskNotificationConfiguration,
        )
        from metadata.generated.schema.settings.settings import Settings, SettingType

        settings = Settings.model_validate(body)
        assert settings.config_type == SettingType.profilerConfiguration
        assert isinstance(settings.config_value, ProfilerConfiguration)
        assert not isinstance(settings.config_value, TaskNotificationConfiguration)
        # sampler processor.py 消费面：getattr 不再 AttributeError
        assert settings.config_value.sampleDataConfig is not None

    def test_fallback_union_routing(self):
        """场景：union 路由断言（回落态）——null 独有键强制落对分支"""
        resp = _make_client().get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        body = resp.json()
        assert body["config_value"] == FALLBACK_CONFIG_VALUE
        ensure_vendor = __import__(
            "metadata_ingestion.vendor_bootstrap", fromlist=["ensure_vendor_on_path"]
        )
        ensure_vendor.ensure_vendor_on_path()
        from metadata.generated.schema.configuration.profilerConfiguration import (
            ProfilerConfiguration,
        )
        from metadata.generated.schema.configuration.taskNotificationConfiguration import (
            TaskNotificationConfiguration,
        )
        from metadata.generated.schema.settings.settings import Settings, SettingType

        settings = Settings.model_validate(body)
        assert settings.config_type == SettingType.profilerConfiguration
        assert isinstance(settings.config_value, ProfilerConfiguration)
        assert not isinstance(settings.config_value, TaskNotificationConfiguration)
        assert settings.config_value.sampleDataConfig is None

    def test_configured_union_routing(self, monkeypatch):
        """场景：union 路由断言（配置态）——配置对象落对分支且 sampler 可读开关"""
        TenantContext.set_tenant_id("t1")
        values = {"storeSampleData": False, "readSampleData": True}
        resp = _make_client(monkeypatch, values=values).get(
            "/ontology/api/v1/system/settings/profilerConfiguration"
        )
        self._assert_union_branch(resp.json())


@pytest.mark.unit
class TestProfilerConfigurationTemplate:
    def test_template_registration(self):
        """场景：G.1 模板注册（iam DEFAULT_SETTINGS 有 profilerConfiguration 块）"""
        from iam.services.system_setting_template import DEFAULT_SETTINGS

        entry = next(
            (item for item in DEFAULT_SETTINGS if item["code"] == "profilerConfiguration"),
            None,
        )
        assert entry is not None
        names = {attr["name"] for attr in entry["attributes"]}
        assert names == {"storeSampleData", "readSampleData", "metricConfiguration"}
        # 采样开关默认与 vendor SampleDataIngestionConfig 字段默认同口径（true）
        for name in ("storeSampleData", "readSampleData"):
            attr = next(attr for attr in entry["attributes"] if attr["name"] == name)
            assert attr["data_type"] == "boolean"
            assert attr["value"] == "true"
        metric = next(
            attr for attr in entry["attributes"] if attr["name"] == "metricConfiguration"
        )
        assert metric["data_type"] == "json"
        assert metric["value"] is None
