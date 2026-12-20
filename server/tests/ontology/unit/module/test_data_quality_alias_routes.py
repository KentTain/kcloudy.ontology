"""质量 vendor 契约别名路由挂载单元测试（C5 任务 6.1/6.2，7.3 修订）

vendored ometa ROUTES 对质量域固定 /dataQuality 前缀，且读取面按 OM 2.x
实体模型严格 model_validate。挂载契约：契约 router 独占 /dataQuality 读取
面（工厂原形态同名 GET 与框架路由唯一性校验 RouteConflictError 冲突，
不得再别名挂载——注册序覆盖即静默遮蔽，fail-loud 禁止）；test_defs 的
testCaseResult 回写在根前缀 include 覆盖 vendor sink 落点；asset_data_plane
别名补 failedRowsSample（vendor tests_mixin PUT/GET /{id}/failedRowsSample
同形，无冲突）。
"""

import pytest

from ontology.module import OntologyModule

DQ = "/ontology/api/v1/dataQuality"


def _dq_routers():
    return [(r, p) for r, p, _t in OntologyModule().get_routers() if "/dataQuality" in p]


def _dq_full_paths():
    """(method, 归一化完整路径) 全集——复刻框架路由唯一性校验口径"""
    import re

    param = re.compile(r"\{[^}]*\}")
    entries = []
    for router, prefix in _dq_routers():
        for route in router.routes:
            methods = getattr(route, "methods", None)
            path = getattr(route, "path", None)
            if not methods or not path:
                continue
            full = param.sub("{}", f"{prefix}{path}")
            for method in methods - {"HEAD", "OPTIONS"}:
                entries.append((method, full))
    return entries


@pytest.mark.unit
class TestDataQualityAliasMounting:
    def test_alias_prefixes_exactly_two(self):
        """/dataQuality 前缀仅契约 router 与 asset_data_plane 两个 include"""
        prefixes = sorted(p for _r, p in _dq_routers())
        assert prefixes == [DQ, DQ]

    def test_dq_subtree_route_unique(self):
        """/dataQuality 子树 (method, 路径) 无重复（防静默遮蔽复发）"""
        entries = _dq_full_paths()
        assert len(entries) == len(set(entries))

    def test_vendor_result_writeback_route_reachable(self):
        """vendor 回写端点（6.2）在根前缀 include 下注册（TestSuiteWorkflow sink 落点）"""
        from ontology.controllers.quality.test_defs_controller import router as test_defs_router

        paths = {route.path for route in test_defs_router.routes}
        assert "/dataQuality/testCases/testCaseResults/{case_fqn:path}" in paths

    def test_contract_routes_registered(self):
        from ontology.controllers.quality.test_defs_controller import (
            data_quality_contract_router,
        )

        paths = {route.path for route in data_quality_contract_router.routes}
        assert "/testCases" in paths
        assert "/testSuites/{suite_id}" in paths
        assert "/testDefinitions/{definition_id}" in paths
        assert "/testDefinitions/name/{definition_fqn:path}" in paths

    def test_failed_rows_sample_reachable_under_dq(self):
        """vendor tests_mixin failedRowsSample by-id 路径经别名可达"""
        entries = _dq_full_paths()
        assert ("PUT", f"{DQ}/testCases/{{}}/failedRowsSample") in entries
        assert ("GET", f"{DQ}/testCases/{{}}/failedRowsSample") in entries
