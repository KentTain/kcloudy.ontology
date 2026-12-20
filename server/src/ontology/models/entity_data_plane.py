"""数据面独立存储模型（design.md D1 三分法：大对象/时序/run 一等观测）

- om_sample_data：样本行数据（可达 MB 级，与实体版本链解耦）
- om_profile：画像结果时序追加（tableProfile/columnProfile/systemProfile）

om_pipeline_run 迁 metadata_ingestion/models/data_plane.py（MI 底座化批 B1）
"""

from datetime import datetime

from sqlalchemy import DateTime, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel


class OmSampleData(BaseModel, TenantMixin):
    """实体样本行数据：每实体（类型+FQN）一份，整体替换读写"""

    __tablename__ = "om_sample_data"
    __table_comment__ = "实体样本数据"

    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="实体类型")
    entity_fqn: Mapped[str] = mapped_column(String(1024), nullable=False, comment="实体全限定名")
    rows: Mapped[dict] = mapped_column(JSONB, nullable=False, comment="样本数据（columns + rows）")
    sample_row_count: Mapped[int] = mapped_column(nullable=False, default=0, comment="样本行数")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "entity_type",
                "entity_fqn",
                name="uq_om_sample_data_entity",
            ),
            {"comment": cls.__table_comment__},
        )


class OmProfile(BaseModel, TenantMixin):
    """画像结果时序：按 FQN+类型+时间戳追加，时间窗/latest 查询"""

    __tablename__ = "om_profile"
    __table_comment__ = "实体数据画像时序"

    fqn: Mapped[str] = mapped_column(String(1024), nullable=False, comment="画像对象全限定名")
    column_name: Mapped[str | None] = mapped_column(
        String(256), nullable=True, comment="列画像的列名（表/系统画像为空）"
    )
    profile_type: Mapped[str] = mapped_column(
        String(32), nullable=False, comment="画像类型 table/column/system"
    )
    profiled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="画像时间戳"
    )
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False, comment="画像指标集")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index(
                "ix_om_profile_window",
                "tenant_id",
                "profile_type",
                "fqn",
                "profiled_at",
            ),
            {"comment": cls.__table_comment__},
        )
