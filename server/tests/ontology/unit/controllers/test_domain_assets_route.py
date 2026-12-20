"""domain OM 资产面挂载契约（C8 组3 任务 3.2/3.3）

新增 GET /domains/{id}/assets、GET /domains/name/{fqn:path}/assets、
PUT /domains/name/{fqn:path}/assets/add|remove 为 extra 域路由：必须先于
domain 工厂贪婪路由 GET /domains/name/{fqn:path} 挂载（否则多段子路径被
fqn:path 吞掉），且与工厂同名形态无 (method, 归一化路径) 冲突——框架启动期
唯一性校验 fail-loud，此处以同口径探针锚定。
"""

import pytest
from fastapi import FastAPI
from starlette.routing import Match

from ontology.controllers.domain import domain_controller
from ontology.controllers.domain.domain_controller import router as domain_extra_router
from ontology.module import OntologyModule

NEW_PATHS = (
    "/domains/name/{fqn:path}/assets",
    "/domains/{domain_id}/assets",
    "/domains/name/{fqn:path}/assets/add",
    "/domains/name/{fqn:path}/assets/remove",
)


def _app() -> FastAPI:
    app = FastAPI()
    for router, prefix, tags in OntologyModule().get_routers():
        if router is domain_extra_router or prefix == "/ontology/api/v1/domains":
            app.include_router(router, prefix=prefix, tags=tags)
    return app


def _first_match(routes, method: str, path: str):
    scope = {"type": "http", "method": method, "path": path}
    for route in routes:
        match, _child = route.matches(scope)
        if match == Match.FULL:
            return route
    return None


@pytest.mark.unit
class TestDomainAssetsMounting:
    def test_asset_paths_registered(self):
        paths = {route.path for route in domain_extra_router.routes}
        for path in NEW_PATHS:
            assert path in paths, f"domain extra 路由缺失: {path}"

    def test_extra_router_precedes_domain_factory(self):
        routers = OntologyModule().get_routers()
        extra_pos = next(
            i for i, (router, _p, _t) in enumerate(routers) if router is domain_extra_router
        )
        domain_pos = next(
            i
            for i, (_router, prefix, _t) in enumerate(routers)
            if prefix == "/ontology/api/v1/domains"
        )
        assert extra_pos < domain_pos, "domain extra 面必须先于 domain 工厂挂载"

    def test_assets_by_name_not_swallowed_by_greedy_route(self):
        app = _app()
        route = _first_match(
            app.router.routes, "GET", "/ontology/api/v1/domains/name/sales.crm/assets"
        )
        assert route is not None
        assert route.endpoint is domain_controller.list_domain_assets_by_name

    def test_assets_by_id_reachable(self):
        app = _app()
        route = _first_match(
            app.router.routes, "GET", "/ontology/api/v1/domains/dom-1/assets"
        )
        assert route is not None
        assert route.endpoint is domain_controller.list_domain_assets

    def test_bulk_add_remove_not_swallowed(self):
        app = _app()
        add_route = _first_match(
            app.router.routes, "PUT", "/ontology/api/v1/domains/name/sales/assets/add"
        )
        remove_route = _first_match(
            app.router.routes, "PUT", "/ontology/api/v1/domains/name/sales/assets/remove"
        )
        assert add_route is not None
        assert add_route.endpoint is domain_controller.add_domain_assets_bulk
        assert remove_route is not None
        assert remove_route.endpoint is domain_controller.remove_domain_assets_bulk

    def test_factory_read_routes_still_reachable(self):
        app = _app()
        detail = _first_match(app.router.routes, "GET", "/ontology/api/v1/domains/dom-1")
        assert detail is not None
        assert detail.endpoint is not domain_controller.list_domain_assets

    def test_module_routes_unique(self):
        from framework.module.route_validator import validate_route_conflicts

        validate_route_conflicts([OntologyModule()])
