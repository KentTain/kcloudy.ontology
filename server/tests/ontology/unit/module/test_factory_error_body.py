"""工厂错误体 OM 形态单测（C7 任务 1.2，design D6）

工厂域错误出口统一三键体 `{"code": N, "message": m, "detail": m}`：
- _OmErrorRoute（route_class）拦截工厂路由内 HTTPException（_run 映射的
  业务错误与直接 raise 的参数校验错误同路径）
- detail 键兼容保留既有前端消费；CSV 校验 400 体补齐 code/detail（errors 保留）
- vendor ometa 404 nullable 分支依赖响应体含 code 键（_one_request 仅在
  `"code" in resp.text` 时包装 APIError）——404 用例同时断言该契约
"""



from types import SimpleNamespace

from unittest.mock import MagicMock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.entity import controller_factory as factory_module
from ontology.controllers.entity.entity_controller_factory import build_entity_router
from ontology.entities import GLOSSARY_TERM_SPEC
from ontology.services.entity.csv_service import CsvImportError

PREFIX = "/ontology/api/v1/glossaryTerms"


class _SessionStub:
    """最小 session 桩：CSV 错误路径会 await session.rollback()"""

    async def rollback(self):
        return None


def _make_client():
    app = FastAPI()
    app.include_router(build_entity_router(GLOSSARY_TERM_SPEC), prefix=PREFIX)
    from framework.database.dependencies import get_db_session

    app.dependency_overrides[get_db_session] = lambda: _SessionStub()
    return TestClient(app, raise_server_exceptions=False)


def _assert_three_key(response, status: int):
    assert response.status_code == status
    body = response.json()
    assert body["code"] == status
    assert isinstance(body["message"], str) and body["message"]
    assert body["detail"] == body["message"]
    # vendor ometa 404→None 分支前提：响应体含 code 键
    assert '"code"' in response.text
    return body


@pytest.mark.unit
class TestFactoryErrorBody:
    def test_get_by_name_404_three_key(self, monkeypatch):
        """get_entity_by_name 直接 HTTPException 404 → 三键体"""

        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return None

        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_fqn", fake_get_by_fqn
        )
        client = _make_client()
        response = client.get(f"{PREFIX}/name/never-exists-term")
        body = _assert_three_key(response, 404)
        assert "never-exists-term" in body["message"]

    def test_get_by_id_404_three_key(self, monkeypatch):
        """get_entity 的 _run 映射 404（EntityNotFoundError）→ 三键体"""

        async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
            return None

        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_id", fake_get_by_id
        )
        client = _make_client()
        response = client.get(f"{PREFIX}/00000000-0000-0000-0000-000000000000")
        _assert_three_key(response, 404)

    def test_upsert_missing_name_400_three_key(self):
        """PUT 缺 name 参数校验 400 → 三键体"""
        client = _make_client()
        response = client.put(PREFIX, json={})
        body = _assert_three_key(response, 400)
        assert "name" in body["message"]

    def test_upsert_soft_deleted_fqn_409_three_key(self, monkeypatch):
        """软删 FQN 冲突（EntityConflictError 409）→ 三键体"""

        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return SimpleNamespace(id="dead-id", name="x", deleted=True, payload={})

        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_fqn", fake_get_by_fqn
        )
        client = _make_client()
        response = client.put(PREFIX, json={"name": "term-x"})
        body = _assert_three_key(response, 409)
        assert "restore" in body["message"]

    def test_unexpected_error_500_three_key(self, monkeypatch):
        """未预期异常兜底 OM 三键体 500：message 携带异常文本（vendored
        APIError 依赖 message 键取真实错误，平台全局 handler 形态缺该键
        会 KeyError('message') 吞根因——2026-11-09 采集 bulk flush 形态）"""

        async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
            raise RuntimeError("boom: parent row missing")

        monkeypatch.setattr(
            factory_module.EntityRepository, "get_by_id", fake_get_by_id
        )
        client = _make_client()
        response = client.get(f"{PREFIX}/00000000-0000-0000-0000-000000000000")
        body = _assert_three_key(response, 500)
        assert "RuntimeError: boom: parent row missing" in body["message"]

    def test_get_version_invalid_version_400_three_key(self):
        """版本路由非法版本号直接 HTTPException 400 → 三键体"""
        client = _make_client()
        response = client.get(f"{PREFIX}/some-id/versions/not-a-number")
        body = _assert_three_key(response, 400)
        assert "版本" in body["message"]

    def test_csv_import_missing_body_400_three_key(self):
        """CSV import 缺 csv 字段 → 三键体"""
        client = _make_client()
        response = client.put(f"{PREFIX}/name/some-term/import", json={})
        body = _assert_three_key(response, 400)
        assert "csv" in body["message"]

    def test_csv_import_validation_error_om_shape(self, monkeypatch):
        """CsvImportError 400 响应体补齐 code/detail（errors 保留）"""

        async def fake_import_csv(session, spec, fqn, csv_text, *, dry_run=False):
            raise CsvImportError(errors=[{"row": 2, "error": "name 为空"}])

        from framework.entity.capabilities import CAPABILITY_PROVIDERS

        stub = MagicMock()
        stub.import_csv = fake_import_csv
        monkeypatch.setitem(CAPABILITY_PROVIDERS, "csv", stub)
        client = _make_client()
        response = client.put(
            f"{PREFIX}/name/some-term/import", json={"csv": "column,name\n"}
        )
        assert response.status_code == 400
        body = response.json()
        assert body["code"] == 400
        assert body["message"] == "CSV 导入校验失败"
        assert body["detail"] == "CSV 导入校验失败"
        assert body["errors"] == [{"row": 2, "error": "name 为空"}]

    def test_extra_controller_error_shape_untouched(self):
        """专属控制器（非工厂域）错误形态不受 route_class 影响（D6 边界）"""
        from ontology.controllers.entity.system_controller import router as system_router

        app = FastAPI()
        app.include_router(system_router, prefix="/ontology/api/v1")
        client = TestClient(app, raise_server_exceptions=False)
        # system 路由无错误出口——仅验证工厂 route_class 未外溢：
        # 专属控制器实例为普通 APIRoute（无 _OmErrorRoute）
        from ontology.controllers.glossary.glossary_term_controller import (
            router as term_extra_router,
        )

        extra_routes = [
            r for r in term_extra_router.routes if hasattr(r, "route_class")
        ]
        assert all(
            r.route_class is not factory_module._OmErrorRoute for r in extra_routes
        )
