"""实体向量化任务消费（framework TaskConsumer 骨架适配）

失败语义：execute 抛异常由骨架置 FAILED 可重试（relay 心跳/重投兜底），
不阻塞实体写入（任务在业务事务内已原子投递）。
瞬时网络抖动（上游 5xx/连接错）在消费侧指数退避吸收（5/15/45s 三次），
阻断「失败→relay 立即重投」短窗风暴（历史风暴窗 30~90 秒）。
"""

import asyncio

import httpx
from loguru import logger

from framework.database.dependencies import get_task_session
from framework.tasks.consumer import TaskConsumer
from framework.tasks.service import TaskContext
from framework.tasks.store_protocol import TaskRecord
from ontology.services.search.embedding_provider import get_embedding_provider
from ontology.services.search.embedding_service import (
    EMBEDDING_TASK_QUEUE,
    EMBEDDING_TASK_TYPE,
    build_embedding_text,
    load_entity,
    upsert_embedding,
)

_logger = logger.bind(name=__name__)

# 退避档位（秒）：覆盖历史抖动窗（30~90 秒）后仍失败才放行 FAILED→relay 重投
_EMBED_RETRY_BACKOFF_SECONDS = (5, 15, 45)


async def _embed_with_backoff(text: str) -> list[list[float]]:
    """向量模型调用退避包装：瞬时网络错（5xx/连接错）指数退避重试。

    空向量（未配向量模型）不属网络错，不在此重试（调用方告警跳过）。
    """
    provider = get_embedding_provider()
    for attempt, delay in enumerate((*_EMBED_RETRY_BACKOFF_SECONDS, None)):
        try:
            return await provider.embed([text])
        except (httpx.HTTPStatusError, httpx.TransportError) as exc:
            if delay is None:
                raise
            status = getattr(getattr(exc, "response", None), "status_code", None)
            _logger.warning(
                f"嵌入调用瞬时失败（{exc.__class__.__name__}"
                f"{f' HTTP {status}' if status else ''}），{delay}s 后第 {attempt + 1} 次退避重试"
            )
            await asyncio.sleep(delay)
    raise RuntimeError("unreachable")  # pragma: no cover - 循环结构保证


class EntityEmbeddingTaskConsumer(TaskConsumer):
    """实体向量化消费者：载入实体 -> 构建文本 -> 取向量 -> upsert"""

    task_type = EMBEDDING_TASK_TYPE
    queue = EMBEDDING_TASK_QUEUE

    async def execute(self, task: TaskRecord, ctx: TaskContext) -> None:
        config = task.config_snapshot or {}
        entity_type = config.get("entityType", "")
        entity_id = config.get("entityId", "")
        if not entity_type or not entity_id:
            raise ValueError(f"embedding 任务缺少参数: {config}")

        async with get_task_session() as session:
            entity = await load_entity(session, entity_type, entity_id)
            if entity is None:
                _logger.warning(
                    f"embedding 任务目标实体不存在，跳过: {entity_type}/{entity_id}"
                )
                await ctx.finish_success(
                    {"skipped": "entity_not_found"}, current_step="finished"
                )
                return
            text = build_embedding_text(entity)
            vectors = await _embed_with_backoff(text)
            if not vectors:
                # ai inner 契约：未配向量模型时返回空列表——重试无意义，告警跳过防重试风暴
                _logger.warning(
                    f"向量模型未配置或未返回向量，跳过 embedding 任务: {entity_type}/{entity_id}"
                )
                await ctx.finish_success(
                    {"skipped": "embedding_model_unavailable"}, current_step="finished"
                )
                return
            row = await upsert_embedding(
                session,
                entity_type=entity_type,
                entity_id=entity_id,
                content_text=text,
                embedding=vectors[0],
                tenant_id=entity.tenant_id,
            )
            await session.commit()
            _logger.info(f"实体向量已更新: {entity_type}/{entity_id}")
        await ctx.finish_success(
            {"entityType": entity_type, "entityId": entity_id},
            current_step="finished",
        )


entity_embedding_task_consumer = EntityEmbeddingTaskConsumer()


async def setup_entity_embedding_consumer() -> None:
    await entity_embedding_task_consumer.start()


async def cleanup_entity_embedding_consumer() -> None:
    await entity_embedding_task_consumer.stop()
