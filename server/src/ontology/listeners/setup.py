"""ontology 模块监听器生命周期管理"""

from ontology.listeners.services.events.api_tool_imported_listener import (
    cleanup_api_tool_imported_listener,
    setup_api_tool_imported_listener,
)
from ontology.listeners.services.queue.embedding_consumer import (
    cleanup_entity_embedding_consumer,
    setup_entity_embedding_consumer,
)
from ontology.listeners.services.queue.graph_projection_consumer import (
    cleanup_graph_projection_consumer,
    setup_graph_projection_consumer,
)
from ontology.listeners.services.queue.ontology_job_consumer import (
    cleanup_ontology_job_consumer,
    setup_ontology_job_consumer,
)
from ontology.services.alerts.alerts_service import (
    cleanup_alert_consumers,
    setup_alert_consumers,
)
from ontology.services.entity.entity_hard_delete_service import (
    cleanup_entity_hard_delete_consumer,
    setup_entity_hard_delete_consumer,
)
from ontology.services.collaboration.task_automation_service import (
    cleanup_task_automation_consumer,
    setup_task_automation_consumer,
)


async def setup_listeners(settings) -> None:
    """启动模块队列/事件消费者"""
    await setup_entity_embedding_consumer()
    await setup_graph_projection_consumer()
    await setup_ontology_job_consumer()
    await setup_entity_hard_delete_consumer()
    await setup_alert_consumers()
    await setup_task_automation_consumer()
    await setup_api_tool_imported_listener()


async def cleanup_listeners() -> None:
    """停止模块队列/事件消费者"""
    await cleanup_api_tool_imported_listener()
    await cleanup_task_automation_consumer()
    await cleanup_alert_consumers()
    await cleanup_entity_hard_delete_consumer()
    await cleanup_graph_projection_consumer()
    await cleanup_entity_embedding_consumer()
    await cleanup_ontology_job_consumer()
