"""rdf 检索控制器门禁单元测试（C14 任务 4.2）

403 形态按 house 模式经路由依赖闭包内省断言（require_permission
工厂闭包变量，relation-type 控制器同法）；termSuggestions 四端点
统一 ontology:asset:read。
"""

import inspect

import pytest

from ontology.controllers.search import rdf_search_controller as ctrl


def _dependency_permission_codes(route) -> set[str]:
    """收集路由依赖闭包里的权限码（require_permission 工厂闭包变量）"""
    codes: set[str] = set()
    for dep in getattr(route, "dependant", None).dependencies or []:
        for value in inspect.getclosurevars(dep.call).nonlocals.values():
            if isinstance(value, str) and value.startswith("ontology:"):
                codes.add(value)
    return codes


@pytest.mark.unit
class TestRdfSearchRouteGating:
    """rdf 检索四端点统一门控 ontology:asset:read"""

    def test_routes_gated_with_asset_read(self):
        gated: dict[tuple[str, str], set[str]] = {}
        for route in ctrl.router.routes:
            key = (next(iter(route.methods)), route.path)
            gated[key] = _dependency_permission_codes(route)
        assert gated[("GET", "/rdf/search/semantic")] == {"ontology:asset:read"}
        assert gated[("GET", "/rdf/search/similar/{entityType}/{entityId}")] == {
            "ontology:asset:read"
        }
        assert gated[("GET", "/rdf/search/recommendations/{userId}")] == {
            "ontology:asset:read"
        }
        assert gated[
            ("GET", "/rdf/search/termSuggestions/{entityType}/{entityId}")
        ] == {"ontology:asset:read"}

    def test_term_suggestions_limit_bounds_declared(self):
        """limit 1-50 默认 10（Query 校验元数据断言）"""
        route = next(
            route
            for route in ctrl.router.routes
            if getattr(route, "path", "") == "/rdf/search/termSuggestions/{entityType}/{entityId}"
        )
        param = next(
            p
            for p in route.dependant.query_params
            if p.name == "limit"
        )
        assert param.default == 10
        metadata = param.field_info.metadata
        assert any(getattr(item, "ge", None) == 1 for item in metadata)
        assert any(getattr(item, "le", None) == 50 for item in metadata)
