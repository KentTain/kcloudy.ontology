"""classification 实体族模型（OM classification / tag）"""

from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class ClassificationEntity(OntologyEntityBase):
    """分类实体（OM classification/classification.json；mutuallyExclusive 在 payload）"""

    __tablename__ = "classification_entity"
    __table_comment__ = "分类实体"


class ClassificationEntityVersion(OntologyEntityVersionBase):
    """分类版本历史"""

    __tablename__ = "classification_entity_version"
    __table_comment__ = "分类版本历史"


class TagEntity(OntologyEntityBase):
    """标签实体（OM classification/tag.json；FQN = classification.tagName）"""

    __tablename__ = "tag_entity"
    __table_comment__ = "标签实体"


class TagEntityVersion(OntologyEntityVersionBase):
    """标签版本历史"""

    __tablename__ = "tag_entity_version"
    __table_comment__ = "标签版本历史"
