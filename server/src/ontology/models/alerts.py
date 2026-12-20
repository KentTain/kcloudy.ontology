"""告警与通知域模型（三期 add-ontology-subdomains）

- OmEventSubscriptionEntity(+Version)：EventSubscription 实体（引擎标准形状，
  订阅条件/目的地存 payload）
- OmNotificationTemplateEntity(+Version)：NotificationTemplate 实体
- OmAlertDelivery：投递观测记录（成功/失败/重试计数，运行观测端点聚合源）
"""

from datetime import datetime

from framework.database.mixins.tenant import TenantMixin
from sqlalchemy import DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from ontology.models import BaseModel
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase


class OmEventSubscriptionEntity(OntologyEntityBase):
    """事件订阅（destination/filter/enabled 在 payload）"""

    __tablename__ = "om_event_subscription"
    __table_comment__ = "告警事件订阅实体"


class OmEventSubscriptionEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "om_event_subscription_version"
    __table_comment__ = "事件订阅版本历史"


class OmNotificationTemplateEntity(OntologyEntityBase):
    """通知模板（templateBody/变量白名单在 payload）"""

    __tablename__ = "om_notification_template"
    __table_comment__ = "通知模板实体"


class OmNotificationTemplateEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "om_notification_template_version"
    __table_comment__ = "通知模板版本历史"


class OmAlertDelivery(BaseModel, TenantMixin):
    """投递观测记录：alert 消费者写，运行观测端点读"""

    __tablename__ = "om_alert_delivery"
    __table_comment__ = "告警投递观测"

    subscription_id: Mapped[str] = mapped_column(String(36), nullable=False, comment="订阅 ID")
    subscription_name: Mapped[str] = mapped_column(String(256), nullable=False, comment="订阅名称")
    event_id: Mapped[str] = mapped_column(String(64), nullable=False, comment="触发事件 ID")
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="变更类型")
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="实体类型")
    entity_fqn: Mapped[str] = mapped_column(String(1024), nullable=False, comment="实体 FQN")
    destination_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="目的地类型")
    destination_url: Mapped[str] = mapped_column(String(1024), nullable=False, comment="目的地地址")
    status: Mapped[str] = mapped_column(String(16), nullable=False, comment="success/failed/dead")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1, comment="投递尝试次数")
    last_error: Mapped[str | None] = mapped_column(String(2048), nullable=True, comment="最近错误")
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="成功投递时间"
    )

    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index("ix_om_alert_delivery_sub", "tenant_id", "subscription_id", "created_at"),
            Index("ix_om_alert_delivery_status", "tenant_id", "status"),
            {"comment": cls.__table_comment__},
        )
