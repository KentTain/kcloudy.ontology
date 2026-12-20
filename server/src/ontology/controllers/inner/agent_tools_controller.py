"""ontology inner agent 工具面（E2.1 终裁：专属 LLM 消费面）。

设计要点（终裁 b 选项）：
- 面类型=inner（工具运行时无用户 JWT，console 鉴权链路不通；工具调用本质
  是平台内模块间调用）+ X-Tenant-Id 贯通（框架解析器优先级 1）。
- 全 GET 只读：工具桥 read_only 按 HTTP method 分级自动免审，无需凭证注册。
- 按 LLM 消费习惯设计：动词明确的工具命名、query 参数少而语义化（规避
  {fqn:path} 贪婪路径形态）、OpenAPI summary 按工具描述写法编写、
  统一 tag=agent-tools 便于接口库按 tag 过滤导入（E2 ①注册）。

消费链路：ai 接口库 OpenAPI 导入 → tool-bus 装配 → hermes agent 工具调用 →
POST /ai/inner/v1/tool-bus/invoke → HTTP GET 本面（X-Tenant-Id 回传）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
)
from ontology.services.agent_tools import agent_tool_service

router = APIRouter()

_COLLECTION_DESC = (
    "实体集合名（OM 风格复数驼峰），常用：tables、glossaries、glossaryTerms、"
    "domains、topics、dashboards、metrics、ingestionPipelines"
)

# 领域异常 → HTTP 的统一捕获集（404 不存在/集合未注册；400 参数非法）
_DOMAIN_ERRORS = (
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
)


def _to_http(exc: Exception) -> HTTPException:
    """领域异常 → HTTP（404 不存在 / 400 参数非法；message 面向模型自纠）"""
    if isinstance(exc, EntityValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=404, detail=str(exc))


@router.get(
    "/search-metadata",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="按关键词检索元数据目录：在全量实体（数据表/主题/仪表盘/术语等）中"
    "混合检索名称与描述，返回实体类型、FQN 与摘要。适合『找数据』『有哪些表』"
    "『XX 是什么』类问题；entityType 可限定只搜某类实体。",
)
async def search_metadata(
    q: str = Query(..., min_length=1, description="检索关键词（名称/描述匹配）"),
    entity_type: str | None = Query(
        None, description="限定实体类型（如 table/glossaryTerm/domain），缺省全类型"
    ),
    limit: int = Query(10, ge=1, le=20, description="返回条数上限"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """元数据检索（search_service 混检：全文 + 向量）"""
    return await agent_tool_service.search_metadata(
        session, q=q, entity_type=entity_type, limit=limit
    )


@router.get(
    "/entity-detail",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="按 FQN 取元数据实体详情：返回描述、负责人、标签、数据表列清单等"
    "（随实体类型不同）。需要先经检索拿到 fullyQualifiedName 后调用。",
)
async def entity_detail(
    collection: str = Query(..., description=_COLLECTION_DESC),
    fqn: str = Query(..., description="实体完全限定名（检索结果中的 fullyQualifiedName）"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """实体详情（含 payload：columns/owner/tags 等）"""
    try:
        return await agent_tool_service.get_entity_detail(
            session, collection=collection, fqn=fqn
        )
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc


@router.get(
    "/term-detail",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取业务术语详情：定义、同义词、缩写与关联术语（上位/下位/同义等关系）。",
)
async def term_detail(
    fqn: str = Query(..., description="术语完全限定名（形如 {术语表}.{术语名}）"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """术语详情 + 关联术语"""
    try:
        return await agent_tool_service.get_term_detail(session, fqn=fqn)
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc


@router.get(
    "/lineage",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="查血缘图：给定数据表/管线等实体，返回上下游 N 跳内的节点与边"
    "（upstream=数据从哪来，downstream=数据流到哪去）。适合『这张表的来源』"
    "『谁依赖它』类问题。",
)
async def lineage(
    collection: str = Query(..., description=_COLLECTION_DESC),
    ref: str = Query(..., description="实体 id 或 FQN（含 '.' 视为 FQN）"),
    direction: str = Query(
        "both", pattern="^(both|upstream|downstream)$",
        description="方向：both/upstream（上游来源）/downstream（下游消费）",
    ),
    depth: int = Query(3, ge=1, le=5, description="追溯跳数上限"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """血缘图（递归 CTE，深度截断标记 truncated）"""
    try:
        return await agent_tool_service.get_lineage_graph(
            session, collection=collection, ref=ref, direction=direction, depth=depth
        )
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc


@router.get(
    "/entity-quality",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="查实体数据质量概览：挂载在该数据实体上的质量测试用例清单与最新"
    "结果状态（Success/Failed/Aborted/NotRun 计数）。适合『数据可靠吗』类问题。",
)
async def entity_quality(
    entity_type: str = Query(
        ..., description="实体类型（如 table/topic），与质量用例挂载目标一致"
    ),
    fqn: str = Query(..., description="实体完全限定名"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """实体质量概览（用例 + testCaseResultSummary）"""
    return await agent_tool_service.get_entity_quality(
        session, entity_type=entity_type, fqn=fqn
    )


# ---------- 指标资产工具件（appliedTo 边族消费面） ----------


@router.get(
    "/metric-assets",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="查指标挂接的数据资产清单：给定治理指标（如 GMV/在编人数），返回"
    "挂接资产及血缘方向（upstream=供数资产影响指标健康，downstream=下游消费"
    "资产）。适合『GMV 指标基于哪些表』『这个指标管哪些资产』类问题。",
)
async def metric_assets(
    ref: str = Query(..., description="指标 id 或 FQN（含 '.' 视为 FQN）"),
    direction: str | None = Query(
        None, pattern="^(upstream|downstream|unrelated)$", description="按血缘方向过滤"
    ),
    entity_type: str | None = Query(None, description="按资产实体类型过滤（如 table/dashboard）"),
    limit: int = Query(20, ge=1, le=20, description="返回条数上限"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """指标资产清单（OM GET /metrics/{id}/assets 工具化投影）"""
    try:
        return await agent_tool_service.get_metric_assets(
            session, ref=ref, direction=direction,
            entity_type=entity_type, limit=limit,
        )
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc


@router.get(
    "/asset-metrics",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="反查资产被哪些治理指标挂接：给定数据表/仪表盘等资产，返回挂接"
    "它的指标清单。适合『这张表被哪些指标用』『订单表的治理指标有哪些』类问题。",
)
async def asset_metrics(
    collection: str = Query(..., description="资产集合名（如 tables、dashboards）"),
    ref: str = Query(..., description="资产 id 或 FQN（含 '.' 视为 FQN）"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """资产→指标反查（AIContextFinder findFrom APPLIED_TO 语义工具化）"""
    try:
        return await agent_tool_service.get_asset_metrics(
            session, collection=collection, ref=ref
        )
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc


@router.get(
    "/metric-health",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="查指标健康度：聚合指标上游 Table 的质量测试结果，给出健康带"
    "（Healthy/AtRisk/Degraded/Unknown）、评分、未决事件与维度分布。适合"
    "『这个指标数据可靠吗』『GMV 指标健康吗』类问题。",
)
async def metric_health(
    ref: str = Query(..., description="指标 id 或 FQN（含 '.' 视为 FQN）"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """指标健康度 rollup 摘要（observability 工具化投影）"""
    try:
        return await agent_tool_service.get_metric_health(session, ref=ref)
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc


# ---------- 工作区语义查询（T15：Fuseki 工作区图，本体类/属性语义供数） ----------


@router.get(
    "/semantic-search",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="在工作区本体图中做语义检索：按名称/显示名/注释匹配本体类与属性"
    "（建模页创建的类、属性及其关系）；multi_hop=true 时返回起点实体的最多"
    " max_hops 跳关系路径行。实体引用可用资源 id、om: 缩写或完整 URI。",
)
async def semantic_search(
    q: str = Query(..., min_length=1, description="检索关键词（名称/显示名/注释匹配）"),
    entity_type: str | None = Query(
        None, description="限定本体类型后缀（如 Class、Property），缺省全类型"
    ),
    limit: int = Query(10, ge=1, le=50, description="返回条数上限"),
    multi_hop: bool = Query(False, description="是否展开多跳路径行"),
    max_hops: int = Query(2, ge=1, le=3, description="multi_hop 时的最大跳数"),
) -> dict:
    """工作区语义检索（Fuseki 工作区图，受控查询非原始 SPARQL）"""
    try:
        return await agent_tool_service.semantic_search(
            q=q,
            entity_type=entity_type,
            limit=limit,
            multi_hop=multi_hop,
            max_hops=max_hops,
        )
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc


@router.get(
    "/entity-explain",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="解释工作区本体实体的依据：返回与该实体相关的全部三元组（断言），"
    "按主语侧/宾语侧合并；适合『这个类是怎么定义的』『它有哪些属性指向它』"
    "类追问。需要先经检索拿到实体 id 或 URI。",
)
async def entity_explain(
    entity: str = Query(..., description="实体引用（资源 id / om: 缩写 / 完整 URI）"),
    limit: int = Query(20, ge=1, le=200, description="返回三元组条数上限"),
) -> dict:
    """实体证据链（断言三元组；推理链待推理引擎接入）"""
    try:
        return await agent_tool_service.entity_explain(entity=entity, limit=limit)
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc


@router.get(
    "/entity-relationship",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="查找两个工作区本体实体之间的关联路径：广度优先最多 max_hops 跳，"
    "每条边标注方向（forward/inverse）；paths 为空表示跳数内无关联。适合"
    "『A 和 B 有什么关系』类问题。",
)
async def entity_relationship(
    from_: str = Query(..., alias="from", description="起点实体引用（资源 id / 完整 URI）"),
    to: str = Query(..., description="终点实体引用（资源 id / 完整 URI）"),
    max_hops: int = Query(2, ge=1, le=3, description="最大跳数"),
    limit: int = Query(5, ge=1, le=20, description="返回路径条数上限"),
) -> dict:
    """两实体间带证据关系路径（BFS 双向）"""
    try:
        return await agent_tool_service.entity_relationship(
            from_ref=from_, to_ref=to, max_hops=max_hops, limit=limit
        )
    except _DOMAIN_ERRORS as exc:
        raise _to_http(exc) from exc
