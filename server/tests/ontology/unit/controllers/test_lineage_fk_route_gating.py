"""FK 候选三端点权限门控：GET=read / confirm+DELETE=write（设计 3.6）"""

import inspect

import pytest

from ontology.controllers.lineage import lineage_controller as ctrl


def _dependency_permission_codes(route) -> set[str]:
    """收集路由依赖闭包里的权限码（require_permission 工厂闭包变量）"""
    codes: set[str] = set()
    for dep in getattr(route, "dependant", None).dependencies or []:
        for value in inspect.getclosurevars(dep.call).nonlocals.values():
            if isinstance(value, str) and value.startswith("ontology:"):
                codes.add(value)
    return codes


@pytest.mark.unit
class TestFkCandidateRouteGating:
    def test_fk_candidate_routes_gated(self):
        gated: dict[tuple[str, str], set[str]] = {}
        for route in ctrl.router.routes:
            key = (next(iter(route.methods)), route.path)
            gated[key] = _dependency_permission_codes(route)
        assert gated[("GET", "/lineage/fkCandidates")] == {"ontology:lineage:read"}
        assert gated[("POST", "/lineage/fkCandidates/confirm")] == {"ontology:lineage:write"}
        assert gated[("DELETE", "/lineage/fkCandidates")] == {"ontology:lineage:write"}
