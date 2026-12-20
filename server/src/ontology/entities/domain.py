"""域与数据产品域实体声明"""

from ontology.models.domain import (
    DataProductEntity,
    DataProductEntityVersion,
    DomainEntity,
    DomainEntityVersion,
)
from ontology.registry import EntitySpec

DOMAIN_SPEC = EntitySpec(
    entity_type="domain",
    collection_path="domains",
    model=DomainEntity,
    version_model=DomainEntityVersion,
    permission_resource="domain",
)

DATA_PRODUCT_SPEC = EntitySpec(
    entity_type="dataProduct",
    collection_path="dataProducts",
    model=DataProductEntity,
    version_model=DataProductEntityVersion,
    permission_resource="dataproduct",
)
