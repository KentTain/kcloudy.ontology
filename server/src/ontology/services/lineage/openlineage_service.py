"""OpenLineage 事件接收与血缘转写（三期 5.1-5.2，design D5）

OpenLineage run event（inputs/outputs dataset）→ dataset FQN 映射 → 复用
lineage_service.add_edge 写入（防环/自环拒绝/租户继承）。

映射规则（内聚单文件）：dataset FQN = namespace + "." + name；按
MAPPING_COLLECTIONS 顺序尝试解析，全部失败记 warn 跳过（不产生孤儿实体）。
batch 逐事件独立事务，单事件失败不回滚整批。
"""

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError
from ontology.services.lineage.lineage_service import lineage_service

_logger = logger.bind(name=__name__)

# dataset FQN 依序尝试解析的集合（映射规则内聚处，后续可配置化）
MAPPING_COLLECTIONS = ("tables",)


def map_dataset_fqn(dataset: dict) -> str:
    """namespace+name → 平台实体 FQN（拼接规则内聚）"""
    namespace = str(dataset.get("namespace", "")).strip()
    name = str(dataset.get("name", "")).strip()
    if not namespace or not name:
        raise ValueError("dataset 缺少 namespace/name")
    if namespace in name:
        return name  # name 已含 namespace 前缀（上游已拼全）
    return f"{namespace}.{name}"


async def _resolve_dataset(session: AsyncSession, dataset: dict):
    """dataset → 平台实体；映射失败抛 EntityNotFoundError（调用方跳过）"""
    fqn = map_dataset_fqn(dataset)
    last_error: Exception | None = None
    for collection in MAPPING_COLLECTIONS:
        try:
            return await lineage_service._resolve(session, collection, fqn)
        except EntityNotFoundError as error:
            last_error = error
    raise EntityNotFoundError(f"dataset 无法映射到平台实体: {fqn}（{last_error}）")


async def ingest_openlineage_event(session: AsyncSession, event: dict) -> dict:
    """单事件转写：inputs × outputs 两两加血缘边；返回逐边结果与跳过明细

    方向语义：input dataset → output dataset（job 为转换过程，不落实体）。
    复用既有边写入通道：幂等、自环拒绝、租户归属继承（会话租户上下文）。
    """
    inputs = event.get("inputs") or []
    outputs = event.get("outputs") or []
    job = (event.get("job") or {}).get("name") or "unknown-job"
    edges: list[dict] = []
    skipped: list[dict] = []

    resolved_inputs = []
    for dataset in inputs:
        try:
            resolved_inputs.append(await _resolve_dataset(session, dataset))
        except (EntityNotFoundError, ValueError) as error:
            skipped.append({"dataset": dataset, "reason": str(error)})
            _logger.warning(f"OpenLineage input 跳过（{job}）: {error}")
    resolved_outputs = []
    for dataset in outputs:
        try:
            resolved_outputs.append(await _resolve_dataset(session, dataset))
        except (EntityNotFoundError, ValueError) as error:
            skipped.append({"dataset": dataset, "reason": str(error)})
            _logger.warning(f"OpenLineage output 跳过（{job}）: {error}")

    if not resolved_inputs or not resolved_outputs:
        return {"job": job, "edges": [], "skipped": skipped}

    for source in resolved_inputs:
        for target in resolved_outputs:
            edge = await lineage_service.add_edge(
                session,
                from_collection="tables",
                from_ref=str(source.id),
                to_collection="tables",
                to_ref=str(target.id),
                description=f"openlineage:{job}",
                source="OpenLineage",
            )
            edges.append(
                {
                    "from": str(source.fully_qualified_name),
                    "to": str(target.fully_qualified_name),
                    "edgeId": str(edge.id),
                }
            )
    return {"job": job, "edges": edges, "skipped": skipped}


async def ingest_openlineage_batch(
    session_factory, events: list[dict]
) -> dict:
    """批量转写：逐事件独立事务，单事件失败不回滚整批，逐条报告

    session_factory：asynccontextmanager 产独立 AsyncSession（生产为
    framework get_session 工厂，测试可注入绑定测试引擎的工厂）。
    """
    results = []
    for index, event in enumerate(events):
        try:
            async with session_factory() as session:
                outcome = await ingest_openlineage_event(session, event)
                await session.commit()
            results.append({"index": index, "ok": True, **outcome})
        except Exception as error:  # noqa: BLE001 单事件失败隔离
            _logger.warning(f"OpenLineage 批量事件 {index} 失败: {error}")
            results.append({"index": index, "ok": False, "error": str(error)[:500]})
    return {
        "total": len(events),
        "succeeded": sum(1 for item in results if item["ok"]),
        "failed": sum(1 for item in results if not item["ok"]),
        "results": results,
    }
