"""agent 工具面服务（E2.1 终裁：ontology 能力 → 智能体工具）

面向 LLM 消费的薄编排层：转发既有 service（检索/实体详情/术语/血缘/质量），
投影为「工具友好」形态——参数少而语义化、字段精简、错误信息面向模型自纠。

注册路径：本面经 OpenAPI 导入 ai 接口库（tag=agent-tools 过滤，E2 ①注册）；
运行时由 /ai/inner/v1/tool-bus/invoke 以 X-Tenant-Id 回调本面（E2 ③调用，
全 GET 只读 → 工具桥 read_only 分级自动免审）。租户经框架解析器
X-Tenant-Id 头贯通（resolver 优先级 1），实体查询自动租户隔离。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError
from ontology.common.jsonb_utils import jsonb_extract_text
from ontology.entities import GLOSSARY_TERM_SPEC
from ontology.models.quality import TestCaseEntity
from ontology.registry import get_spec_by_collection
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.entity_serializer import (
    HEAVY_FIELDS,
    entity_to_om_dict,
)
from ontology.services.glossary.term_relation_service import term_relation_service
from ontology.services.lineage.lineage_service import lineage_service
from ontology.services.search.search_service import search_service
from ontology.services.workspace.query_service import (
    ontology_explanation_service,
    ontology_relationship_service,
    ontology_semantic_query_service,
)

# 检索命中条数上限（agent 工具上下文预算）
_MAX_SEARCH_LIMIT = 20
_MAX_LINEAGE_DEPTH = 5

# agent 工具单实体取详情：owner/tags 等重字段全展开（OM 控制器默认裁剪，
# 而 LLM 消费恰需要负责人/标签这些治理语义）
_AGENT_FIELDS = set(HEAVY_FIELDS)


async def search_metadata(
    session: AsyncSession,
    *,
    q: str,
    entity_type: str | None = None,
    limit: int = 10,
) -> dict:
    """按关键词检索元数据目录（表/主题/仪表盘/术语/管线等，混合检索）。"""
    query_filter = {"entityType": entity_type} if entity_type else None
    result = await search_service.search(
        session,
        q,
        query_filter,  # type: ignore[arg-type]
        limit=min(max(limit, 1), _MAX_SEARCH_LIMIT),
    )
    return {"total": result["total"], "hits": result["data"]}


async def get_entity_detail(
    session: AsyncSession, *, collection: str, fqn: str
) -> dict:
    """按集合与 FQN 取实体详情（表列/描述/负责人/标签等随实体类型）。"""
    spec = get_spec_by_collection(collection)
    entity = await EntityRepository(spec).get_by_fqn(session, fqn)
    if entity is None:
        raise EntityNotFoundError(f"{spec.entity_type} 不存在: {fqn}")
    return entity_to_om_dict(entity, fields=_AGENT_FIELDS)


async def get_term_detail(session: AsyncSession, *, fqn: str) -> dict:
    """取术语详情：定义/同义词/缩写 + 关联术语（关系类型与对端名称）。"""
    repository = EntityRepository(GLOSSARY_TERM_SPEC)
    term = await repository.get_by_fqn(session, fqn)
    if term is None:
        raise EntityNotFoundError(f"术语不存在: {fqn}")

    relations = await term_relation_service.list_relations(session, term.id)
    counterpart_ids = [item["termId"] for item in relations]
    name_by_id: dict[str, str] = {}
    fqn_by_id: dict[str, str] = {}
    if counterpart_ids:
        rows = await session.execute(
            select(repository.model).where(repository.model.id.in_(counterpart_ids))
        )
        for row in rows.scalars().all():
            name_by_id[row.id] = row.name
            fqn_by_id[row.id] = row.fully_qualified_name

    detail = entity_to_om_dict(term, fields=_AGENT_FIELDS)
    detail["relatedTerms"] = [
        {
            "relationType": item["relationType"],
            "termId": item["termId"],
            "termName": name_by_id.get(item["termId"]),
            "termFqn": fqn_by_id.get(item["termId"]),
        }
        for item in relations
    ]
    return detail


async def get_lineage_graph(
    session: AsyncSession,
    *,
    collection: str,
    ref: str,
    direction: str = "both",
    depth: int = 3,
) -> dict:
    """血缘图查询：上下游 N 跳（collection=实体集合如 tables，ref=id 或 FQN）。"""
    return await lineage_service.get_lineage(
        session,
        collection=collection,
        ref=ref,
        direction=direction,
        depth=min(max(depth, 1), _MAX_LINEAGE_DEPTH),
    )


async def get_entity_quality(
    session: AsyncSession, *, entity_type: str, fqn: str
) -> dict:
    """实体数据质量概览：挂载的测试用例与最新结果状态。"""
    entity_link = f"<#E::{entity_type}::{fqn}>"
    query = (
        select(TestCaseEntity)
        .where(
            TestCaseEntity.deleted.is_(False),
            jsonb_extract_text(TestCaseEntity.payload, "entityLink") == entity_link,
        )
        .order_by(TestCaseEntity.name)
    )
    cases = list((await session.execute(query)).scalars().all())

    summary_by_status: dict[str, int] = {}
    case_views = []
    for case in cases:
        summary = (case.payload or {}).get("testCaseResultSummary") or {}
        status = summary.get("status") or "NotRun"
        summary_by_status[status] = summary_by_status.get(status, 0) + 1
        case_views.append(
            {
                "name": case.name,
                "fullyQualifiedName": case.fully_qualified_name,
                "latestStatus": status,
                "latestTimestamp": summary.get("timestamp"),
            }
        )
    return {
        "entityType": entity_type,
        "fullyQualifiedName": fqn,
        "testCaseCount": len(case_views),
        "statusSummary": summary_by_status,
        "testCases": case_views,
    }


# ---------- 指标资产工具件（appliedTo 边族，MetricResource 2.0.7 消费面） ----------


async def _resolve_metric(session: AsyncSession, ref: str):
    from ontology.models.metric import MetricEntity
    from ontology.services.entity.entity_repository import EntityRepository
    from ontology.entities import METRIC_SPEC

    repository = EntityRepository(METRIC_SPEC)
    metric = None
    if "." in ref:
        metric = await repository.get_by_fqn(session, ref)
    if metric is None:
        metric = await repository.get_by_id(session, ref)
    if metric is None:
        raise EntityNotFoundError(f"metric 不存在: {ref}")
    return metric


async def get_metric_assets(
    session: AsyncSession,
    *,
    ref: str,
    direction: str | None = None,
    entity_type: str | None = None,
    limit: int = 20,
) -> dict:
    """指标挂接资产清单：带血缘方向标注（upstream=供数，downstream=消费）。"""
    from ontology.services.metric.metric_asset_service import metric_asset_service

    metric = await _resolve_metric(session, ref)
    items, total = await metric_asset_service.list_assets(
        session,
        metric,
        entity_type=entity_type,
        direction=direction,
        limit=min(limit, _MAX_SEARCH_LIMIT),
    )
    return {
        "metric": {
            "id": metric.id,
            "fullyQualifiedName": metric.fully_qualified_name,
            "displayName": (metric.payload or {}).get("displayName"),
        },
        "total": total,
        "assets": items,
    }


async def get_asset_metrics(
    session: AsyncSession, *, collection: str, ref: str
) -> dict:
    """资产侧指标反查：该资产被哪些治理指标挂接（APPLIED_TO 反向）。"""
    from ontology.services.metric.metric_asset_service import metric_asset_service

    result = await metric_asset_service.list_metrics_for_asset(
        session, collection, ref
    )
    metrics = result["data"]
    return {
        "asset": {"collection": collection, "ref": ref},
        "metricCount": len(metrics),
        "metrics": metrics,
    }


async def get_metric_health(session: AsyncSession, *, ref: str) -> dict:
    """指标健康度 rollup 摘要：上游 Table 质量测试聚合（健康带/评分/事件）。"""
    from ontology.services.metric.metric_observability_service import (
        metric_observability_service,
    )

    metric = await _resolve_metric(session, ref)
    payload = await metric_observability_service.build(session, metric)
    digest = {
        "metric": payload["metric"],
        "health": payload["health"],
        "reasonCode": payload["reasonCode"],
        "statusCounts": payload["statusCounts"],
        "sourceCoverage": payload["sourceCoverage"],
        "upstreamAssetCount": payload["upstreamAssetCount"],
        "evaluatedAssetCount": payload["evaluatedAssetCount"],
        "dimensions": payload["dimensions"],
        "incidents": [
            {
                "id": incident["id"],
                "testCase": incident["testCase"]["fullyQualifiedName"],
                "asset": incident["asset"]["fullyQualifiedName"],
                "status": incident["status"],
            }
            for incident in payload["incidents"]
        ],
    }
    if "score" in payload:
        digest["score"] = payload["score"]
    if "latestRunTime" in payload:
        digest["latestRunTime"] = payload["latestRunTime"]
    return digest


# ---------- 工作区语义查询（T15：Fuseki 工作区图，无 PG session 参与） ----------


async def semantic_search(
    *,
    q: str,
    entity_type: str | None = None,
    limit: int = 10,
    multi_hop: bool = False,
    max_hops: int = 2,
) -> dict:
    """工作区语义检索：本体类/属性等按名称/显示名/注释匹配，可展开多跳路径行。"""
    return await ontology_semantic_query_service.query(
        q,
        entity_type=entity_type,
        limit=limit,
        multi_hop=multi_hop,
        max_hops=max_hops,
    )


async def entity_explain(*, entity: str, limit: int = 20) -> dict:
    """实体证据链：断言与推理三元组分组（推理部分附规则推导链）。"""
    return await ontology_explanation_service.explain(entity, limit=limit)


async def entity_relationship(
    *, from_ref: str, to_ref: str, max_hops: int = 2, limit: int = 5
) -> dict:
    """两实体间带证据关系路径（边标 asserted 与 direction）。"""
    return await ontology_relationship_service.explain_relationship(
        from_ref, to_ref, max_hops=max_hops, limit=limit
    )
