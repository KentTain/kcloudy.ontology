"""实体嵌入服务（文本构建 / upsert / 任务投递）"""

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.models.embedding import EntityEmbedding
from ontology.models.entity_base import OntologyEntityBase
from ontology.registry import get_entity_spec

EMBEDDING_TASK_TYPE = "ontology_entity_embedding"
EMBEDDING_TASK_QUEUE = "ontology_embedding_tasks"


def build_embedding_text(entity: OntologyEntityBase) -> str:
    """构建实体可检索文本：名称 + 显示名 + 描述 + 标签 FQN"""
    payload = entity.payload or {}
    parts = [entity.name]
    for key in ("displayName", "description"):
        value = payload.get(key)
        if value:
            parts.append(str(value))
    for tag in payload.get("tags") or []:
        if isinstance(tag, dict) and tag.get("tagFQN"):
            parts.append(tag["tagFQN"])
    return " ".join(parts)


async def upsert_embedding(
    session: AsyncSession,
    *,
    entity_type: str,
    entity_id: str,
    content_text: str,
    embedding: list[float],
    tenant_id: str,
) -> EntityEmbedding:
    """按 (tenant, entity_type, entity_id) upsert 向量行"""
    # 并发消费者同实体同时查-插会撞 uq_entity_embedding_entity 唯一约束：
    # 实体级 advisory 锁内再查改（advisory 锁事务末释放）
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"entity_embedding:{tenant_id}:{entity_type}:{entity_id}"},
    )
    query = select(EntityEmbedding).where(
        EntityEmbedding.entity_type == entity_type,
        EntityEmbedding.entity_id == entity_id,
    )
    result = await session.execute(query)
    row = result.scalars().first()
    if row is None:
        row = EntityEmbedding(
            entity_type=entity_type,
            entity_id=entity_id,
            content_text=content_text,
            embedding=embedding,
            tenant_id=tenant_id,
        )
        session.add(row)
    else:
        row.content_text = content_text
        row.embedding = embedding
    await session.flush([row])
    return row


async def submit_embedding_task(
    session: AsyncSession, entity_type: str, entity_id: str
) -> None:
    """事务内投递实体向量化任务（任务行+outbox 原子，relay 兜底重试）"""
    from framework.tasks.service import task_service

    await task_service.submit(
        session,
        task_type=EMBEDDING_TASK_TYPE,
        queue=EMBEDDING_TASK_QUEUE,
        config_snapshot={"entityType": entity_type, "entityId": entity_id},
        resource_type=entity_type,
        resource_id=entity_id,
    )


async def load_entity(session: AsyncSession, entity_type: str, entity_id: str):
    """按类型+ID 载入实体（消费端用）"""
    from ontology.services.entity.entity_repository import EntityRepository

    spec = get_entity_spec(entity_type)
    repository = EntityRepository(spec)
    return await repository.get_by_id(session, entity_id, include_deleted=True)
