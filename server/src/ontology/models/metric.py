"""metric 实体模型（OM data/metric.json）"""

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class MetricEntity(OntologyEntityBase):
    """指标实体（metricType/unitOfMeasurement/granularity/expression 在 payload）"""

    __tablename__ = "metric_entity"
    __table_comment__ = "指标实体"


class MetricEntityVersion(OntologyEntityVersionBase):
    """指标版本历史"""

    __tablename__ = "metric_entity_version"
    __table_comment__ = "指标版本历史"


class OmCustomUnit(BaseModel, TenantMixin):
    """指标自定义单位（design.md D7：独立可枚举资源，非引擎注册实体）"""

    __tablename__ = "om_custom_unit"
    __table_comment__ = "指标自定义单位"

    name: Mapped[str] = mapped_column(String(256), nullable=False, index=True, comment="单位名（租户内唯一）")
    display_name: Mapped[str | None] = mapped_column(String(256), nullable=True, comment="展示名")
    description: Mapped[str | None] = mapped_column(String(1024), nullable=True, comment="描述")
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, comment="扩展属性")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint("tenant_id", "name", name="uq_om_custom_unit_tenant_name"),
            {"comment": cls.__table_comment__},
        )
