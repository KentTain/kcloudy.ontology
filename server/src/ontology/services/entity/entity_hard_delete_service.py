"""实体异步硬删（design.md D4：DELETE /async/{id} 接任务队列）

同步路由侧只做存在性校验与投递；消费者硬删实体行并级联清理
版本表与 entity_relation 边（followerOf/voteOf/termRelation/lineage 等）。
实体已不存在时幂等跳过（软删行被清理属预期）。
DELETE /{id}?hardDelete=true 为请求内同步硬删（vendor ometa 契约要求
返回即生效，recursive=true 按 fqn 前缀级联子实体），复用同一清理函数。
"""

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_task_session
from framework.tasks.consumer import TaskConsumer
from framework.tasks.service import TaskContext, task_service
from framework.tasks.store_protocol import TaskRecord
from framework.tenant.context import TenantContext
from ontology.models.entity_data_plane import OmSampleData
from ontology.models.entity_relation import EntityRelationEdge
from ontology.registry import ENTITY_REGISTRY, get_entity_spec
from ontology.services.entity.entity_repository import EntityRepository

_logger = __import__("loguru").logger.bind(name=__name__)

HARD_DELETE_TASK_TYPE = "ontology_entity_hard_delete"
HARD_DELETE_TASK_QUEUE = "ontology_entity_hard_delete_tasks"


async def delete_stale_entities(session: AsyncSession, spec, keep_identifiers: list[str]) -> int:
    """deleteStale（design.md D9）：软删清单外存活实体并级联清理版本链与
    关系边（只删不建）。匹配键为 id 或 FQN；跨租户实体因引擎级租户过滤
    不参与匹配，也不被清理。"""
    keep = set(keep_identifiers)
    result = await session.execute(select(spec.model).where(spec.model.deleted.is_(False)))
    stale = [
        entity
        for entity in result.scalars().all()
        if entity.id not in keep and entity.fully_qualified_name not in keep
    ]
    return await _soft_delete_stale(session, spec, stale)


async def delete_stale_entities_scoped(
    session: AsyncSession, spec, scope_fqn: str, seen_fqns: list[str]
) -> int:
    """deleteStale（OM 2.0 vendor 契约，metadata.ingestion.api.delete）：DELETE
    语义——scopeFqn 前缀圈定存活实体，seenFqns 为本轮存活白名单，白名单外
    一律软删并级联清理。vendor 源的 mark*AsDeleted 收尾调用此面。"""
    keep = set(seen_fqns)
    result = await session.execute(
        select(spec.model).where(
            spec.model.deleted.is_(False),
            spec.model.fully_qualified_name.startswith(f"{scope_fqn}."),
        )
    )
    stale = [
        entity
        for entity in result.scalars().all()
        if entity.fully_qualified_name not in keep
    ]
    return await _soft_delete_stale(session, spec, stale)


async def _soft_delete_stale(session: AsyncSession, spec, stale: list) -> int:
    repository = EntityRepository(spec)
    for entity in stale:
        await repository.soft_delete(session, entity.id)
        await session.execute(
            delete(spec.version_model).where(spec.version_model.entity_id == entity.id)
        )
        await session.execute(
            delete(EntityRelationEdge).where(
                or_(
                    EntityRelationEdge.from_id == entity.id,
                    EntityRelationEdge.to_id == entity.id,
                )
            )
        )
    return len(stale)


async def submit_hard_delete_task(
    session, entity_type: str, entity_id: str, recursive: bool = False
) -> None:
    """事务内投递硬删任务（与业务事务原子提交）；recursive=true 消费者级联子实体"""
    await task_service.submit(
        session,
        task_type=HARD_DELETE_TASK_TYPE,
        queue=HARD_DELETE_TASK_QUEUE,
        config_snapshot={
            "entityType": entity_type,
            "entityId": entity_id,
            "recursive": recursive,
            "tenantId": TenantContext.get_tenant_id(),
        },
        resource_type=entity_type,
        resource_id=entity_id,
    )


async def _hard_delete_children(session: AsyncSession, fqn: str) -> int:
    """recursive 硬删级联：清理 fqn 前缀命中的子实体（主表行+版本+关系边+样本）。

    只匹配严格前缀（`{fqn}.`），根实体自身由调用方处理；
    遍历注册表覆盖 v1 分表资产族与 v2 共享资产单表。"""
    prefix = f"{fqn}."
    total = 0
    for child_spec in ENTITY_REGISTRY.values():
        result = await session.execute(
            select(child_spec.model.id).where(
                child_spec.model.fully_qualified_name.startswith(prefix)
            )
        )
        child_ids = [row[0] for row in result.all()]
        if not child_ids:
            continue
        await session.execute(
            delete(child_spec.version_model).where(
                child_spec.version_model.entity_id.in_(child_ids)
            )
        )
        await session.execute(
            delete(EntityRelationEdge).where(
                or_(
                    EntityRelationEdge.from_id.in_(child_ids),
                    EntityRelationEdge.to_id.in_(child_ids),
                )
            )
        )
        await session.execute(
            delete(OmSampleData).where(
                OmSampleData.entity_type == child_spec.entity_type,
                OmSampleData.entity_fqn.startswith(prefix),
            )
        )
        await session.execute(
            delete(child_spec.model).where(child_spec.model.id.in_(child_ids))
        )
        total += len(child_ids)
    if total:
        _logger.info(f"递归硬删级联清理子实体 {total} 个: {fqn}")
    return total


async def hard_delete_entity_now(
    session: AsyncSession, spec, entity, recursive: bool = False
) -> None:
    """单实体硬删（行+版本+边+样本），不提交——事务边界归调用方。

    同步面：DELETE /{id}?hardDelete=true（vendor ometa 契约要求返回即生效）；
    异步面：硬删任务消费者复用本函数。"""
    if recursive:
        await _hard_delete_children(session, entity.fully_qualified_name)
    await session.delete(entity)
    await session.execute(
        delete(spec.version_model).where(spec.version_model.entity_id == entity.id)
    )
    await session.execute(
        delete(EntityRelationEdge).where(
            or_(
                EntityRelationEdge.from_id == entity.id,
                EntityRelationEdge.to_id == entity.id,
            )
        )
    )
    await session.execute(
        delete(OmSampleData).where(
            OmSampleData.entity_type == spec.entity_type,
            OmSampleData.entity_fqn == entity.fully_qualified_name,
        )
    )


class EntityHardDeleteTaskConsumer(TaskConsumer):
    """实体硬删消费者：主表行 + 版本快照 + 关联边级联清理"""

    task_type = HARD_DELETE_TASK_TYPE
    queue = HARD_DELETE_TASK_QUEUE

    async def execute(self, task: TaskRecord, ctx: TaskContext) -> None:
        config = task.config_snapshot or {}
        entity_type = config.get("entityType", "")
        entity_id = config.get("entityId", "")
        if not entity_type or not entity_id:
            raise ValueError(f"硬删任务缺少参数: {config}")
        spec = get_entity_spec(entity_type)

        async with get_task_session() as session:
            tenant_id = config.get("tenantId")
            if tenant_id:
                TenantContext.set_tenant_id(tenant_id)
            try:
                entity = await session.get(spec.model, entity_id)
                if entity is None:
                    _logger.info(f"硬删幂等跳过（实体不存在）: {entity_type}/{entity_id}")
                    return
                await hard_delete_entity_now(
                    session, spec, entity, recursive=bool(config.get("recursive"))
                )
                await session.commit()
                _logger.info(f"实体硬删完成: {entity_type}/{entity_id}")
            finally:
                TenantContext.clear()


entity_hard_delete_task_consumer = EntityHardDeleteTaskConsumer()


async def setup_entity_hard_delete_consumer() -> None:
    await entity_hard_delete_task_consumer.start()


async def cleanup_entity_hard_delete_consumer() -> None:
    await entity_hard_delete_task_consumer.stop()
