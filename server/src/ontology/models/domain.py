"""domain 实体族模型（OM domains/domain.json、domains/dataProduct.json）"""

from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class DomainEntity(OntologyEntityBase):
    """业务域实体（domainType/parent/experts 在 payload）"""

    __tablename__ = "domain_entity"
    __table_comment__ = "业务域实体"


class DomainEntityVersion(OntologyEntityVersionBase):
    """业务域版本历史"""

    __tablename__ = "domain_entity_version"
    __table_comment__ = "业务域版本历史"


class DataProductEntity(OntologyEntityBase):
    """数据产品实体（FQN = domain.fqn.name）"""

    __tablename__ = "data_product_entity"
    __table_comment__ = "数据产品实体"


class DataProductEntityVersion(OntologyEntityVersionBase):
    """数据产品版本历史"""

    __tablename__ = "data_product_entity_version"
    __table_comment__ = "数据产品版本历史"
