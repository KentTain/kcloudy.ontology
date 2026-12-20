"""dataContract 契约实体模型（OM entity/data/dataContract.json）"""

from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class DataContractEntity(OntologyEntityBase):
    """数据契约实体（entity 引用/schema/semantics/sla 等区块在 payload）"""

    __tablename__ = "om_data_contract_entity"
    __table_comment__ = "数据契约实体"


class DataContractEntityVersion(OntologyEntityVersionBase):
    """数据契约版本历史"""

    __tablename__ = "om_data_contract_entity_version"
    __table_comment__ = "数据契约版本历史"
