"""指标自定义单位单元测试（C1 矩阵 #2 customUnits）

- 服务 CRUD：租户内枚举、重名冲突 409、未登记引用 404；
- metric.unitOfMeasurement 引用校验：登记后包一层 customUnit 引用体，
  未登记拒绝创建，未携带单位时原样透传。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from ontology.models.metric import OmCustomUnit
from ontology.services.metric import metric_service as metric_module
from ontology.services.metric.custom_unit_service import custom_unit_service
from ontology.services.metric.metric_service import metric_service


def _unit(name: str) -> OmCustomUnit:
    return OmCustomUnit(
        name=name, display_name=name, description=None, payload={}, tenant_id="t1"
    )


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


def _session_with_units(units: list[OmCustomUnit]) -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = units
    result.scalars.return_value.first.side_effect = (
        lambda: units[0] if units else None
    )
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestCustomUnitService:
    async def test_list_units_returns_all(self):
        units = [_unit("pages"), _unit("requests")]
        session = _session_with_units(units)
        found = await custom_unit_service.list_units(session)
        assert [u.name for u in found] == ["pages", "requests"]

    async def test_create_unit_persists_with_tenant(self):
        session = _session_with_units([])
        unit = await custom_unit_service.create_unit(
            session,
            {"name": "pages", "displayName": "页面数", "description": "PV 单位"},
        )
        assert unit.name == "pages"
        assert unit.display_name == "页面数"
        assert unit.tenant_id == "t1"
        session.add.assert_called_once()

    async def test_create_unit_duplicate_conflicts(self):
        session = _session_with_units([_unit("pages")])
        with pytest.raises(EntityConflictError, match="pages"):
            await custom_unit_service.create_unit(session, {"name": "pages"})

    async def test_create_unit_strips_whitespace(self):
        session = _session_with_units([])
        unit = await custom_unit_service.create_unit(session, {"name": "  pages  "})
        assert unit.name == "pages"

    async def test_require_unit_missing_raises(self):
        session = _session_with_units([])
        with pytest.raises(EntityNotFoundError, match="ghost"):
            await custom_unit_service.require_unit(session, "ghost")


@pytest.mark.unit
class TestMetricUnitReference:
    def _patch_create(self, monkeypatch) -> dict:
        captured: dict = {}

        async def fake_create(self, session, *, name, payload, **kwargs):
            captured["name"] = name
            captured["payload"] = payload
            return MagicMock()

        monkeypatch.setattr(metric_module.EntityRepository, "create", fake_create)
        return captured

    async def test_registered_unit_wrapped_as_reference(self, monkeypatch):
        require_unit = AsyncMock(return_value=_unit("pages"))
        monkeypatch.setattr(metric_module.custom_unit_service, "require_unit", require_unit)
        captured = self._patch_create(monkeypatch)

        await metric_service.create_metric(
            {"session": None}, {"name": "pv", "unitOfMeasurement": "pages"}
        )
        require_unit.assert_awaited_once()
        assert captured["payload"]["unitOfMeasurement"] == {
            "type": "customUnit",
            "name": "pages",
        }

    async def test_unregistered_unit_rejected(self, monkeypatch):
        require_unit = AsyncMock(
            side_effect=EntityNotFoundError("自定义单位不存在: ghost")
        )
        monkeypatch.setattr(metric_module.custom_unit_service, "require_unit", require_unit)
        self._patch_create(monkeypatch)

        with pytest.raises(EntityNotFoundError, match="ghost"):
            await metric_service.create_metric(
                {"session": None}, {"name": "pv", "unitOfMeasurement": "ghost"}
            )

    async def test_no_unit_passthrough(self, monkeypatch):
        require_unit = AsyncMock()
        monkeypatch.setattr(metric_module.custom_unit_service, "require_unit", require_unit)
        captured = self._patch_create(monkeypatch)

        await metric_service.create_metric(
            {"session": None}, {"name": "pv", "metricType": "Count"}
        )
        require_unit.assert_not_awaited()
        assert "unitOfMeasurement" not in captured["payload"]
        assert captured["payload"]["metricType"] == "Count"

    async def test_name_excluded_from_payload(self, monkeypatch):
        monkeypatch.setattr(
            metric_module.custom_unit_service, "require_unit", AsyncMock()
        )
        captured = self._patch_create(monkeypatch)

        await metric_service.create_metric({"session": None}, {"name": "pv"})
        assert captured["name"] == "pv"
        assert "name" not in captured["payload"]
