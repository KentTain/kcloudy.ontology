"""洞察域模型：Web 分析事件 / KPI 实体族 / 洞察图表实体族 / KPI 结果 / 报表数据"""

from datetime import date, datetime
from sqlalchemy import Date, DateTime, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column
from framework.database.mixins.tenant import TenantMixin
from ontology.models import BaseModel
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class OmWebAnalyticEvent(BaseModel, TenantMixin):
    """浏览采集事件：分钟桶幂等（同租户同用户同事件同实体同分钟仅一行）"""

    __tablename__ = "om_web_analytic_event"
    __table_comment__ = "Web 使用分析事件"

    user_id: Mapped[str] = mapped_column(String(64), nullable=False, comment="用户 ID")
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="事件类型枚举")
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="实体类型")
    entity_fqn: Mapped[str] = mapped_column(Text, nullable=False, comment="实体 FQN")
    event_ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="事件时间（分钟桶截断）"
    )

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "user_id",
                "event_type",
                "entity_type",
                "entity_fqn",
                "event_ts",
                name="uq_om_web_analytic_event_minute_bucket",
            ),
            Index("ix_om_web_analytic_event_lookup", "tenant_id", "event_ts"),
            {"comment": cls.__table_comment__},
        )


class OmKpiEntity(OntologyEntityBase):
    """KPI 定义（metricType/chartRef/targetValue/timeWindow 在 payload）"""

    __tablename__ = "om_kpi"
    __table_comment__ = "KPI 实体"


class OmKpiEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "om_kpi_version"
    __table_comment__ = "KPI 版本历史"


class OmInsightChartEntity(OntologyEntityBase):
    """洞察图表定义（chartType/dimensions/measures/dateRange 在 payload）"""

    __tablename__ = "om_insight_chart"
    __table_comment__ = "洞察图表实体"


class OmInsightChartEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "om_insight_chart_version"
    __table_comment__ = "洞察图表版本历史"


class OmKpiResult(BaseModel, TenantMixin):
    """KPI 评估结果：kpi_id + evaluated_at 时序追加"""

    __tablename__ = "om_kpi_result"
    __table_comment__ = "KPI 评估结果"

    kpi_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="KPI 实体 ID")
    kpi_fqn: Mapped[str] = mapped_column(String(1024), nullable=False, comment="KPI FQN")
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="评估时间窗锚点"
    )
    value: Mapped[float] = mapped_column(Numeric(20, 6), nullable=False, comment="评估值")
    target_value: Mapped[float | None] = mapped_column(
        Numeric(20, 6), nullable=True, comment="目标值快照"
    )
    met_target: Mapped[bool | None] = mapped_column(nullable=True, comment="是否达标")
    produced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="结果产出时间（新鲜度）"
    )
    detail: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, comment="评估明细")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index("ix_om_kpi_result_lookup", "tenant_id", "kpi_id", "evaluated_at"),
            {"comment": cls.__table_comment__},
        )


class OmReportData(BaseModel, TenantMixin):
    """报表数据快照：租户 + 类型 + 日期唯一，按日期幂等覆盖"""

    __tablename__ = "om_report_data"
    __table_comment__ = "洞察报表数据快照"

    report_data_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="报表类型")
    data_date: Mapped[date] = mapped_column(Date, nullable=False, comment="快照日期")
    data: Mapped[dict] = mapped_column(JSONB, nullable=False, comment="报表数据（聚合维度/度量）")

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            UniqueConstraint(
                "tenant_id",
                "report_data_type",
                "data_date",
                name="uq_om_report_data_date",
            ),
            {"comment": cls.__table_comment__},
        )
