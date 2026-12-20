"""数据契约域实体声明（C8：第 38 类实体）"""

from ontology.registry import (
    CAPABILITY_BULK,
    CAPABILITY_CSV,
    CAPABILITY_SOCIAL,
    DEFAULT_CAPABILITIES,
    EntitySpec,
)
from ontology.models.contract import (
    DataContractEntity,
    DataContractEntityVersion,
)
from ontology.schemas.contract.contract import DataContractCreate

# C8：dataContract 契约实体（第 38 类）；social/bulk/csv 不适用，保留 restore + fqn_ops
DATA_CONTRACT_SPEC = EntitySpec(
    entity_type="dataContract",
    collection_path="dataContracts",
    model=DataContractEntity,
    version_model=DataContractEntityVersion,
    permission_resource="datacontract",
    create_schema=DataContractCreate,
    capabilities=DEFAULT_CAPABILITIES - {CAPABILITY_BULK, CAPABILITY_SOCIAL, CAPABILITY_CSV},
)
