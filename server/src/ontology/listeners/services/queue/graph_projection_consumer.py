"""图谱投影任务消费（EntityChangedEvent 语义经任务队列承载）

失败语义：execute 抛异常由骨架置 FAILED 可重试；实体缺失/软删时
project_entity 内部摘除图中节点（幂等）。
"""

import asyncio

from asyncpg.exceptions import InternalServerError
from loguru import logger
from sqlalchemy.exc import DBAPIError

from framework.database.dependencies import get_task_session
from framework.tasks.consumer import TaskConsumer
from framework.tasks.service import TaskContext
from framework.tasks.store_protocol import TaskRecord
from ontology.services.graph.age_graph_service import age_graph_service

_logger = logger.bind(name=__name__)

GRAPH_PROJECTION_TASK_TYPE = "ontology_graph_projection"
GRAPH_PROJECTION_TASK_QUEUE = "ontology_graph_projection_tasks"


async def submit_graph_projection_task(
    session, entity_type: str, entity_id: str
) -> None:
    """事务内投递图谱投影任务（与实体写同事务原子）"""
    from framework.tasks.service import task_service

    await task_service.submit(
        session,
        task_type=GRAPH_PROJECTION_TASK_TYPE,
        queue=GRAPH_PROJECTION_TASK_QUEUE,
        config_snapshot={"entityType": entity_type, "entityId": entity_id},
        resource_type=entity_type,
        resource_id=entity_id,
    )


class GraphProjectionTaskConsumer(TaskConsumer):
    """元数据级图谱投影消费者"""

    task_type = GRAPH_PROJECTION_TASK_TYPE
    queue = GRAPH_PROJECTION_TASK_QUEUE

    async def execute(self, task: TaskRecord, ctx: TaskContext) -> None:
        config = task.config_snapshot or {}
        entity_type = config.get("entityType", "")
        entity_id = config.get("entityId", "")
        if not entity_type or not entity_id:
            raise ValueError(f"图谱投影任务缺少参数: {config}")

        from framework.tenant.context import TenantContext

        tenant_id = config.get("tenantId")
        if tenant_id:
            TenantContext.set_tenant_id(tenant_id)

        # AGE 并发目录冲突（并发消费者同时 MERGE/DETACH DELETE 同图节点）：
        # 「Entity failed to be updated」为瞬时错误，新会话重放投影通常即成功；
        # 骨架对异常直接写 FAILED 终态，故此处做有界重试
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                async with get_task_session() as session:
                    graph_name = await age_graph_service.project_entity(
                        session, entity_type=entity_type, entity_id=entity_id
                    )
                    await session.commit()
                _logger.info(f"图谱投影完成: {graph_name}/{entity_type}/{entity_id}")
                await ctx.finish_success(
                    {"graph": graph_name}, current_step="finished"
                )
                return
            except (InternalServerError, DBAPIError) as exc:
                if "Entity failed to be updated" not in str(exc) or attempt == 2:
                    raise
                last_error = exc
                _logger.warning(
                    f"AGE 节点并发更新冲突，第 {attempt + 1}/3 次重试: "
                    f"{entity_type}/{entity_id}: {exc}"
                )
                await asyncio.sleep(0.5 * (attempt + 1))
        raise last_error  # pragma: no cover（重试耗尽已在上层 raise）


graph_projection_task_consumer = GraphProjectionTaskConsumer()


async def setup_graph_projection_consumer() -> None:
    await graph_projection_task_consumer.start()


async def cleanup_graph_projection_consumer() -> None:
    await graph_projection_task_consumer.stop()
