"""实体关系边表（OM entity_relationship 等价，design.md D2）

承载术语 typed 关系、后续阶段的 ownerOf/tagOf/termOf/lineage 等边。
"""

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel


class EntityRelationEdge(BaseModel, TenantMixin):
    """实体间有向边；relation 为关系类别（termRelation/tagOf/ownerOf/lineage...）"""

    __tablename__ = "entity_relation"
    __table_comment__ = "实体关系边表"

    from_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True, comment="起点实体 ID")
    to_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True, comment="终点实体 ID")
    from_entity: Mapped[str] = mapped_column(String(64), nullable=False, comment="起点实体类型")
    to_entity: Mapped[str] = mapped_column(String(64), nullable=False, comment="终点实体类型")
    relation: Mapped[str] = mapped_column(String(64), nullable=False, comment="关系类别")
    edge_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, comment="关系细节（如 relationType/列级血缘）")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "from_id",
                "to_id",
                "relation",
                name=f"uq_{cls.__tablename__}_edge",
            ),
            {"comment": cls.__table_comment__},
        )
