"""术语域模型：术语表实体族 / 术语实体族 / 术语关系类型"""

from sqlalchemy import Boolean, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


SYSTEM_RELATION_TYPE_CODES = (
    "relatedTo",
    "synonymOf",
    "antonymOf",
    "hypernymOf",
    "hyponymOf",
    # OM relationshipTypes.json 对齐补齐（部分/组成/派生/参考/类层级）
    "partOf",
    "hasPart",
    "calculatedFrom",
    "usedToCalculate",
    "seeAlso",
    "subClassOf",
    "superClassOf",
)

# 运行时种子行（非默认租户首次访问注册表时惰性物化；系统行无改名入口
# （service 无 update、内置不可覆盖/删除），display_name 以此处为唯一真源——
# ensure_system_types 物化时对偏离种子的存量系统行做同步，改文案自动落库）
SEED_RELATION_TYPE_ROWS = [
    {
        "code": "relatedTo",
        "display_name": "相关",
        "description": "相关（对称，自逆）",
        "inverse_code": "relatedTo",
        "rdf_predicate": "http://www.w3.org/2004/02/skos/core#related",
        "characteristics": {"symmetric": True},
    },
    {
        "code": "synonymOf",
        "display_name": "同义词",
        "description": "同义词（对称，自逆）",
        "inverse_code": "synonymOf",
        "rdf_predicate": "http://www.w3.org/2004/02/skos/core#exactMatch",
        "characteristics": {"symmetric": True},
    },
    {
        "code": "antonymOf",
        "display_name": "反义词",
        "description": "反义词（自逆）",
        "inverse_code": "antonymOf",
        "rdf_predicate": "http://open-metadata.org/ontology#antonymOf",
        "characteristics": {"symmetric": False},
    },
    {
        "code": "hypernymOf",
        "display_name": "上位词",
        "description": "上位词（逆关系 hyponymOf；边方向 from 上位 to 下位对齐 C13 约定）",
        "inverse_code": "hyponymOf",
        "rdf_predicate": "http://www.w3.org/2004/02/skos/core#broader",
        "characteristics": {"symmetric": False},
    },
    {
        "code": "hyponymOf",
        "display_name": "下位词",
        "description": "下位词（逆关系 hypernymOf）",
        "inverse_code": "hypernymOf",
        "rdf_predicate": "http://www.w3.org/2004/02/skos/core#narrower",
        "characteristics": {"symmetric": False},
    },
    {
        "code": "partOf",
        "display_name": "部分",
        "description": "本概念是另一概念的组成部分（逆关系 hasPart）",
        "inverse_code": "hasPart",
        "rdf_predicate": "http://open-metadata.org/ontology#partOf",
        "characteristics": {"symmetric": False},
    },
    {
        "code": "hasPart",
        "display_name": "包含部分",
        "description": "本概念包含另一概念作为组成部分（逆关系 partOf）",
        "inverse_code": "partOf",
        "rdf_predicate": "http://open-metadata.org/ontology#hasPart",
        "characteristics": {"symmetric": False},
    },
    {
        "code": "calculatedFrom",
        "display_name": "计算自",
        "description": "本概念或指标由另一概念计算派生（逆关系 usedToCalculate）",
        "inverse_code": "usedToCalculate",
        "rdf_predicate": "http://open-metadata.org/ontology#calculatedFrom",
        "characteristics": {"symmetric": False},
    },
    {
        "code": "usedToCalculate",
        "display_name": "用于计算",
        "description": "本概念用于另一概念或指标的计算（逆关系 calculatedFrom）",
        "inverse_code": "calculatedFrom",
        "rdf_predicate": "http://open-metadata.org/ontology#usedToCalculate",
        "characteristics": {"symmetric": False},
    },
    {
        "code": "seeAlso",
        "display_name": "另见",
        "description": "提供补充上下文的相关概念（对称，自逆）",
        "inverse_code": "seeAlso",
        "rdf_predicate": "http://www.w3.org/2000/01/rdf-schema#seeAlso",
        "characteristics": {"symmetric": True},
    },
    {
        "code": "subClassOf",
        "display_name": "子类",
        "description": "本概念的每个实例也是目标概念的实例——断言子类包含，目标概念属性适用于本概念（逆关系 superClassOf）",
        "inverse_code": "superClassOf",
        "rdf_predicate": "http://www.w3.org/2000/01/rdf-schema#subClassOf",
        "characteristics": {"symmetric": False},
    },
    {
        "code": "superClassOf",
        "display_name": "超类",
        "description": "目标概念的每个实例也是本概念的实例（逆关系 subClassOf）",
        "inverse_code": "subClassOf",
        "rdf_predicate": "http://open-metadata.org/ontology#superClassOf",
        "characteristics": {"symmetric": False},
    },
]

class GlossaryEntity(OntologyEntityBase):
    """术语表实体（OM data/glossary.json）"""

    __tablename__ = "glossary_entity"
    __table_comment__ = "术语表实体"


class GlossaryEntityVersion(OntologyEntityVersionBase):
    """术语表版本历史"""

    __tablename__ = "glossary_entity_version"
    __table_comment__ = "术语表版本历史"


class GlossaryTermEntity(OntologyEntityBase):
    """术语实体（OM data/glossaryTerm.json；parent/reviewers/status 等在 payload）"""

    __tablename__ = "glossary_term_entity"
    __table_comment__ = "术语实体"


class GlossaryTermEntityVersion(OntologyEntityVersionBase):
    """术语版本历史"""

    __tablename__ = "glossary_term_entity_version"
    __table_comment__ = "术语版本历史"


class TermRelationType(BaseModel, TenantMixin):
    """术语关系类型注册表：租户内 (tenant_id, code) 唯一"""

    __tablename__ = "om_term_relation_type"
    __table_comment__ = "术语关系类型注册表"

    code: Mapped[str] = mapped_column(String(64), nullable=False, comment="类型代码（relatedTo/synonymOf/.../自定义）")
    display_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="展示名")
    description: Mapped[str | None] = mapped_column(String(1024), nullable=True, comment="说明")
    inverse_code: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="逆关系类型 code（hypernymOf ↔ hyponymOf）")
    rdf_predicate: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="RDF 谓词（SKOS 对齐）")
    characteristics: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}", comment='特征（首期仅 {"symmetric": bool}）'
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False, comment="system | user")
    system_defined: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="内置类型保护标记（不可改删）")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "code",
                name=f"uq_{cls.__tablename__}_tenant_code",
            ),
            {"comment": cls.__table_comment__},
        )
