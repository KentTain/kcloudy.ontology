"""C5 任务 6.2：OM CreateTestCaseResult 回写端点单元测试

vendor 契约路径 /dataQuality/testCases/testCaseResults/{fqn} 为主，
/testCases/{fqn}/testCaseResult 为同 handler 别名（堆叠装饰器）；转
put_result 唯一入口 + tester 缺省注入 + 400/404 映射 + 裸实体响应。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import EntityNotFoundError
from ontology.controllers.quality import test_defs_controller as tdc

CASE_FQN = "svc.db.public.orders.suite.case_x"
RESULT_PAYLOAD = {
    "timestamp": "2026-09-27T08:00:00+00:00",
    "testCaseStatus": "Failed",
    "result": "3 of 10 rows failed",
}


@pytest.mark.unit
class TestAddTestCaseResult:
    async def test_vendor_sink_tester_injected_when_absent(self, monkeypatch):
        captured: dict = {}

        async def fake_put(session, fqn, body):
            captured["fqn"] = fqn
            captured["body"] = body
            return {"id": "r1", "testCaseStatus": "Failed"}

        monkeypatch.setattr(tdc.trs, "put_result", fake_put)
        session = AsyncMock()
        result = await tdc.add_test_case_result(CASE_FQN, dict(RESULT_PAYLOAD), session)
        assert captured["fqn"] == CASE_FQN
        assert captured["body"]["tester"] == tdc.VENDOR_SINK_TESTER
        assert result == {"id": "r1", "testCaseStatus": "Failed"}
        session.commit.assert_awaited_once()

    async def test_explicit_tester_preserved(self, monkeypatch):
        captured: dict = {}

        async def fake_put(session, fqn, body):
            captured["body"] = body
            return {"id": "r1"}

        monkeypatch.setattr(tdc.trs, "put_result", fake_put)
        await tdc.add_test_case_result(
            CASE_FQN, {**RESULT_PAYLOAD, "tester": "builtin-runner"}, AsyncMock()
        )
        assert captured["body"]["tester"] == "builtin-runner"

    async def test_invalid_status_maps_400(self, monkeypatch):
        async def bad_put(session, fqn, body):
            raise ValueError("非法结果状态: Bogus（合法值: Success/Failed/Aborted/Queued）")

        monkeypatch.setattr(tdc.trs, "put_result", bad_put)
        with pytest.raises(HTTPException) as exc_info:
            await tdc.add_test_case_result(CASE_FQN, dict(RESULT_PAYLOAD), AsyncMock())
        assert exc_info.value.status_code == 400
        assert "非法结果状态" in exc_info.value.detail

    async def test_unknown_case_maps_404(self, monkeypatch):
        async def missing(session, fqn, body):
            raise EntityNotFoundError(f"测试用例不存在: {fqn}")

        monkeypatch.setattr(tdc.trs, "put_result", missing)
        with pytest.raises(HTTPException) as exc_info:
            await tdc.add_test_case_result("ghost.case", dict(RESULT_PAYLOAD), AsyncMock())
        assert exc_info.value.status_code == 404

    async def test_bare_entity_response_no_envelope(self, monkeypatch):
        async def fake_put(session, fqn, body):
            return {"id": "r1", "testCaseStatus": "Success"}

        monkeypatch.setattr(tdc.trs, "put_result", fake_put)
        result = await tdc.add_test_case_result(
            CASE_FQN, dict(RESULT_PAYLOAD), AsyncMock()
        )
        # OM 裸实体形态：vendor client 按实体契约解析，无 code/data 包装
        assert "code" not in result
        assert "data" not in result


@pytest.mark.unit
class TestVendorContractRoutes:
    def test_vendor_contract_path_registered(self):
        paths = {route.path for route in tdc.router.routes}
        assert (
            "/dataQuality/testCases/testCaseResults/{case_fqn:path}" in paths
        )

    def test_task_alias_path_registered_same_handler(self):
        by_path = {
            route.path: route.endpoint
            for route in tdc.router.routes
            if hasattr(route, "endpoint")
        }
        vendor = by_path.get("/dataQuality/testCases/testCaseResults/{case_fqn:path}")
        alias = by_path.get("/testCases/{case_fqn}/testCaseResult")
        assert vendor is not None
        assert vendor is alias

    def test_vendor_alias_mounted_at_data_quality_prefix(self):
        """module 挂载：test_defs router 仅根前缀——vendor sink 落点
        /dataQuality/testCases/testCaseResults/{fqn} 经由路由自身的
        /dataQuality 路径段覆盖；/dataQuality 前缀别名独属契约 router
        （路由唯一性校验禁止同名 GET 双挂载）"""
        from ontology.module import OntologyModule

        prefixes = [
            prefix
            for router, prefix, _ in OntologyModule().get_routers()
            if router is tdc.router
        ]
        assert prefixes == ["/ontology/api/v1"]
