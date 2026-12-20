"""ontology 写路径观察者（内核写路径通知 → 模块侧副作用投递）

由 entity_registrations.register_ontology_entity_registrations 登记；
各观察者按 change_type 复刻原内联投递条件（嵌入四型、图谱全型、
活动信息流仅 patched）。服务引用保持调用期惰性 import，测试桩与
独立部署降级面（未登记即无副作用）均由此保证。
"""

from framework.common.ctx import get_user_id


async def submit_embedding_on_write(
    session, *, entity_type, entity_id, entity_fqn, change_type, before=None, after=None
) -> None:
    """嵌入向量任务投递（created/updated/patched/restored 四型）"""
    if change_type not in ("created", "updated", "patched", "restored"):
        return
    from ontology.services.search.embedding_service import submit_embedding_task

    await submit_embedding_task(session, entity_type, entity_id)


async def submit_graph_projection_on_write(
    session, *, entity_type, entity_id, entity_fqn, change_type, before=None, after=None
) -> None:
    """AGE 图谱投影任务投递（全部写型；deleted 由投影内部摘除节点）"""
    from ontology.listeners.services.queue.graph_projection_consumer import (
        submit_graph_projection_task,
    )

    await submit_graph_projection_task(session, entity_type, entity_id)


async def record_change_feed_on_patch(
    session, *, entity_type, entity_id, entity_fqn, change_type, before=None, after=None
) -> None:
    """基础信息变更写活动信息流（编辑保存 → 活动记录；未命中跟踪字段不写）"""
    if change_type != "patched":
        return
    from ontology.services.collaboration.change_feed import record_entity_change

    await record_entity_change(
        session,
        entity_type=entity_type,
        entity_id=entity_id,
        entity_fqn=entity_fqn,
        before=before or {},
        after=after,
        user_id=get_user_id(),
    )


ENTITY_WRITE_OBSERVERS_ONTOLOGY = (
    submit_embedding_on_write,
    submit_graph_projection_on_write,
    record_change_feed_on_patch,
)
