"""metric 实体族单元测试"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.models.metric import MetricEntity
from ontology.registry import get_entity_spec
from ontology.services.metric.metric_service import metric_service


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    session.execute.return_value = result
    return session


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestMetricEntity:
    def test_spec_registered(self):
        import ontology.entities  # noqa: F401

        spec = get_entity_spec("metric")
        assert spec.collection_path == "metrics"
        assert spec.model is MetricEntity

    async def test_create_metric_stores_om_fields_in_payload(self, monkeypatch):
        # unitOfMeasurement 引用校验（C1）：unit 需已登记，此处桩掉校验
        from ontology.services.metric import metric_service as metric_module

        monkeypatch.setattr(
            metric_module.custom_unit_service, "require_unit", AsyncMock()
        )
        session = _session()
        metric = await metric_service.create_metric(
            session,
            {
                "name": "monthly_fulfillment_rate",
                "displayName": "月度履约率",
                "metricType": "ratio",
                "unitOfMeasurement": "percent",
                "granularity": "monthly",
                "expression": "fulfilled / total * 100",
            },
        )
        assert metric.fully_qualified_name == "monthly_fulfillment_rate"
        assert metric.payload["granularity"] == "monthly"
        assert metric.payload["expression"] == "fulfilled / total * 100"

    async def test_create_metric_requires_name(self):
        session = _session()
        with pytest.raises(ValueError):
            await metric_service.create_metric(session, {"displayName": "无名指标"})
