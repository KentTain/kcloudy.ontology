"""告警通知域实体声明：事件订阅 / 通知模板"""

from ontology.entities.capabilities import NO_BULK_CAPABILITIES
from ontology.models.alerts import (
    OmEventSubscriptionEntity,
    OmEventSubscriptionEntityVersion,
    OmNotificationTemplateEntity,
    OmNotificationTemplateEntityVersion,
)
from ontology.registry import EntitySpec

EVENT_SUBSCRIPTION_SPEC = EntitySpec(
    entity_type="eventSubscription",
    collection_path="eventSubscriptions",
    model=OmEventSubscriptionEntity,
    version_model=OmEventSubscriptionEntityVersion,
    permission_resource="alert",
    capabilities=NO_BULK_CAPABILITIES,
)

NOTIFICATION_TEMPLATE_SPEC = EntitySpec(
    entity_type="notificationTemplate",
    collection_path="notificationTemplates",
    model=OmNotificationTemplateEntity,
    version_model=OmNotificationTemplateEntityVersion,
    permission_resource="template",
    capabilities=NO_BULK_CAPABILITIES,
)
