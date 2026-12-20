"""KPI 单数别名路由挂载契约测试（2026-11-09 监视轮 ㉙）

前端 OM 客户端 kpi.ts/my-data.ts 整族按 /kpi 单数形状消费（list/getByName/
getResult 按 fqn），而实体工厂只挂 /kpis 复数——单数请求被工厂贪婪段吞成
404（GET /ontology/api/v1/kpi 404×3，dataQuality 看板同源页面）。修复 =
同 KPI_SPEC 重复构建工厂挂 /kpi 全族别名 + insights 按 fqn 结果子资源。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import ontology.controllers.insights.kpi_insights_controller as kpi_module
from ontology.controllers.entity.entity_controller_factory import build_entity_router
from ontology.controllers.insights.kpi_insights_controller import router as kpi_insights_router
from ontology.entities.insights import KPI_SPEC
from framework.database.dependencies import get_db_session


def _make_client() -> TestClient:
    """复刻 module.py 挂载次序：insights（根前缀）先于 /kpi 别名工厂"""
    app = FastAPI()
    app.dependency_overrides[get_db_session] = lambda: None
    app.include_router(kpi_insights_router, prefix="/ontology/api/v1")
    app.include_router(build_entity_router(KPI_SPEC), prefix="/ontology/api/v1/kpi")
    return TestClient(app)


@pytest.mark.unit
class TestKpiSingularAliasRoute:
    def _patch_kpi_entity(self, monkeypatch):
        async def fake_get_by_fqn(session, fqn, **kwargs):
            return SimpleNamespace(id="kpi-1")

        monkeypatch.setattr(
            kpi_module.kpi_repository, "get_by_fqn", AsyncMock(side_effect=fake_get_by_fqn)
        )

    def test_get_kpi_result_by_fqn_resolves_entity(self, monkeypatch):
        """场景：getResult 按 fqn 寻址
        WHEN: GET /kpi/{fqn}/kpiResult
        THEN: fqn 解析出实体 id 后复用 insights service，200 返回结果列表
        """
        self._patch_kpi_entity(monkeypatch)
        monkeypatch.setattr(
            kpi_module.iks, "require_kpi", AsyncMock(return_value=object())
        )
        monkeypatch.setattr(
            kpi_module.iks,
            "list_kpi_results",
            AsyncMock(return_value=[{"day": 1, "count": 5}]),
        )
        resp = _make_client().get(
            "/ontology/api/v1/kpi/kpi.hr_pg/kpiResult?limit=10"
        )
        assert resp.status_code == 200
        assert resp.json() == {"results": [{"day": 1, "count": 5}]}
        # 模块级 list_kpi_results 转发 iks.list_kpi_results(session, kpi_id, ...)——session 首位
        assert kpi_module.iks.list_kpi_results.await_args.args[1] == "kpi-1"

    def test_latest_kpi_result_by_fqn(self, monkeypatch):
        """场景：latestKpiResult 按 fqn 寻址
        WHEN: GET /kpi/{fqn}/latestKpiResult
        THEN: 200 返回最近结果
        """
        self._patch_kpi_entity(monkeypatch)
        monkeypatch.setattr(
            kpi_module.iks, "require_kpi", AsyncMock(return_value=object())
        )
        monkeypatch.setattr(
            kpi_module.iks, "latest_kpi_result", AsyncMock(return_value={"value": 1})
        )
        resp = _make_client().get(
            "/ontology/api/v1/kpi/kpi.hr_pg/latestKpiResult"
        )
        assert resp.status_code == 200
        assert resp.json() == {"value": 1}

    def test_fqn_result_route_registered_before_factory_greedy(self):
        """场景：挂载次序约束（insights 两段字面尾段路由先于工厂 /name/{fqn:path}）
        WHEN: 检查路由表
        THEN: /kpi/{fqn}/kpiResult 先注册，/kpi/name/{fqn:path} 不会吞尾段
            恰为 kpiResult 的 getByName 之外的真实结果请求
        """
        app = FastAPI()
        app.include_router(kpi_insights_router, prefix="/ontology/api/v1")
        app.include_router(build_entity_router(KPI_SPEC), prefix="/ontology/api/v1/kpi")
        paths = [getattr(route, "path", "") for route in app.routes]
        result_idx = next(
            i for i, p in enumerate(paths) if p.endswith("/kpi/{kpi_fqn}/kpiResult")
        )
        name_idx = next(
            i for i, p in enumerate(paths) if p.endswith("/kpi/name/{fqn:path}")
        )
        assert result_idx < name_idx


@pytest.mark.unit
class TestStoredProcedureCodeSchema:
    """SP bulk 写回契约回归（2026-11-09 监视轮 ㉚）

    OM CreateStoredProcedure.storedProcedureCode 是 StoredProcedureCode 对象
    （vendor bulk sink 序列化为 {language, code} dict 直传），str 契约把 dict
    拒掉 → PUT storedProcedures/bulk 500、hr_metadata_ingestion failed。
    """

    def test_dict_form_accepted(self):
        from ontology.schemas.asset.assets_v2.create_schemas import StoredProcedureCreate

        m = StoredProcedureCreate(
            name="vector_to_float4",
            parent="svc.db.schema",
            storedProcedureCode={"language": "SQL", "code": "..."},
        )
        assert m.storedProcedureCode == {"language": "SQL", "code": "..."}

    def test_str_form_still_accepted(self):
        from ontology.schemas.asset.assets_v2.create_schemas import StoredProcedureCreate

        m = StoredProcedureCreate(name="sp", parent="svc.db.schema", storedProcedureCode="code")
        assert m.storedProcedureCode == "code"
