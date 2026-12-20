"""内置实体注册：import 即登记到 ENTITY_REGISTRY（幂等）。

按功能域拆分（glossary/classification/…/contract），本 __init__ 聚合并 re-export
全部 SPEC 常量与 capability 矩阵——`from ontology.entities import GLOSSARY_SPEC`
等既有 import 路径零改动；登记顺序与拆分前单文件严格一致（ENTITY_REGISTRY 语义不变）。
"""

from dataclasses import replace as _replace

from ontology.entities.alerts import EVENT_SUBSCRIPTION_SPEC, NOTIFICATION_TEMPLATE_SPEC
from ontology.entities.asset import (
    ASSET_ENTITY_TYPES,
    ASSET_SPECS,
    ASSET_V2_ENTITY_TYPES,
    ASSET_V2_SPECS,
)
from ontology.entities.capabilities import (
    NO_BULK_CAPABILITIES,
    NO_SOCIAL_CAPABILITIES,
    NO_SOCIAL_WITH_CSV_CAPABILITIES,
    QUERY_ONLY_BULK_CAPABILITIES,
)
from ontology.entities.classification import CLASSIFICATION_SPEC, TAG_SPEC
from ontology.entities.contract import DATA_CONTRACT_SPEC
from ontology.entities.domain import DATA_PRODUCT_SPEC, DOMAIN_SPEC
from ontology.entities.glossary import GLOSSARY_SPEC, GLOSSARY_TERM_SPEC
from ontology.entities.insights import INSIGHT_CHART_SPEC, KPI_SPEC
from ontology.entities.metric import METRIC_SPEC
from ontology.entities.quality import (
    TEST_CASE_SPEC,
    TEST_DEFINITION_SPEC,
    TEST_SUITE_SPEC,
)
from ontology.registry import EntitySpec, register_entity

__all__ = [
    "GLOSSARY_SPEC",
    "GLOSSARY_TERM_SPEC",
    "CLASSIFICATION_SPEC",
    "TAG_SPEC",
    "METRIC_SPEC",
    "DOMAIN_SPEC",
    "DATA_PRODUCT_SPEC",
    "ASSET_ENTITY_TYPES",
    "ASSET_SPECS",
    "ASSET_V2_ENTITY_TYPES",
    "ASSET_V2_SPECS",
    "TEST_SUITE_SPEC",
    "TEST_CASE_SPEC",
    "EVENT_SUBSCRIPTION_SPEC",
    "NOTIFICATION_TEMPLATE_SPEC",
    "KPI_SPEC",
    "INSIGHT_CHART_SPEC",
    "TEST_DEFINITION_SPEC",
    "DATA_CONTRACT_SPEC",
    "NO_SOCIAL_CAPABILITIES",
    "NO_SOCIAL_WITH_CSV_CAPABILITIES",
    "QUERY_ONLY_BULK_CAPABILITIES",
    "NO_BULK_CAPABILITIES",
]

# 全部已登记实体类型的聚合视图（图谱投影/跨类型解析用）
# 全部已登记实体类型的聚合视图（图谱投影/跨类型解析用）——注册表快照
# （服务族与管线 owner=meta 归 mi 登记，PEP 562 惰性快照保证取到全量；
# 批 D5 该视图退役，消费方直用 iter_entity_specs）


def _register_idempotent(spec: EntitySpec) -> None:
    if spec.owner is None:
        # 声明归属本模块（MI 底座化批 A11：跨模块按归属迭代的前提）——
        # mi 侧实体自声明 owner="meta"，非空即非本模块 spec 不改写
        spec = _replace(spec, owner="ontology")
    try:
        register_entity(spec)
    except ValueError:
        pass  # 已登记（重复 import）


_register_idempotent(GLOSSARY_SPEC)
_register_idempotent(GLOSSARY_TERM_SPEC)
_register_idempotent(CLASSIFICATION_SPEC)
_register_idempotent(TAG_SPEC)
_register_idempotent(METRIC_SPEC)
_register_idempotent(DOMAIN_SPEC)
_register_idempotent(DATA_PRODUCT_SPEC)
for _asset_spec in ASSET_SPECS.values():
    _register_idempotent(_asset_spec)
for _v2_asset_spec in ASSET_V2_SPECS.values():
    _register_idempotent(_v2_asset_spec)
_register_idempotent(TEST_SUITE_SPEC)
_register_idempotent(TEST_CASE_SPEC)
_register_idempotent(EVENT_SUBSCRIPTION_SPEC)
_register_idempotent(NOTIFICATION_TEMPLATE_SPEC)
_register_idempotent(KPI_SPEC)
_register_idempotent(INSIGHT_CHART_SPEC)
_register_idempotent(TEST_DEFINITION_SPEC)
_register_idempotent(DATA_CONTRACT_SPEC)

