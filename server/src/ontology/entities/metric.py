"""指标域实体声明：指标"""

from ontology.models.metric import MetricEntity, MetricEntityVersion
from ontology.registry import ALL_CAPABILITIES, EntitySpec


def _guard_metric_assets_patch(spec, entity, operations: list[dict]) -> None:
    """PATCH assets 只读护栏声明（OM validateMetricPatch 对齐；守卫契约可返回 None）"""
    from ontology.services.metric.metric_asset_service import metric_asset_service

    metric_asset_service.assert_patchable(spec.entity_type, operations)


METRIC_SPEC = EntitySpec(
    entity_type="metric",
    collection_path="metrics",
    model=MetricEntity,
    version_model=MetricEntityVersion,
    permission_resource="metric",
    capabilities=ALL_CAPABILITIES,
    patch_guards=(_guard_metric_assets_patch,),
)
