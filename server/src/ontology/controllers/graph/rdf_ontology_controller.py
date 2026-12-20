"""RDF 本体面端点（Gv6：Alon G6 本体页消费 + Gv7 术语关系设置轻量读）

- GET /rdf/status：RDF 能力开关（本部署恒启用——术语图/导出均本地实现）
- GET /rdf/glossary/graph：术语图（节点=术语、边=层级 hypernymOf + termRelation）
- GET /rdf/graph/explore：实体关系图（graph_query_service.subgraph 投影）
- GET /rdf/graph/explore/export 与 /rdf/glossary/{id}/export：turtle / JSON-LD 导出
- GET /system/settings/glossaryTermRelationSettings：关系类型注册表 → OM 形态
  （写通道随批 7 治理设置页评估，登记台账）

挂载次序：/rdf/* 字面前缀与 rdf_search（/rdf/search/*）无交集，贪婪风险仅
存在于工厂 /{collection}/{ref}——本控制器路径均带 /rdf 或 /system 字面首段，
先于工厂挂载即可（module.py 既有次序天然满足）。
"""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import ORJSONResponse, PlainTextResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.clients.iam_client import get_iam_client
from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.entities import GLOSSARY_SPEC, GLOSSARY_TERM_SPEC
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.glossary.term_relation_service import EDGE_RELATION, term_relation_service
from ontology.services.graph.graph_query_service import graph_query_service

router = APIRouter()

_TURTLE_PREFIXES = (
    "@prefix om: <http://open-metadata.org/ontology#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
    "@prefix dct: <http://purl.org/dc/terms/> .\n"
)

_HIERARCHICAL_PREDICATES = {"broader", "narrower"}


def _relation_category(rdf_predicate: str | None) -> str:
    """rdf_predicate → OM RelationCategory（broader/narrower→Hierarchical 等）"""
    if not rdf_predicate:
        return "Associative"
    tail = rdf_predicate.rsplit("#", 1)[-1].rsplit("/", 1)[-1]
    if tail in _HIERARCHICAL_PREDICATES:
        return "Hierarchical"
    if "exactMatch" in tail or "synonym" in tail.lower():
        return "Equivalence"
    return "Associative"


async def _relation_type_options(session: AsyncSession) -> list[dict]:
    """注册表（system 12 类 + 自定义）→ OM GlossaryTermRelationType 形态"""
    from ontology.services.glossary.term_relation_type_service import (
        term_relation_type_service,
    )

    options = []
    for row in await term_relation_type_service.list_types(session):
        options.append(
            {
                "name": row["code"],
                "displayName": row["displayName"],
                "category": _relation_category(row.get("rdfPredicate")),
                "inverseRelation": row.get("inverse"),
                "systemDefined": row.get("systemDefined", False),
            }
        )
    return options


@router.get("/rdf/status", response_class=ORJSONResponse)
async def rdf_status():
    return {"enabled": True, "rdfEnabled": True, "status": "enabled"}


_PROFILER_CONFIGURATION_CODE = "profilerConfiguration"
_SAMPLE_DATA_KEYS = ("storeSampleData", "readSampleData")

# vendor MetricConfigurationDefinition 校验面镜像（extra='forbid'；源
# metadata/generated/schema/configuration/profilerConfiguration.py 与
# generated/schema/entity/data/table.py DataType）：畸形项若透传，
# 管线构建期 SamplerProcessor.__init__ 的 Settings.model_validate 必抛
# ValidationError 打断剖析/自动分类管线——读面失形项丢弃（fail-open）。
# vendor 树仅 metadata_ingestion 进程可导入（依赖方向 metadata_ingestion →
# ontology），此处以 frozenset 镜像；vendor 枚举变更时须同步。
_METRIC_CONFIGURATION_KEYS = frozenset({"dataType", "metrics", "disabled"})
_METRIC_TYPES = frozenset({
    "cardinalityDistribution", "columnCount", "columnNames", "countInSet",
    "distinctCount", "distinctProportion", "duplicateCount", "firstQuartile",
    "histogram", "iLikeCount", "iLikeRatio", "interQuartileRange",
    "likeCount", "likeRatio", "max", "maxLength", "mean", "median",
    "min", "minLength", "nonParametricSkew", "notLikeCount", "notRegexCount",
    "nullCount", "nullMissingCount", "nullProportion", "regexCount",
    "rowCount", "stddev", "sum", "system", "thirdQuartile", "uniqueCount",
    "uniqueProportion", "valueRank", "valuesCount",
})
_DATA_TYPES = frozenset({
    "AGGREGATEFUNCTION", "AGG_STATE", "ARRAY", "BIGINT", "BINARY", "BIT",
    "BITMAP", "BLOB", "BOOLEAN", "BYTEA", "BYTEINT", "BYTES", "CHAR",
    "CIDR", "CLOB", "DATE", "DATETIME", "DATETIMERANGE", "DECIMAL",
    "DOUBLE", "ENUM", "ERROR", "FIXED", "FLOAT", "GEOGRAPHY", "GEOMETRY",
    "HEIRARCHY", "HIERARCHYID", "HLL", "HLLSKETCH", "IMAGE", "INET",
    "INT", "INTERVAL", "IPV4", "IPV6", "JSON", "KPI", "LARGEINT", "LONG",
    "LONGBLOB", "LOWCARDINALITY", "MACADDR", "MAP", "MEASURE",
    "MEASURE HIDDEN", "MEASURE VISIBLE", "MEDIUMBLOB", "MEDIUMTEXT",
    "MONEY", "NTEXT", "NULL", "NUMBER", "NUMERIC", "PG_LSN", "PG_SNAPSHOT",
    "POINT", "POLYGON", "QUANTILE_STATE", "RECORD", "ROWID", "SET",
    "SMALLINT", "SPATIAL", "STRING", "STRUCT", "SUPER", "TABLE", "TEXT",
    "TIME", "TIMESTAMP", "TIMESTAMPZ", "TINYINT", "TSQUERY", "TSVECTOR",
    "TUPLE", "TXID_SNAPSHOT", "UINT", "UNION", "UNKNOWN", "UUID",
    "VARBINARY", "VARCHAR", "VARIANT", "XML", "YEAR",
})


def _valid_metric_configuration(item) -> bool:
    if not isinstance(item, dict) or not set(item) <= _METRIC_CONFIGURATION_KEYS:
        return False
    metrics = item.get("metrics")
    if metrics is not None and (
        not isinstance(metrics, list)
        or any(not isinstance(m, str) or m not in _METRIC_TYPES for m in metrics)
    ):
        return False
    data_type = item.get("dataType")
    if data_type is not None and (
        not isinstance(data_type, str) or data_type not in _DATA_TYPES
    ):
        return False
    disabled = item.get("disabled")
    return disabled is None or isinstance(disabled, bool)


async def _profiler_configuration_config_value(session: AsyncSession) -> dict:
    """iam 配置中心 `profilerConfiguration` 块 → vendor ProfilerConfiguration 形态。

    未配置/配置中心不可达回落全缺省（{"sampleDataConfig": None}，字段全可空
    即默认语义）。

    config_value 不能给 `{}`：vendor Settings.config_value 是大 Union 且
    TaskNotificationConfiguration（全可空成员）排在 ProfilerConfiguration
    之前，smart-union 会把 `{}` 解析成前者 → sampler 读 sampleDataConfig
    报 AttributeError。携带 ProfilerConfiguration 独有键 sampleDataConfig
    （回落态 null、配置态开关对象），TaskNotificationConfiguration 因
    extra='forbid' 拒收未知键，强制 Union 落到正确成员。
    """
    config_value: dict = {"sampleDataConfig": None}
    tenant_id = TenantContext.get_tenant_id()
    if not tenant_id:
        return config_value
    try:
        values = await get_iam_client().get_system_setting(
            session, tenant_id, _PROFILER_CONFIGURATION_CODE
        )
    except Exception:  # noqa: BLE001 配置中心不可达时按缺省放行（管线构建不炸）
        return config_value
    if not values:
        return config_value
    sample_data_config = {
        key: values[key] for key in _SAMPLE_DATA_KEYS if values.get(key) is not None
    }
    config_value["sampleDataConfig"] = sample_data_config or None
    metric_configuration = values.get("metricConfiguration")
    if isinstance(metric_configuration, list) and metric_configuration:
        valid_items = [
            item for item in metric_configuration if _valid_metric_configuration(item)
        ]
        if valid_items:
            config_value["metricConfiguration"] = valid_items
    return config_value


@router.get("/system/settings/profilerConfiguration", response_class=ORJSONResponse)
async def profiler_configuration_settings(session: AsyncSession = Depends(get_db_session)):
    """profilerConfiguration 系统设置读面（vendor ometa server_mixin 消费）。

    数据源 iam 配置中心 `profilerConfiguration` 块（平台设置页可配）；
    空值回落语义见 _profiler_configuration_config_value。
    """
    return {
        "config_type": "profilerConfiguration",
        "config_value": await _profiler_configuration_config_value(session),
    }


@router.get("/system/settings/glossaryTermRelationSettings", response_class=ORJSONResponse)
async def glossary_term_relation_settings(session: AsyncSession = Depends(get_db_session)):
    """Gv7 轻量读：术语关系类型配置（G6 页层级判定消费；写通道批 7 评估）"""
    return {
        "config_type": "glossaryTermRelationSettings",
        "config_value": {
            "relationTypes": await _relation_type_options(session),
        },
        "relationTypes": await _relation_type_options(session),
    }


async def _load_term_graph(
    session: AsyncSession,
    *,
    glossary_id: str | None,
    term_id: str | None,
    include_isolated: bool,
    limit: int,
    offset: int,
) -> dict:
    """术语图：节点（RdfGraphNode）+ 边（层级 hypernymOf + termRelation）"""
    repository = EntityRepository(GLOSSARY_TERM_SPEC)
    conditions = [GLOSSARY_TERM_SPEC.model.deleted.is_(False)]
    glossary_fqn = None
    if glossary_id:
        glossary = await EntityRepository(GLOSSARY_SPEC).get_by_id(session, glossary_id)
        if glossary is None:
            return {"nodes": [], "edges": [], "totalNodes": 0, "totalEdges": 0}
        glossary_fqn = glossary.fully_qualified_name
        conditions.append(
            GLOSSARY_TERM_SPEC.model.fully_qualified_name.like(f"{glossary_fqn}.%")
        )
    terms = (
        (
            await session.execute(
                select(GLOSSARY_TERM_SPEC.model)
                .where(*conditions)
                .order_by(GLOSSARY_TERM_SPEC.model.name)
                .offset(offset)
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    term_ids = [term.id for term in terms]
    id_by_fqn = {term.fully_qualified_name: term.id for term in terms}
    term_by_id = {term.id: term for term in terms}

    nodes: list[dict] = []
    for term in terms:
        payload = term.payload or {}
        nodes.append(
            {
                "id": term.id,
                "name": term.name,
                "label": payload.get("displayName") or term.name,
                "type": "glossaryTerm",
                "fullyQualifiedName": term.fully_qualified_name,
                "glossaryId": glossary_fqn or term.fully_qualified_name.split(".", 1)[0],
                "description": payload.get("description"),
                "owner": (payload.get("owner") or {}).get("name"),
                "tags": [
                    {"name": (t or {}).get("name"), "tagFQN": (t or {}).get("tagFQN")}
                    for t in (payload.get("tags") or [])
                ],
            }
        )

    edges: list[dict] = []
    # 层级边：payload.parent 引用 → hypernymOf（from=上位/父，与本项目边约定一致）
    for term in terms:
        parent_fqn = ((term.payload or {}).get("parent") or {}).get("fullyQualifiedName")
        if parent_fqn and parent_fqn in id_by_fqn and parent_fqn != term.fully_qualified_name:
            edges.append(
                {
                    "from": id_by_fqn[parent_fqn],
                    "to": term.id,
                    "relationType": "hypernymOf",
                    "label": "hypernymOf",
                }
            )
    # 关系边：termRelation（relationType 存 edge_json）
    if term_ids:
        relation_rows = (
            await session.execute(
                select(EntityRelationEdge).where(
                    EntityRelationEdge.relation == EDGE_RELATION,
                    EntityRelationEdge.from_id.in_(term_ids),
                    EntityRelationEdge.to_id.in_(term_ids),
                )
            )
        ).scalars().all()
        for edge in relation_rows:
            relation_type = (edge.edge_json or {}).get("relationType") or "relatedTo"
            edges.append(
                {
                    "from": edge.from_id,
                    "to": edge.to_id,
                    "relationType": relation_type,
                    "label": relation_type,
                }
            )

    # termId 聚焦：保留该术语与其相邻边/节点
    if term_id:
        touching = [e for e in edges if e["from"] == term_id or e["to"] == term_id]
        keep_ids = {term_id, *(e["from"] for e in touching), *(e["to"] for e in touching)}
        edges = touching
        nodes = [n for n in nodes if n["id"] in keep_ids]

    if not include_isolated:
        connected = {e["from"] for e in edges} | {e["to"] for e in edges}
        nodes = [n for n in nodes if n["id"] in connected]

    entity_type_counts: dict[str, int] = {}
    relation_counts: dict[str, int] = {}
    for node in nodes:
        entity_type_counts[node["type"]] = entity_type_counts.get(node["type"], 0) + 1
    for edge in edges:
        relation_counts[edge["relationType"]] = (
            relation_counts.get(edge["relationType"], 0) + 1
        )
    return {
        "nodes": nodes,
        "edges": edges,
        "totalNodes": len(nodes),
        "totalEdges": len(edges),
        "source": "database",
        "filterOptions": {
            "entityTypes": [
                {"id": key, "label": key, "count": count}
                for key, count in entity_type_counts.items()
            ],
            "relationshipTypes": [
                {"id": key, "label": key, "count": count}
                for key, count in relation_counts.items()
            ],
        },
    }


@router.get("/rdf/glossary/graph", response_class=ORJSONResponse)
async def rdf_glossary_graph(
    session: AsyncSession = Depends(get_db_session),
    glossaryId: str | None = Query(None),
    includeIsolated: bool = True,
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    termId: str | None = Query(None),
):
    return await _load_term_graph(
        session,
        glossary_id=glossaryId,
        term_id=termId,
        include_isolated=includeIsolated,
        limit=limit,
        offset=offset,
    )


@router.get("/rdf/graph/explore", response_class=ORJSONResponse)
async def rdf_graph_explore(
    session: AsyncSession = Depends(get_db_session),
    entityId: str | None = Query(None),
    entityType: str | None = Query(None),
    depth: int = Query(1, ge=1, le=5),
    entityTypes: str | None = Query(None),
    relationshipTypes: str | None = Query(None),
):
    """实体关系图：graph 子图投影（无种子时返回空图 + filterOptions）"""
    if not (entityId and entityType):
        return {"nodes": [], "edges": [], "totalNodes": 0, "totalEdges": 0, "source": "database"}
    result = await _run(
        lambda: graph_query_service.subgraph(session, entityId, depth=depth)
    )
    type_filter = {t.strip() for t in entityTypes.split(",") if t.strip()} if entityTypes else None
    rel_filter = {t.strip() for t in relationshipTypes.split(",") if t.strip()} if relationshipTypes else None

    nodes = [
        {
            "id": node["id"],
            "entityId": node["id"],
            "name": node["name"],
            "label": node["name"],
            "type": node["entityType"],
            "fullyQualifiedName": node["fullyQualifiedName"],
            "deleted": node.get("deleted"),
        }
        for node in result["nodes"]
        if type_filter is None or node["entityType"] in type_filter
    ]
    node_ids = {node["id"] for node in nodes}
    edges = [
        {
            "from": edge["fromId"],
            "to": edge["toId"],
            "relationType": edge["relation"],
            "label": edge["relation"],
        }
        for edge in result["edges"]
        if edge["fromId"] in node_ids
        and edge["toId"] in node_ids
        and (rel_filter is None or edge["relation"] in rel_filter)
    ]
    entity_type_counts: dict[str, int] = {}
    relation_counts: dict[str, int] = {}
    for node in nodes:
        entity_type_counts[node["type"]] = entity_type_counts.get(node["type"], 0) + 1
    for edge in edges:
        relation_counts[edge["relationType"]] = (
            relation_counts.get(edge["relationType"], 0) + 1
        )
    return {
        "nodes": nodes,
        "edges": edges,
        "totalNodes": len(nodes),
        "totalEdges": len(edges),
        "source": "database",
        "filterOptions": {
            "entityTypes": [
                {"id": key, "label": key, "count": count}
                for key, count in entity_type_counts.items()
            ],
            "relationshipTypes": [
                {"id": key, "label": key, "count": count}
                for key, count in relation_counts.items()
            ],
        },
    }


def _graph_to_turtle(graph: dict) -> str:
    """RdfGraphData → Turtle（谓词经注册表 rdfPredicate 对齐，未注册用 om:relatedTo）"""
    lines = [_TURTLE_PREFIXES]
    for node in graph.get("nodes", []):
        subject = f"om:{node.get('type', 'Entity')}/{node.get('name', node['id'])}"
        label = node.get("label") or node.get("name") or node["id"]
        lines.append(f'{subject} a om:{node.get("type", "Entity")} ;\n  rdfs:label "{label}" .')
        if node.get("description"):
            lines.append(f'{subject} dct:description "{node["description"]}" .')
    for edge in graph.get("edges", []):
        subject = f"om:Edge/{edge['from']}__{edge['to']}"
        lines.append(
            f'{subject} a om:Relationship ;\n  om:from "{edge["from"]}" ;\n'
            f'  om:to "{edge["to"]}" ;\n  om:relationType "{edge.get("relationType", "relatedTo")}" .'
        )
    return "\n".join(lines) + "\n"


def _graph_to_jsonld(graph: dict) -> dict:
    return {
        "@context": {
            "om": "http://open-metadata.org/ontology#",
            "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
        },
        "@graph": [
            {
                "@id": f"om:{node.get('type', 'Entity')}/{node.get('name', node['id'])}",
                "@type": f"om:{node.get('type', 'Entity')}",
                "rdfs:label": node.get("label") or node.get("name") or node["id"],
            }
            for node in graph.get("nodes", [])
        ],
    }


def _export_response(graph: dict, fmt: str | None) -> Response:
    normalized = (fmt or "turtle").lower()
    if normalized in {"ttl", "turtle"}:
        return PlainTextResponse(
            _graph_to_turtle(graph), media_type="text/turtle; charset=utf-8"
        )
    return ORJSONResponse(_graph_to_jsonld(graph), media_type="application/ld+json")


@router.get("/rdf/graph/explore/export")
async def rdf_graph_explore_export(
    session: AsyncSession = Depends(get_db_session),
    entityId: str | None = Query(None),
    entityType: str | None = Query(None),
    depth: int = Query(1, ge=1, le=5),
    format: str | None = Query(None),
    entityTypes: str | None = Query(None),
    relationshipTypes: str | None = Query(None),
):
    graph = await rdf_graph_explore(
        session,
        entityId=entityId,
        entityType=entityType,
        depth=depth,
        entityTypes=entityTypes,
        relationshipTypes=relationshipTypes,
    )
    return _export_response(graph, format)


@router.get("/rdf/glossary/{glossary_id}/export")
async def rdf_glossary_export(
    glossary_id: str,
    session: AsyncSession = Depends(get_db_session),
    format: str | None = Query(None),
):
    graph = await _load_term_graph(
        session, glossary_id=glossary_id, term_id=None, include_isolated=True,
        limit=2000, offset=0,
    )
    return _export_response(graph, format)
