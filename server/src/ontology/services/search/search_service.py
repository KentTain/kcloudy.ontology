"""探索检索服务（OM 查询语义 -> hybrid_query 翻译层）

通道：jieba 全文（to_tsvector 表达式列）+ 向量（entity_embedding 关联，
融合核心复用 framework fuse/rrf）；向量提供方不可用时降级纯全文。
过滤：deleted=false 恒定 + JSONB 结构化条件（tag/owner/domain/entityType）。
C10 余项 B2：query_filter 结构化形态（must/must_not×field×operator，未知
field/operator fail-loud 400——与平面「未知键忽略」语义显式区分）。
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field

from loguru import logger
from sqlalchemy import ColumnElement, and_, case, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.search.hybrid_query import collect_hits, fuse
from ontology.common.exceptions import EntityValidationError
from framework.entity.registry import get_entity_spec, iter_entity_specs
from ontology.entities import (
    ASSET_SPECS,
    ASSET_V2_SPECS,
    DATA_PRODUCT_SPEC,
    DOMAIN_SPEC,
    GLOSSARY_TERM_SPEC,
    METRIC_SPEC,
    TAG_SPEC,
)
from ontology.models.embedding import EntityEmbedding
from ontology.services.search.embedding_provider import get_embedding_provider

_logger = logger.bind(name=__name__)

# glossaryTerm 纳入检索（E2E 2026-09-30：业务术语显示名此前不可检索，
# 「搜术语找资产」的 OM 核心场景断链）
# 服务族与管线 spec 已迁 mi（owner=meta）——两表惰性初始化（模块冷导入时
# 注册表可能未含 mi 实体，首个检索请求期可达）
_SEARCHABLE_SPECS: dict = {}
_INDEX_ONLY_SPECS: dict = {}
_SPECS_READY = False


def _ensure_spec_tables() -> None:
    global _SPECS_READY
    if _SPECS_READY:
        return
    _SEARCHABLE_SPECS.update({**ASSET_SPECS, **ASSET_V2_SPECS})
    _SEARCHABLE_SPECS["glossaryTerm"] = GLOSSARY_TERM_SPEC
    # S1（Alon 探索树 dataAsset 口径对齐）：tag/metric/dataProduct 属 dataAsset 索引
    # 池（治理组树根与域组树根的 entityType buckets 消费）；domain 自身不属
    # dataAsset，仅按 index=domain 定向检索
    _SEARCHABLE_SPECS["tag"] = TAG_SPEC
    _SEARCHABLE_SPECS["metric"] = METRIC_SPEC
    _SEARCHABLE_SPECS["dataProduct"] = DATA_PRODUCT_SPEC
    # mi 服务族入池；ingestionPipeline 同 domain：不入全局 dataAsset 池
    # （探索树口径不变），仅供 ingestion_pipeline_search_index 定向命中
    for _spec in iter_entity_specs(owner="meta"):
        if _spec.entity_type != "ingestionPipeline":
            _SEARCHABLE_SPECS[_spec.entity_type] = _spec
    _INDEX_ONLY_SPECS.update(
        {"domain": DOMAIN_SPEC, "ingestionPipeline": get_entity_spec("ingestionPipeline")}
    )
    _SPECS_READY = True
_TOP_K = 50

# ES index 名 → 实体类型子集（Alon 前端 GET /search/query 的 index 参数口径；
# 未知 index 回退全量 dataAsset 池）
_INDEX_TYPE_MAP: dict[str, list[str]] = {
    "dataAsset": [],
    "domain": ["domain"],
    "dataProduct": ["dataProduct"],
    "table_search_index": ["table"],
    "database_schema_search_index": ["databaseSchema"],
    "stored_procedure_search_index": ["storedProcedure"],
    "query_search_index": ["query"],
    "testCase": ["testCase"],
    "glossaryTerm": ["glossaryTerm"],
    "tag": ["tag"],
    "metric": ["metric"],
    "chart": ["chart"],
    "dashboard": ["dashboard"],
    "topic": ["topic"],
    "mlmodel": ["mlmodel"],
    "container": ["container"],
    "searchIndex": ["searchIndex"],
    "apiCollection": ["apiCollection"],
    "apiEndpoint": ["apiEndpoint"],
    "database": ["database"],
    "databaseSchema": ["databaseSchema"],
    "table": ["table"],
    "pipeline": ["pipeline"],
    "query_entity": ["query"],
    # drives 详情页资产 tab 口径（directory 资产后端未建模，定向空子集优于回退全量池）
    "directory_search_index": ["directory"],
    # OM ES 索引名族（服务详情资产 tab 与服务列表搜索使用）：缺项会回退全量池，
    # 造成概览计数与 tab 内搜索跨服务误报（2026-11-10 修复）
    "database_search_index": ["database"],
    "database_service_search_index": ["databaseService"],
    "dashboard_search_index": ["dashboard"],
    "dashboard_service_search_index": ["dashboardService"],
    "topic_search_index": ["topic"],
    "messaging_service_search_index": ["messagingService"],
    "pipeline_search_index": ["pipeline"],
    "pipeline_service_search_index": ["pipelineService"],
    "mlmodel_search_index": ["mlmodel"],
    "mlmodel_service_search_index": ["mlmodelService"],
    "container_search_index": ["container"],
    "storage_service_search_index": ["storageService"],
    "search_entity_search_index": ["searchIndex"],
    "search_service_search_index": ["searchService"],
    "api_service_search_index": ["apiService"],
    "metadata_service_search_index": ["metadataService"],
    "drive_service_search_index": ["driveService"],
    "ingestion_pipeline_search_index": ["ingestionPipeline"],
    # securityService 平台未建模：定向空子集（该类别搜索恒空，优于回退全量池）
    "security_service_search_index": ["securityService"],
}

# 查询向量 LRU 缓存（E2E 2026-09-30：embed 单次 ~4.5s，重复查询直接复用；
# 失败负缓存短 TTL——嵌入后端故障时不再每次查询都扛满超时重试）
_QUERY_EMBED_CACHE: dict[str, tuple[float, list[float] | None]] = {}
_EMBED_CACHE_TTL_SECONDS = 600
_EMBED_FAILURE_TTL_SECONDS = 30
_EMBED_CACHE_MAX_ENTRIES = 256

# 结构化过滤契约（design §7）：单层 must/must_not + 字段×操作符等价子集
# C13：tag 字段追加 under（子树匹配，opt-in——contains/eq 精确语义不变）
# S1：补 serviceType/database/databaseSchema/tier（Alon 树下钻与筛选字段路径）
FILTER_FIELDS = frozenset(
    {
        "name",
        "displayName",
        "description",
        "tag",
        "owner",
        "domain",
        "dataProduct",
        "service",
        "entityType",
        "serviceType",
        "database",
        "databaseSchema",
        "tier",
        "deleted",
    }
)
FILTER_OPERATORS = frozenset({"contains", "eq", "neq", "in", "exists", "under", "prefix"})

# ES 字段路径 → 内部过滤字段（S1：Alon query_filter 为 ES bool 形态，
# term/match 的字段键带 .keyword 后缀与点路径）
_ES_FIELD_ALIASES = {
    "entityType": "entityType",
    "tags.tagFQN": "tag",
    "tagFQN": "tag",
    "serviceType": "serviceType",
    "service.displayName": "service",
    "service.name": "service",
    "service.fullyQualifiedName": "service",
    "service": "service",
    "database.displayName": "database",
    "database.name": "database",
    "databaseSchema.displayName": "databaseSchema",
    "databaseSchema.name": "databaseSchema",
    "owner": "owner",
    "owner.name": "owner",
    "owner.displayName": "owner",
    "owner.id": "owner",
    "domain": "domain",
    "domain.displayName": "domain",
    "domain.fullyQualifiedName": "domain",
    # OM 2.0.x 资产可属多域，上游契约为复数 domains.*（Alon 前端与
    # my-data-utils.test.ts 契约钉死）；缺登记会 fail-soft 静默丢域过滤，
    # 域资产页签退化为全库计数（2026-11-19 修复）
    "domains.displayName": "domain",
    "domains.fullyQualifiedName": "domain",
    # OM 资产↔数据产品关系字段（数据产品资产页签/添加资产排除已挂载）；
    # 缺登记会被 ES bool fail-soft 丢弃，计数与列表退化为全量池（2026-11-24 修复）
    "dataProducts.fullyQualifiedName": "dataProduct",
    "tier": "tier",
    "deleted": "deleted",
    "name": "name",
    "displayName": "displayName",
    "description": "description",
}


def _normalize_field(raw_field: object) -> str | None:
    """ES 字段路径归一为内部过滤字段；未登记路径返回 None（调用方决定忽略/报错）"""
    if not isinstance(raw_field, str) or not raw_field:
        return None
    field = raw_field.removesuffix(".keyword")
    return _ES_FIELD_ALIASES.get(field)


@dataclass
class FilterCondition:
    """结构化过滤条件（must/must_not 条目）"""

    field: str
    operator: str
    value: object


@dataclass
class SearchFilters:
    """结构化过滤（OM query_filter 子集 + B2 must/must_not）"""

    entity_types: list[str] = field(default_factory=list)
    tag: str | None = None
    owner: str | None = None
    domain: str | None = None
    must: list[FilterCondition] = field(default_factory=list)
    must_not: list[FilterCondition] = field(default_factory=list)
    # S1：ES deleted 参数（Alon「包含已删除」开关）——True 时放宽软删过滤
    include_deleted: bool = False


def _parse_condition(raw: object, path: str) -> FilterCondition:
    if not isinstance(raw, dict):
        raise EntityValidationError(f"queryFilter.{path} 条件必须是对象")
    cond_field = str(raw.get("field") or "")
    operator = str(raw.get("operator") or "")
    if cond_field not in FILTER_FIELDS:
        raise EntityValidationError(f"queryFilter 未知字段: {cond_field or '(空)'}")
    if operator not in FILTER_OPERATORS:
        raise EntityValidationError(f"queryFilter 未知操作符: {operator or '(空)'}")
    value = raw.get("value")
    if operator == "in" and not isinstance(value, list):
        raise EntityValidationError("in 操作符的 value 必须是数组")
    if operator == "exists" and not isinstance(value, bool):
        raise EntityValidationError("exists 操作符的 value 必须是布尔")
    if operator in {"contains", "eq", "neq", "under", "prefix"} and (
        value is None or isinstance(value, (list, dict))
    ):
        raise EntityValidationError(f"{operator} 操作符的 value 必须是标量")
    if operator == "under" and cond_field not in {"tag", "domain"}:
        raise EntityValidationError("under 操作符仅支持 tag/domain 字段（子树匹配）")
    return FilterCondition(field=cond_field, operator=operator, value=value)


def _es_clause_to_conditions(
    clause: object, path: str
) -> tuple[list[FilterCondition], list[FilterCondition]]:
    """ES bool 子句 → (正向条件, 排除条件) 二元组（S1：Alon query_filter 的 ES bool 形态）

    支持 term/terms/match/match_phrase/exists/wildcard/prefix 与嵌套 bool
    （must/should/filter/must_not）；未知子句或未登记字段路径静默忽略
    （fail-soft：渐进对齐，不因长尾字段 400）。嵌套 must_not 的条件按取反
    语义归入排除集——域弹窗排除条件为 must 内嵌 bool.must_not 形态，此前
    不递归该键被静默丢弃，「排除已挂资产」失效弹窗显示全量（2026-11-25 修复）。
    同字段多值 should 合并：全 eq 合并为 in；eq+prefix 成对（eq x 配
    prefix x.）合并为 under（自身+子域 OR 语义）。
    """
    if not isinstance(clause, dict):
        return [], []
    if "bool" in clause and isinstance(clause["bool"], dict):
        inner = clause["bool"]
        collected: list[FilterCondition] = []
        excluded: list[FilterCondition] = []
        for key in ("must", "should", "filter"):
            for sub in inner.get(key) or []:
                positive, negative = _es_clause_to_conditions(sub, f"{path}.{key}")
                collected.extend(positive)
                excluded.extend(negative)
        for sub in inner.get("must_not") or []:
            positive, negative = _es_clause_to_conditions(sub, f"{path}.must_not")
            excluded.extend(positive)
            collected.extend(negative)
        if inner.get("should") and not inner.get("must") and not inner.get("filter") and collected:
            fields = {c.field for c in collected}
            if len(fields) == 1:
                field_name = next(iter(fields))
                eq_values = {str(c.value) for c in collected if c.operator == "eq"}
                prefix_values = {str(c.value) for c in collected if c.operator == "prefix"}
                # eq x 与 prefix x. 成对 → under x（OR 语义精确表达，OM 域过滤形态）
                for eq_value in sorted(eq_values):
                    if f"{eq_value}." in prefix_values:
                        return [
                            FilterCondition(field=field_name, operator="under", value=eq_value)
                        ], excluded
                # 同字段全 eq 合并 in（筛选多选保真）
                if len(collected) == len(eq_values) and eq_values:
                    return [
                        FilterCondition(field=field_name, operator="in", value=sorted(eq_values))
                    ], excluded
        return collected, excluded
    for kind, operator in (
        ("term", "eq"),
        ("terms", "in"),
        ("match", "contains"),
        ("match_phrase", "contains"),
        ("prefix", "prefix"),
    ):
        if kind not in clause:
            continue
        payload = clause[kind]
        if not isinstance(payload, dict) or len(payload) != 1:
            return [], []
        raw_field, raw_value = next(iter(payload.items()))
        field = _normalize_field(raw_field)
        if field is None:
            return [], []
        if kind == "term":
            return [FilterCondition(field=field, operator="eq", value=raw_value)], []
        if kind == "terms":
            if not isinstance(raw_value, list):
                return [], []
            return [FilterCondition(field=field, operator="in", value=raw_value)], []
        if kind == "prefix":
            if not isinstance(raw_value, str):
                return [], []
            return [FilterCondition(field=field, operator="prefix", value=raw_value)], []
        # match 形态兼容 {field: "x"} 与 {field: {"query": "x"}}
        if isinstance(raw_value, dict):
            raw_value = raw_value.get("query")
        if raw_value is None:
            return [], []
        return [FilterCondition(field=field, operator="contains", value=raw_value)], []
    if "exists" in clause and isinstance(clause["exists"], dict):
        field = _normalize_field(clause["exists"].get("field"))
        if field is not None:
            return [FilterCondition(field=field, operator="exists", value=True)], []
        return [], []
    if "wildcard" in clause and isinstance(clause["wildcard"], dict) and len(clause["wildcard"]) == 1:
        raw_field, raw_value = next(iter(clause["wildcard"].items()))
        if isinstance(raw_value, dict):
            raw_value = raw_value.get("value")
        field = _normalize_field(raw_field)
        if field is not None and isinstance(raw_value, str):
            return [
                FilterCondition(
                    field=field, operator="contains", value=raw_value.strip("*")
                )
            ], []
    return [], []


def _promote_entity_type_conditions(filters: SearchFilters) -> None:
    _ensure_spec_tables()
    """entityType eq/in 条件同步为 spec 收敛集（大小写不敏感——Alon 发小写值）

    条件本体保留在 must（未匹配任何 spec 的值仍产出空结果，不放行全量），
    收敛集仅用于缩小扫描的 spec 池。
    """
    pool_keys = {key.lower() for key in _SEARCHABLE_SPECS} | {
        key.lower() for key in _INDEX_ONLY_SPECS
    }
    promoted = set(filters.entity_types)
    for condition in filters.must:
        if condition.field != "entityType" or condition.operator not in {"eq", "in"}:
            continue
        values = [condition.value] if condition.operator == "eq" else list(condition.value)
        for value in values:
            text = str(value)
            if text.lower() in pool_keys:
                promoted.add(text)
    filters.entity_types = list(promoted)


def _detect_es_bool(query_filter: dict) -> dict | None:
    """识别 ES bool 信封：{query:{bool:{...}}} 或 {bool:{...}}"""
    inner = query_filter.get("query")
    if isinstance(inner, dict) and isinstance(inner.get("bool"), dict):
        return inner["bool"]
    if isinstance(query_filter.get("bool"), dict):
        return query_filter["bool"]
    return None


def parse_query_filter(query_filter: dict | None) -> SearchFilters:
    """解析 OM 风格过滤对象（平面形态未知键忽略；entityType 接受 str 或 list）

    结构化形态（出现 must/must_not 键）按显式契约解析：未知 field/operator、
    形态不符（in 非数组 / exists 非布尔）抛 EntityValidationError（400）；
    平面键可与之并存（builder 与分类导航正交叠加）。
    S1：兼容 ES bool 信封（Alon 前端形态）——term/terms/match/exists 子句
    归一为条件（未知字段忽略），entityType 条件提升为收敛集。
    """
    if not query_filter:
        return SearchFilters()
    entity_types = query_filter.get("entityType") or []
    if isinstance(entity_types, str):
        entity_types = [entity_types]
    filters = SearchFilters(
        entity_types=[str(item) for item in entity_types],
        tag=query_filter.get("tag"),
        owner=query_filter.get("owner"),
        domain=query_filter.get("domain"),
    )
    if "must" in query_filter or "must_not" in query_filter:
        for key, target in (("must", filters.must), ("must_not", filters.must_not)):
            raw_conditions = query_filter.get(key) or []
            if not isinstance(raw_conditions, list):
                raise EntityValidationError(f"queryFilter.{key} 必须是条件数组")
            for index, raw in enumerate(raw_conditions):
                target.append(_parse_condition(raw, f"{key}[{index}]"))
        _promote_entity_type_conditions(filters)
        return filters
    es_bool = _detect_es_bool(query_filter)
    if es_bool is not None:
        for index, clause in enumerate(es_bool.get("must") or []):
            positive, negative = _es_clause_to_conditions(clause, f"must[{index}]")
            filters.must.extend(positive)
            filters.must_not.extend(negative)
        for index, clause in enumerate(es_bool.get("should") or []):
            positive, negative = _es_clause_to_conditions(clause, f"should[{index}]")
            filters.must.extend(positive)
            filters.must_not.extend(negative)
        for index, clause in enumerate(es_bool.get("must_not") or []):
            positive, negative = _es_clause_to_conditions(clause, f"must_not[{index}]")
            filters.must_not.extend(positive)
            filters.must.extend(negative)
        _promote_entity_type_conditions(filters)
    return filters


async def _expand_tag_under(session: AsyncSession, filters: SearchFilters) -> SearchFilters:
    """C13 under 预处理：tag under {fqn} → tag in {子树 FQN 集}（原位重写）

    子树含自身（tag_entity FQN 前缀，软删过滤）；空子树重写为恒假哨兵
    （name exists=false——name 恒非空非空串，恒假；避开 NUL 字节绑定限制）
    而非放行全部。
    """
    from ontology.entities import TAG_SPEC

    # 闭包不继承外层 async，须自声明 async 并由调用方 await
    async def _rewrite(conditions: list[FilterCondition]) -> None:
        for index, condition in enumerate(conditions):
            if condition.field != "tag" or condition.operator != "under":
                continue
            root = str(condition.value)
            model = TAG_SPEC.model
            query = select(model.fully_qualified_name).where(
                model.deleted.is_(False),
                (model.fully_qualified_name == root)
                | model.fully_qualified_name.like(f"{root}.%"),
            )
            subtree = [
                str(row[0]) for row in (await session.execute(query)).all()
            ]
            if subtree:
                conditions[index] = FilterCondition(
                    field="tag", operator="in", value=subtree
                )
            else:
                conditions[index] = FilterCondition(
                    field="name", operator="exists", value=False
                )

    await _rewrite(filters.must)
    await _rewrite(filters.must_not)
    return filters


async def _enrich_es_reference_fields(session: AsyncSession, docs: list[dict]) -> None:
    """S1 契约补齐：payload 浅父引用/字符串 service 富化为 OM EntityReference 形状

    vendor 实体模型对 EntityReference 的 id 必填（sql_lineage es_search_from_fqn
    回路校验），资产 payload 既有浅引用（仅 fullyQualifiedName）在搜索 _source
    上同样炸校验——与详情路径 enrich_entity_references 同款富化：读时注入不改
    存储，解析命中才覆盖，未命中保持原样（既有消费方字段集合不变）。
    """
    from ontology.services.entity.entity_serializer import (
        ASSET_PARENT_REFS,
        ASSET_SERVICE_TYPE,
    )

    spec_by_type: dict = {}
    _ensure_spec_tables()
    for spec in {**_SEARCHABLE_SPECS, **_INDEX_ONLY_SPECS}.values():
        spec_by_type.setdefault(spec.entity_type, spec)

    def _ref_fqn(value) -> str | None:
        # 浅引用两种形态：仅 FQN 的 dict / 裸字符串（_serialize_es service 兜底）
        if isinstance(value, dict) and value.get("fullyQualifiedName") and not value.get("id"):
            return str(value["fullyQualifiedName"])
        if isinstance(value, str) and value:
            return value
        return None

    wanted: dict[str, set[str]] = {}
    for doc in docs:
        entity_type = doc.get("entityType")
        if not entity_type:
            continue
        root_type = ASSET_SERVICE_TYPE.get(entity_type)
        if root_type:
            row_fqn = str(doc.get("fullyQualifiedName") or "")
            service_fqn = _ref_fqn(doc.get("service")) or (
                row_fqn.partition(".")[0] if "." in row_fqn else None
            )
            if service_fqn:
                wanted.setdefault(root_type, set()).add(service_fqn)
        for _payload_key, ref_type in ASSET_PARENT_REFS.get(entity_type, ()):
            ref_fqn = _ref_fqn(doc.get(_payload_key))
            if ref_fqn:
                wanted.setdefault(ref_type, set()).add(ref_fqn)

    resolved: dict[tuple[str, str], object] = {}
    for ref_type, fqns in wanted.items():
        spec = spec_by_type.get(ref_type)
        if spec is None:
            continue
        rows = (
            await session.execute(
                # 引用富化为形状补全（同详情路径 enrich 口径）：不筛软删行——
                # 被引用行软删不影响 EntityReference 形状合法性
                select(spec.model).where(
                    spec.model.fully_qualified_name.in_(fqns)
                )
            )
        ).scalars().all()
        for row in rows:
            resolved[(ref_type, row.fully_qualified_name)] = row

    def _ref_dict(ref_type: str, row) -> dict:
        return {
            "id": str(row.id),
            "type": ref_type,
            "name": row.name,
            "fullyQualifiedName": row.fully_qualified_name,
        }

    for doc in docs:
        entity_type = doc.get("entityType")
        if not entity_type:
            continue
        root_type = ASSET_SERVICE_TYPE.get(entity_type)
        if root_type:
            row_fqn = str(doc.get("fullyQualifiedName") or "")
            service_fqn = _ref_fqn(doc.get("service")) or (
                row_fqn.partition(".")[0] if "." in row_fqn else None
            )
            row = resolved.get((root_type, service_fqn)) if service_fqn else None
            if row is not None:
                doc["service"] = _ref_dict(root_type, row)
        for payload_key, ref_type in ASSET_PARENT_REFS.get(entity_type, ()):
            ref_fqn = _ref_fqn(doc.get(payload_key))
            if not ref_fqn:
                continue
            row = resolved.get((ref_type, ref_fqn))
            if row is not None:
                doc[payload_key] = _ref_dict(ref_type, row)


def _target_specs(filters: SearchFilters, index: str | None = None) -> list:
    _ensure_spec_tables()
    # S1：index 参数定向（未知 index 回退全量 dataAsset 池）
    if index:
        types = _INDEX_TYPE_MAP.get(index)
        if types:  # 空列表=全池语义（dataAsset）与未知 index 同走回退
            specs = [
                _SEARCHABLE_SPECS[key]
                for key in _SEARCHABLE_SPECS
                if key.lower() in {t.lower() for t in types}
            ]
            specs += [
                spec
                for key, spec in _INDEX_ONLY_SPECS.items()
                if key.lower() in {t.lower() for t in types}
            ]
            return specs
    if filters.entity_types:
        lowered = {etype.lower() for etype in filters.entity_types}
        return [
            spec
            for key, spec in {**_SEARCHABLE_SPECS, **_INDEX_ONLY_SPECS}.items()
            if key.lower() in lowered
        ]
    return list(_SEARCHABLE_SPECS.values())


def _text_expression(model) -> ColumnElement:
    """参与全文检索的拼接文本：name + displayName + aliases + description + 拼音（C7 D3）

    aliases（OM 2.0.7 表别名）为 JSONB 字符串数组，取 `->>` 文本形态并入
    分词面：数组括号/引号不参与分词，别名词条可命中全文通道。
    """
    from ontology.common.jsonb_utils import jsonb_extract_text

    return func.concat_ws(
        " ",
        model.name,
        func.coalesce(jsonb_extract_text(model.payload, "displayName"), ""),
        func.coalesce(jsonb_extract_text(model.payload, "aliases"), ""),
        func.coalesce(jsonb_extract_text(model.payload, "description"), ""),
        func.coalesce(jsonb_extract_text(model.payload, "pinyin", "full"), ""),
        func.coalesce(jsonb_extract_text(model.payload, "pinyin", "abbr"), ""),
    )


def _service_type_expression(model) -> ColumnElement:
    """serviceType 取值：载荷内嵌键优先，缺失时经 payload.service 引用回查服务实体。

    OM ES 文档将父服务 serviceType 反规范化进全部子实体文档（database/
    databaseSchema/table 等）；本项目实体行仅服务实体自身 payload 带该键，
    Alon 探索树数据库根下钻依赖的 serviceType 桶/过滤需按引用补齐。
    """
    from ontology.common.jsonb_utils import jsonb_extract_text

    service_model = get_entity_spec("databaseService").model
    # 无 service 引用时按 FQN 首段回查（资产 create 只落父引用，
    # database/databaseSchema/table 族 FQN 首段恒为服务名）
    ref_fqn = func.coalesce(
        jsonb_extract_text(model.payload, "service", "fullyQualifiedName"),
        func.split_part(model.fully_qualified_name, ".", 1),
    )
    ref_type = jsonb_extract_text(model.payload, "service", "type")
    lookup = (
        select(jsonb_extract_text(service_model.payload, "serviceType"))
        .where(
            service_model.tenant_id == model.tenant_id,
            service_model.fully_qualified_name == ref_fqn,
            ref_type.is_(None) | (service_model.entity_type == ref_type),
        )
        .limit(1)
        .scalar_subquery()
    )
    return func.coalesce(jsonb_extract_text(model.payload, "serviceType"), lookup)


def _like_prefix(column, value) -> ColumnElement:
    """ES prefix 语义 → 字面量前缀 LIKE（转义 %/_/\\ 通配）"""
    escaped = str(value).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.like(f"{escaped}%", escape="\\")


def _domain_condition_expression(model, operator: str, value) -> ColumnElement:
    """domain 过滤 = payload 直挂（dataProduct 形态 payload.domain 键）
    ∪ assetOf 边挂载（普通资产挂载仅存边表，payload 无 domain 键——
    读 payload 单键会恒 NULL，域资产页签退化为全量，2026-11-19 修复）。
    under = 域自身 + 全部子域（FQN 前缀 `v.`）。"""
    import sqlalchemy

    from framework.tenant.context import TenantContext
    from ontology.common.jsonb_utils import jsonb_extract_text
    from ontology.models.domain import DomainEntity
    from ontology.models.entity_relation import EntityRelationEdge

    payload_expr = jsonb_extract_text(model.payload, "domain", "fullyQualifiedName")
    tenant_id = TenantContext.get_tenant_id()

    def edge_match(fqn_pred) -> ColumnElement:
        return (
            select(sqlalchemy.literal(1))
            .where(
                EntityRelationEdge.from_id == model.id,
                EntityRelationEdge.relation == "assetOf",
                EntityRelationEdge.tenant_id == tenant_id,
                DomainEntity.id == EntityRelationEdge.to_id,
                DomainEntity.deleted.is_(False),
                DomainEntity.tenant_id == tenant_id,
                fqn_pred(DomainEntity.fully_qualified_name),
            )
            .correlate(model)
            .exists()
        )

    def combined(fqn_pred) -> ColumnElement:
        return or_(fqn_pred(payload_expr), edge_match(fqn_pred))

    if operator == "eq":
        target = str(value)
        return combined(lambda col: col == target)
    if operator == "in":
        values = [str(item) for item in value]
        return combined(lambda col: col.in_(values))
    if operator == "prefix":
        prefix_text = str(value)
        return combined(lambda col: _like_prefix(col, prefix_text))
    root = str(value)
    return combined(lambda col: or_(col == root, _like_prefix(col, f"{root}.")))


def _data_product_condition_expression(model, operator: str, value) -> ColumnElement:
    """dataProducts 过滤 = payload.assets 直挂（创建/PATCH 内嵌引用）
    ∪ assetOf 边挂载（assets/add 面仅存边表，payload 无 assets 键——
    与 domain 过滤同构双真源）。数据产品无层级，under 语义同 eq。"""
    import json

    import sqlalchemy
    from sqlalchemy import Text, literal
    from sqlalchemy.dialects.postgresql import JSONB

    from framework.tenant.context import TenantContext
    from ontology.common.jsonb_utils import jsonb_extract
    from ontology.models.domain import DataProductEntity
    from ontology.models.entity_relation import EntityRelationEdge

    tenant_id = TenantContext.get_tenant_id()

    def edge_match(fqn_pred) -> ColumnElement:
        return (
            select(sqlalchemy.literal(1))
            .where(
                EntityRelationEdge.from_id == model.id,
                EntityRelationEdge.relation == "assetOf",
                EntityRelationEdge.tenant_id == tenant_id,
                DataProductEntity.id == EntityRelationEdge.to_id,
                DataProductEntity.deleted.is_(False),
                DataProductEntity.tenant_id == tenant_id,
                fqn_pred(DataProductEntity.fully_qualified_name),
            )
            .correlate(model)
            .exists()
        )

    def payload_match(candidate: str) -> ColumnElement:
        # 参数显式 Text：避免 JSONB 绑定处理器把字符串再 dumps 一层（tag 家族同款）
        ref_literal = func.cast(
            literal(json.dumps([{"fullyQualifiedName": candidate}], ensure_ascii=False), Text),
            JSONB,
        )
        return jsonb_extract(model.payload, "assets").op("@>")(ref_literal)

    if operator == "prefix":
        # payload 数组无标量表达式，前缀语义仅由边表承载
        return edge_match(lambda col: _like_prefix(col, str(value)))
    candidates = (
        [str(value)]
        if operator in {"eq", "under"}
        else [str(item) for item in value]
    )
    return or_(
        *(
            or_(
                payload_match(candidate),
                edge_match(lambda col, candidate=candidate: col == candidate),
            )
            for candidate in candidates
        )
    )


def _field_expression(spec, cond_field: str) -> ColumnElement:
    """结构化条件字段 → SQL 表达式（tag 走 containment 特殊路径，不在此列）"""
    import sqlalchemy

    from ontology.common.jsonb_utils import jsonb_extract_text

    model = spec.model
    if cond_field == "entityType":
        # 共享单表按实体列收敛；单表模型与 spec 常量比较（恒真/恒假语义仍正确）
        if "entity_type" in model.__table__.columns:
            return model.entity_type
        return sqlalchemy.literal(spec.entity_type)
    if cond_field == "service":
        if spec.entity_type == "ingestionPipeline":
            # 管线 FQN 为裸名（创建不派生层级，首段非服务名），服务定位
            # 经 payload.service.id 回查（AddAgentDialog 引用仅存 id+type）
            from ontology.common.jsonb_utils import jsonb_extract_text

            service_model = get_entity_spec("databaseService").model
            return (
                select(service_model.fully_qualified_name)
                .where(
                    service_model.tenant_id == model.tenant_id,
                    service_model.id
                    == jsonb_extract_text(model.payload, "service", "id"),
                )
                .limit(1)
                .scalar_subquery()
            )
        return func.split_part(model.fully_qualified_name, ".", 1)
    if cond_field == "database":
        return func.split_part(model.fully_qualified_name, ".", 2)
    if cond_field == "databaseSchema":
        return func.split_part(model.fully_qualified_name, ".", 3)
    if cond_field == "serviceType":
        return _service_type_expression(model)
    if cond_field == "tier":
        # OM tier 为 TagLabel 形态 {tagFQN, ...}
        return jsonb_extract_text(model.payload, "tier", "tagFQN")
    if cond_field == "deleted":
        return sqlalchemy.cast(model.deleted, sqlalchemy.Text)
    if cond_field == "name":
        return model.name
    if cond_field in {"displayName", "description"}:
        return jsonb_extract_text(model.payload, cond_field)
    if cond_field == "owner":
        return jsonb_extract_text(model.payload, "owner", "id")
    return jsonb_extract_text(model.payload, "domain", "fullyQualifiedName")


def _condition_expression(spec, condition: FilterCondition) -> ColumnElement:
    """单条结构化条件 → SQL（tag 家族 containment；其余字段统一操作符矩阵）"""
    import json

    from sqlalchemy import Text, and_, literal
    from sqlalchemy.dialects.postgresql import JSONB

    from ontology.common.jsonb_utils import jsonb_extract, jsonb_extract_text

    model = spec.model
    cond_field, operator, value = condition.field, condition.operator, condition.value

    if cond_field == "tag":
        def containment(candidate) -> ColumnElement:
            # 参数显式 Text：避免 JSONB 绑定处理器把字符串再 dumps 一层
            tag_literal = func.cast(
                literal(json.dumps([{"tagFQN": str(candidate)}], ensure_ascii=False), Text),
                JSONB,
            )
            return jsonb_extract(model.payload, "tags").op("@>")(tag_literal)

        tags_length = func.jsonb_array_length(
            func.coalesce(jsonb_extract(model.payload, "tags"), func.cast("[]", JSONB))
        )
        if operator in {"contains", "eq"}:
            return containment(value)
        if operator == "neq":
            return not_(containment(value))
        if operator == "in":
            return or_(*(containment(candidate) for candidate in value))
        if operator == "under":
            # C13：under 必须先经 _expand_tag_under 重写为 in，残留即上游漏调
            raise EntityValidationError("tag under 条件未展开（缺少 _expand_tag_under 预处理）")
        return (tags_length > 0) if value else not_(tags_length > 0)

    if cond_field == "domain" and operator in {"eq", "in", "prefix", "under"}:
        return _domain_condition_expression(model, operator, value)

    if cond_field == "dataProduct" and operator in {"eq", "in", "prefix", "under"}:
        return _data_product_condition_expression(model, operator, value)

    base = _field_expression(spec, cond_field)
    if cond_field == "owner" and operator == "contains":
        # contains 语义面向人读：匹配 owner.name 展示名
        return jsonb_extract_text(model.payload, "owner", "name").ilike(f"%{str(value)}%")
    # S1：entityType 大小写不敏感（Alon ES 形态发小写值，内部类型为 camelCase）
    if cond_field == "entityType" and operator in {"eq", "neq"}:
        lowered = func.lower(base)
        return (lowered == str(value).lower()) if operator == "eq" else (
            lowered != str(value).lower()
        )
    if cond_field == "entityType" and operator == "in":
        lowered_values = [str(item).lower() for item in value]
        return func.lower(base).in_(lowered_values)
    if operator == "contains":
        return base.ilike(f"%{str(value)}%")
    if operator == "prefix":
        return _like_prefix(base, value)
    if operator == "eq":
        return base == str(value)
    if operator == "neq":
        return base != str(value)
    if operator == "in":
        return base.in_([str(item) for item in value])
    # exists：文本字段空串视同缺失；其余仅判 NULL
    present: ColumnElement = base.isnot(None)
    if cond_field in {"name", "displayName", "description"}:
        present = and_(base.isnot(None), base != "")
    return present if value else not_(present)


def _table_conditions(spec, filters: SearchFilters) -> list[ColumnElement]:
    model = spec.model
    # S1：include_deleted（ES deleted 参数）True 时放宽软删过滤
    conditions: list[ColumnElement] = (
        [] if filters.include_deleted else [model.deleted.is_(False)]
    )
    if "entity_type" in model.__table__.columns:
        # D8 共享单表：检索条件按 spec 类型隔离，防止跨类型串行
        conditions.append(model.entity_type == spec.entity_type)
    if filters.must:
        conditions.append(and_(*(_condition_expression(spec, c) for c in filters.must)))
    if filters.must_not:
        # must_not ES bool 语义：各条件分别排除（任一命中即剔除）——NOT(c1 ∨ c2 ∨ …)。
        # 旧 NOT(AND) 包络在多条件并列时语义相反（¬c1 ∨ ¬c2）：弹窗「排除已挂资产」
        # 发域/产品 term ∪ entityType terms 并列，不在 terms 的表被短路放行漏排。
        # COALESCE(…, FALSE) 兜 NULL：containment/引用类条件（tag/dataProducts/
        # domains）对缺键行返回 NULL，NOT(NULL) 仍为 NULL 会在 WHERE 静默丢行——
        # must_not dataProducts term 曾把无 assets 键的全库资产排空（2026-11-25
        # 实证）；ES 语义「字段缺失=不匹配=放行」，与 COALESCE 结果一致
        conditions.append(
            not_(func.coalesce(or_(*(_condition_expression(spec, c) for c in filters.must_not)), False))
        )
    if filters.tag:
        import json

        from sqlalchemy.dialects.postgresql import JSONB

        from ontology.common.jsonb_utils import jsonb_extract

        from sqlalchemy import Text, literal

        # 参数显式 Text：避免 JSONB 绑定处理器把字符串再 dumps 一层
        tag_literal = func.cast(
            literal(json.dumps([{"tagFQN": filters.tag}], ensure_ascii=False), Text),
            JSONB,
        )
        conditions.append(jsonb_extract(model.payload, "tags").op("@>")(tag_literal))
    if filters.owner:
        from ontology.common.jsonb_utils import jsonb_extract_text

        conditions.append(
            jsonb_extract_text(model.payload, "owner", "id") == filters.owner
        )
    if filters.domain:
        from ontology.common.jsonb_utils import jsonb_extract_text

        conditions.append(
            jsonb_extract_text(model.payload, "domain", "fullyQualifiedName")
            == filters.domain
        )
    return conditions


def _aliases_exact(model, q: str) -> ColumnElement:
    """别名精确通道（OM 2.0.7）：payload.aliases 包含 q 即命中

    参数显式 Text：规避 JSONB 绑定处理器二次 dumps（同 tag containment）。"""
    import json

    from sqlalchemy import Text, literal
    from sqlalchemy.dialects.postgresql import JSONB

    from ontology.common.jsonb_utils import jsonb_extract

    alias_literal = func.cast(
        literal(json.dumps([q], ensure_ascii=False), Text), JSONB
    )
    return jsonb_extract(model.payload, "aliases").op("@>")(alias_literal)


def _match_expression(spec, q: str) -> tuple[ColumnElement, ColumnElement]:
    """全文匹配表达式（主词 + 拼音变体多 tsquery OR）+ 精确通道

    精确通道（E2E 2026-09-30）：name/FQN 与 q 全等即命中（rank 提升到 1.0）。
    完整 FQN 含点号时 plainto_tsquery 分词无法对上 name 索引，
    图谱页的 FQN→id 解析正依赖此通道。OM 2.0.7 起别名（aliases）
    纳入精确通道：q 全等别名即命中（rank 同抬 1.0）。
    """
    from ontology.common.pinyin_utils import pinyin_query_variants

    model = spec.model
    tsv = func.to_tsvector("jiebacfg", _text_expression(model))
    ts_queries = [func.plainto_tsquery("jiebacfg", q)]
    ts_queries.extend(
        func.plainto_tsquery("jiebacfg", variant)
        for variant in pinyin_query_variants(q)
    )
    exact = or_(
        model.fully_qualified_name == q,
        model.name == q,
        _aliases_exact(model, q),
    )
    match = or_(exact, *(tsv.op("@@")(ts_query) for ts_query in ts_queries))
    return match, exact


def _fulltext_query(spec, q: str, filters: SearchFilters):
    """主词 + 拼音变体多 tsquery OR 匹配，rank 求和（C7 D3）：

    原词通道不受变体影响（OR 语义）；变体命中叠加 rank——拼音为增强位，
    不与原词 AND 膨胀。变体生成失败降级仅原词。精确通道 rank 抬到 1.0。
    """
    import sqlalchemy

    model = spec.model
    tsv = func.to_tsvector("jiebacfg", _text_expression(model))
    if not q.strip():
        match, exact = sqlalchemy.true(), sqlalchemy.false()
    else:
        match, exact = _match_expression(spec, q)
    text_rank = sum(
        func.ts_rank(tsv, func.plainto_tsquery("jiebacfg", part))
        for part in _rank_terms(q)
    )
    rank = func.greatest(text_rank, case((exact, 1.0), else_=0.0)).label("rank")
    query = (
        select(
            model.id.label("id"),
            model.name.label("name"),
            model.fully_qualified_name.label("fqn"),
            model.payload.label("payload"),
            model.deleted.label("deleted"),
            __import__("sqlalchemy").literal(spec.entity_type).label("entity_type"),
            rank,
        )
        .where(match, *_table_conditions(spec, filters))
        .order_by(rank.desc())
    )
    # 空查询为浏览语义（match 恒真）：不截断召回池，否则每类型只取任意 _TOP_K 条，
    # 弹窗/探索列表尾部资产不可见（hr-lab 30 表缺 4 张实证）；带词检索保持 _TOP_K
    if q.strip():
        query = query.limit(_TOP_K)
    return query


def _rank_terms(q: str) -> list[str]:
    """参与 rank 求和的词项（主词 + 拼音变体；变体生成失败降级仅主词）"""
    from ontology.common.pinyin_utils import pinyin_query_variants

    try:
        return [q, *pinyin_query_variants(q)]
    except Exception:  # noqa: BLE001 与原实现一致：变体失败降级
        return [q]


def _vector_query(spec, q_embedding: list[float], filters: SearchFilters):
    """向量通道：entity_embedding 关联（framework vector_recall 不支持 join，
    距离语义与其一致：cosine 距离升序，score = 1 - distance）

    距离右值直接传 list：pgvector 绑定处理器自行序列化，预格式化字符串
    会被二次转换抛 ValueError。
    """
    model = spec.model
    distance = EntityEmbedding.embedding.cosine_distance(q_embedding).label("distance")
    return (
        select(
            model.id.label("id"),
            model.name.label("name"),
            model.fully_qualified_name.label("fqn"),
            model.payload.label("payload"),
            model.deleted.label("deleted"),
            __import__("sqlalchemy").literal(spec.entity_type).label("entity_type"),
            distance,
        )
        .join(
            EntityEmbedding,
            and_(
                EntityEmbedding.entity_id == model.id,
                EntityEmbedding.entity_type == spec.entity_type,
            ),
        )
        .where(*_table_conditions(spec, filters))
        .order_by(distance.asc())
        .limit(_TOP_K)
    )


async def _cached_query_embedding(q: str) -> list[float]:
    """查询向量 LRU（TTL）缓存；失败负缓存（短 TTL）后向上抛由调用方降级

    嵌入后端故障（如 502）时单次调用可耗数秒，负缓存保证后续查询在
    TTL 窗口内即时走纯全文降级，不重复等待。
    """
    now = time.monotonic()
    cached = _QUERY_EMBED_CACHE.get(q)
    if cached:
        cached_at, vector = cached
        ttl = (
            _EMBED_CACHE_TTL_SECONDS
            if vector is not None
            else _EMBED_FAILURE_TTL_SECONDS
        )
        if now - cached_at < ttl:
            if vector is None:
                raise RuntimeError("嵌入提供方近期失败（负缓存生效中）")
            return vector
        _QUERY_EMBED_CACHE.pop(q, None)
    try:
        vectors = await get_embedding_provider().embed([q])
    except Exception:
        if len(_QUERY_EMBED_CACHE) >= _EMBED_CACHE_MAX_ENTRIES:
            oldest = min(_QUERY_EMBED_CACHE, key=lambda key: _QUERY_EMBED_CACHE[key][0])
            _QUERY_EMBED_CACHE.pop(oldest, None)
        _QUERY_EMBED_CACHE[q] = (now, None)
        raise
    vector = vectors[0]
    if len(_QUERY_EMBED_CACHE) >= _EMBED_CACHE_MAX_ENTRIES:
        oldest = min(_QUERY_EMBED_CACHE, key=lambda key: _QUERY_EMBED_CACHE[key][0])
        _QUERY_EMBED_CACHE.pop(oldest, None)
    _QUERY_EMBED_CACHE[q] = (now, vector)
    return vector


class SearchService:
    """探索检索：分表双通道召回 -> rrf 融合 -> 全局排序切片"""

    async def search(
        self,
        session: AsyncSession,
        q: str,
        query_filter: dict | None = None,
        *,
        limit: int = 10,
        offset: int = 0,
        index: str | None = None,
        include_deleted: bool = False,
        serializer: str = "default",
    ) -> dict:
        parsed = parse_query_filter(query_filter)
        parsed.include_deleted = include_deleted
        filters = await _expand_tag_under(session, parsed)
        specs = _target_specs(filters, index)

        # E2E 2026-09-30：embed 单次 ~4.5s，先起任务与全文通道并行重叠，
        # 总时延 max(embed, fulltext) 而非两者之和；缓存命中则零时延
        embed_task = asyncio.create_task(_cached_query_embedding(q)) if q else None
        try:
            global_hits = []
            channel_rows: dict[str, list] = {"fulltext": [], "vector": []}
            for spec in specs:
                result = await session.execute(_fulltext_query(spec, q, filters))
                rows = result.mappings().all()
                if rows:
                    channel_rows["fulltext"].extend(
                        collect_hits(
                            rows, "fulltext", score_extractor=lambda row: row["rank"]
                        )
                    )

            q_embedding = None
            if embed_task is not None:
                try:
                    q_embedding = await embed_task
                except Exception as error:  # noqa: BLE001 降级：向量缺失时纯全文可用
                    _logger.warning(f"检索向量不可用，降级纯全文: {error}")
            if q_embedding is not None:
                for spec in specs:
                    vector_result = await session.execute(
                        _vector_query(spec, q_embedding, filters)
                    )
                    vector_rows = vector_result.mappings().all()
                    if vector_rows:
                        channel_rows["vector"].extend(
                            collect_hits(
                                vector_rows,
                                "vector",
                                score_extractor=lambda row: 1.0 - row["distance"],
                            )
                        )
            channels = {
                name: hits for name, hits in channel_rows.items() if hits
            }
            if channels:
                global_hits.extend(fuse(channels, strategy="rrf"))
        finally:
            # 全文通道异常时回收挂起的 embed 任务，避免悬挂协程
            if embed_task is not None and not embed_task.done():
                embed_task.cancel()

        # 跨通道去重：同一实体多通道命中按 RRF 惯例累加倒数名次分
        merged_scores: dict[tuple, float] = {}
        hit_by_key = {}
        for hit in global_hits:
            key = (hit.row["entity_type"], hit.row["id"])
            merged_scores[key] = merged_scores.get(key, 0.0) + hit.fused_score
            if key not in hit_by_key:
                hit_by_key[key] = hit
        deduped = [(score, hit_by_key[key]) for key, score in merged_scores.items()]
        deduped.sort(key=lambda pair: pair[0], reverse=True)

        total = len(deduped)
        page_hits = [hit for _, hit in deduped[offset : offset + limit]]
        from ontology.common.paging import build_paging

        serialize = self._serialize_es if serializer == "es" else self._serialize
        data = [serialize(hit.row) for hit in page_hits]
        if serializer == "es":
            await _enrich_es_reference_fields(session, data)
        return {
            "data": data,
            "total": total,
            "paging": build_paging(offset=offset, limit=limit, total=total),
        }


    async def facets(
        self,
        session: AsyncSession,
        query_filter: dict | None = None,
        *,
        q: str = "",
        index: str | None = None,
    ) -> dict:
        """分面聚合：entityType/tag 既有键 + domain/owner/service 扩维（C7 D4）

        扩维 group count 与计数同走 _table_conditions 过滤收敛（tag 既有口径
        不动）；service 按资产 FQN 首段聚合（八类服务资产 FQN 形态保证）。
        E2E 2026-09-30：q 非空时分面与命中同走全文匹配（含精确通道），
        消除「data=0 但 facets 有计数」的口径脱钩；tag 聚合补挂同一过滤。
        """
        from sqlalchemy import func as sa_func

        from ontology.common.jsonb_utils import jsonb_extract_text

        filters = await _expand_tag_under(session, parse_query_filter(query_filter))
        entity_type_facets: list[dict] = []
        tag_counts: dict[str, int] = {}
        domain_counts: dict[str, int] = {}
        owner_counts: dict[str, int] = {}
        service_counts: dict[str, int] = {}

        for spec in _target_specs(filters, index):
            model = spec.model
            conditions = _table_conditions(spec, filters)
            if q:
                match, _exact = _match_expression(spec, q)
                conditions = [*conditions, match]
            count_result = await session.execute(
                select(sa_func.count(model.id)).where(*conditions)
            )
            count = int(count_result.scalar_one())
            if not count:
                continue
            entity_type_facets.append({"name": spec.entity_type, "count": count})

            tag_result = await session.execute(
                select(
                    sa_func.jsonb_array_elements(model.payload["tags"]).op("->>")("tagFQN").label("tag_fqn"),
                    sa_func.count().label("count"),
                )
                .where(*conditions)
                .group_by("tag_fqn")
            )
            for tag_fqn, tag_count in tag_result.all():
                if tag_fqn:
                    tag_counts[tag_fqn] = tag_counts.get(tag_fqn, 0) + int(tag_count)

            domain_result = await session.execute(
                select(
                    jsonb_extract_text(model.payload, "domain", "fullyQualifiedName").label("value"),
                    sa_func.count().label("count"),
                )
                .where(*conditions)
                .group_by("value")
            )
            for value, group_count in domain_result.all():
                if value:
                    domain_counts[value] = domain_counts.get(value, 0) + int(group_count)

            owner_result = await session.execute(
                select(
                    jsonb_extract_text(model.payload, "owner", "id").label("value"),
                    sa_func.count().label("count"),
                )
                .where(*conditions)
                .group_by("value")
            )
            for value, group_count in owner_result.all():
                if value:
                    owner_counts[value] = owner_counts.get(value, 0) + int(group_count)

            service_result = await session.execute(
                select(
                    sa_func.split_part(model.fully_qualified_name, ".", 1).label("value"),
                    sa_func.count().label("count"),
                )
                .where(*conditions)
                .group_by("value")
            )
            for value, group_count in service_result.all():
                if value:
                    service_counts[value] = service_counts.get(value, 0) + int(group_count)

        def _top(counts: dict[str, int]) -> list[dict]:
            return [
                {"name": name, "count": count}
                for name, count in sorted(counts.items(), key=lambda pair: pair[1], reverse=True)[:20]
            ]

        return {
            "entityType": entity_type_facets,
            "tag": _top(tag_counts),
            "domain": _top(domain_counts),
            "owner": _top(owner_counts),
            "service": _top(service_counts),
        }

    @staticmethod
    def _serialize(row) -> dict:
        payload = dict(row["payload"] or {})
        payload.pop("tags", None)
        return {
            "entityType": row["entity_type"],
            "id": row["id"],
            "name": row["name"],
            "fullyQualifiedName": row["fqn"],
            "displayName": payload.get("displayName"),
            "description": payload.get("description"),
        }

    @staticmethod
    def _serialize_es(row) -> dict:
        """S1：ES _source 形态（GET /search/query）——payload 平铺 + 核心列覆盖

        payload 检索辅助键（pinyin）剥除；type 别名补 entityType（Alon 端
        `_source.type ?? _source.entityType` 回填消费）；service 缺实体引用时
        以 FQN 首段兜底（资产树按服务分组展示）。
        """
        payload = dict(row["payload"] or {})
        payload.pop("pinyin", None)
        from ontology.services.entity.entity_serializer import normalize_tag_sources

        payload = normalize_tag_sources(payload)
        source = {
            **payload,
            "id": row["id"],
            "name": row["name"],
            "fullyQualifiedName": row["fqn"],
            "entityType": row["entity_type"],
            "type": row["entity_type"],
            "deleted": bool(row["deleted"]),
        }
        if not isinstance(source.get("service"), (dict, list)) or not source.get("service"):
            fqn = str(row["fqn"] or "")
            if "." in fqn:
                source["service"] = fqn.split(".", 1)[0]
        return source

    async def es_aggregations(
        self,
        session: AsyncSession,
        query_filter: dict | None = None,
        *,
        q: str = "",
        index: str | None = None,
    ) -> dict:
        """S1：ES aggregations 形态（Alon 探索树消费的 5 个桶字段）

        键：entityType（树根计数）/ serviceType / service.displayName.keyword /
        database.displayName / databaseSchema.displayName（database 根树下钻链）；
        桶值 {key, doc_count}，按计数降序 top100。service/database/schema 桶
        以 FQN 段聚合（名称近似 displayName）。
        """
        from ontology.common.jsonb_utils import jsonb_extract_text

        bucket_fields = (
            ("serviceType", lambda m: _service_type_expression(m)),
            (
                "service.displayName.keyword",
                lambda m: func.split_part(m.fully_qualified_name, ".", 1),
            ),
            (
                "database.displayName",
                lambda m: func.split_part(m.fully_qualified_name, ".", 2),
            ),
            (
                "databaseSchema.displayName",
                lambda m: func.split_part(m.fully_qualified_name, ".", 3),
            ),
        )
        entity_counts: dict[str, int] = {}
        field_counts: dict[str, dict[str, int]] = {
            name: {} for name, _ in bucket_fields
        }

        parsed = parse_query_filter(query_filter)
        filters = await _expand_tag_under(session, parsed)
        for spec in _target_specs(filters, index):
            model = spec.model
            conditions = _table_conditions(spec, filters)
            if q:
                match, _exact = _match_expression(spec, q)
                conditions = [*conditions, match]
            count_result = await session.execute(
                select(func.count(model.id)).where(*conditions)
            )
            count = int(count_result.scalar_one())
            if not count:
                continue
            entity_counts[spec.entity_type] = (
                entity_counts.get(spec.entity_type, 0) + count
            )
            for name, expression in bucket_fields:
                rows = await session.execute(
                    select(expression(model).label("value"), func.count().label("cnt"))
                    .where(*conditions)
                    .group_by("value")
                )
                for value, group_count in rows.all():
                    if value:
                        field_counts[name][str(value)] = (
                            field_counts[name].get(str(value), 0) + int(group_count)
                    )

        def _buckets(counts: dict[str, int]) -> dict:
            return {
                "buckets": [
                    {"key": key, "doc_count": cnt}
                    for key, cnt in sorted(
                        counts.items(), key=lambda pair: pair[1], reverse=True
                    )[:100]
                ]
            }

        aggregations = {"entityType": _buckets(entity_counts)}
        aggregations.update({name: _buckets(counts) for name, counts in field_counts.items()})
        return aggregations


search_service = SearchService()
