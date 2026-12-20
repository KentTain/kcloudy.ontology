"""实体序列化（兼容壳）

通用实现已下沉 framework/entity/serializer.py；资产族引用富化与表列
FQN 物化声明迁 ontology/services/asset/asset_serializer_declarations.py
（导入壳即完成注册表登记）。保留原导入路径，消费者零改动。
"""

from framework.entity.serializer import (
    HEAVY_FIELDS,
    RESERVED_PAYLOAD_KEYS,
    asset_service_fqn,
    build_service_reference,
    enrich_children_count,
    enrich_entity_references,
    enrich_term_count,
    entity_to_om_dict,
    inject_service_reference,
    normalize_tag_sources,
    version_row_to_om_dict,
)
from ontology.services.asset.asset_serializer_declarations import (  # noqa: F401 导入即登记
    ASSET_PARENT_REFS,
    ASSET_SERVICE_TYPE,
    _materialize_column_fqns,
)

__all__ = [
    "ASSET_PARENT_REFS",
    "ASSET_SERVICE_TYPE",
    "HEAVY_FIELDS",
    "RESERVED_PAYLOAD_KEYS",
    "_materialize_column_fqns",
    "asset_service_fqn",
    "build_service_reference",
    "enrich_children_count",
    "enrich_entity_references",
    "enrich_term_count",
    "entity_to_om_dict",
    "inject_service_reference",
    "normalize_tag_sources",
    "version_row_to_om_dict",
]
