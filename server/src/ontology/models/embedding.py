"""实体向量索引模型（hybrid 检索向量召回侧）"""

from pgvector.sqlalchemy import Vector
from sqlalchemy import Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel

# 与平台既有 pgvector 先例一致的维度（ai graph_entity / document segment 均 1024）
EMBEDDING_DIM = 1024


class EntityEmbedding(BaseModel, TenantMixin):
    """实体嵌入向量：每实体一行（跨实体类型共用），供向量召回"""

    __tablename__ = "entity_embedding"
    __table_comment__ = "实体嵌入向量表"

    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="实体类型")
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="实体 ID")
    content_text: Mapped[str] = mapped_column(Text, nullable=False, comment="参与向量化的文本")
    embedding: Mapped[list] = mapped_column(Vector(EMBEDDING_DIM), nullable=False, comment="实体文本向量")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "entity_type",
                "entity_id",
                name=f"uq_{cls.__tablename__}_entity",
            ),
            Index("ix_ontology_entity_embedding_entity_id", "entity_id"),
            Index(
                "ix_ontology_entity_embedding_hnsw",
                "embedding",
                postgresql_using="hnsw",
                postgresql_ops={"embedding": "vector_cosine_ops"},
            ),
            {"comment": cls.__table_comment__},
        )
