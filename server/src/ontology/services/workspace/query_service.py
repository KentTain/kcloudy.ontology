"""工作区语义查询服务（T15，对齐 fork OntologySemanticQuery/Relationship/Explanation 三服务）

三个只读查询能力，全部作用于当前租户工作区图（GRAPH 强制限定）：
- 语义查询：受控文本检索（不接受原始 SPARQL），name/label/comment CONTAINS
  匹配；multiHop 时展开 UNION 链返回最多 maxHops 跳的关系路径行
- 关系路径：两个实体间广度优先搜索带方向路径，每条边标 asserted/inferred
  与 direction（forward/inverse），附路径摘要（fork 渲染律 -[pred]->）
- 证据链：实体相关语句拆分为断言三元组与推理三元组

推理分期（T21 落地为物化形态）：inference_service 将 owlrl 闭包差集整图
写入 `{workspaceGraph}-inferred`；本服务 inferredTriples 与路径推断边从
该图拉取（未物化恒空、边恒 asserted=true），路径搜索并入推断图独有边
时裁剪 rdf:type 谓词行（owlrl 类型推导噪音量大且对路径展示无价值）。
fork 的 inferenceLevel/reasonerProvider 请求参数不入契约——物化形态无
现场推理会话，运行推理经 POST /workspace/inference 显式触发。
"""

from collections import deque
from typing import Any


from ontology.common.exceptions import (
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.graph_naming import current_workspace_graph, shared_entry_graph
from ontology.services.workspace.model_service import (
    _PREFIXES,
    _display_reference,
    _escape,
    to_reference,
    workspace_graph,
)

_MAX_SEARCH_LIMIT = 50
_MAX_HOPS_LIMIT = 3
_MAX_PATH_LIMIT = 20
_MAX_EXPLORED_EDGES = 20000
_MAX_EXPLAIN_LIMIT = 200

_RELATION_LABEL_PREDICATES = "om:name, rdfs:label, rdfs:comment"

_RDF_TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"


def _inferred_graph(graph: str) -> str:
    from ontology.services.workspace.inference_service import INFERRED_SUFFIX

    return graph + INFERRED_SUFFIX


def _require_tenant_graph() -> str:
    return current_workspace_graph()


async def _resolve_query_graphs(include_shared: bool) -> list[str]:
    """查询图集合：includeShared=true 时并入租户可见共享条目图（sourceTenant 过滤，
    禁止裸 GRAPH ?g）"""
    graph = _require_tenant_graph()
    if not include_shared:
        return [graph]

    from framework.tenant.context import TenantContext

    from ontology.services.workspace.shared_library_service import ontology_shared_library_service

    tenant_id = TenantContext.get_tenant_id() or ""
    entry_ids = await ontology_shared_library_service.visible_entry_ids(tenant_id)
    return [graph, *(shared_entry_graph(entry_id) for entry_id in entry_ids)]


def _graph_open(graphs: list[str]) -> str:
    """WHERE 内 GRAPH 子句开口：单图保持旧形态，多图走 VALUES ?g 限定"""
    if len(graphs) == 1:
        return f"GRAPH <{graphs[0]}> {{\n"
    values = " ".join(f"<{graph}>" for graph in graphs)
    return f"VALUES ?g {{ {values} }}\n  GRAPH ?g {{\n"


def _bounded_int(raw: Any, fallback: int, minimum: int, maximum: int, name: str) -> int:
    if raw is None:
        return fallback
    try:
        value = int(raw)
    except (TypeError, ValueError) as error:
        raise EntityValidationError(f"{name} 必须为整数") from error
    if value < minimum or value > maximum:
        raise EntityValidationError(f"{name} 超出范围：必须在 {minimum} 到 {maximum} 之间")
    return value


def _resolve_entity_ref(value: Any, field: str) -> str:
    """实体引用入站（T14 to_reference 三级：http 直通 / om: 展开 / 裸 id 拼接）"""
    text = _escape(str(value or "").strip())
    if not text:
        raise EntityValidationError(f"{field} 不能为空：请填写实体 URI 或资源 id")
    return to_reference(text)


class OntologySemanticQueryService:
    """受控语义查询（文本检索 + 可选多跳路径行）"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    async def query(
        self,
        text: str,
        entity_type: str | None = None,
        limit: int = 10,
        multi_hop: bool = False,
        max_hops: int = 2,
        include_shared: bool = False,
    ) -> dict[str, Any]:
        if not text or not text.strip():
            raise EntityValidationError("查询内容不能为空：请输入要查找的实体名称或描述关键词")
        limit = _bounded_int(limit, 10, 1, _MAX_SEARCH_LIMIT, "limit")
        max_hops = _bounded_int(max_hops, 2, 1, _MAX_HOPS_LIMIT, "maxHops")
        graphs = await _resolve_query_graphs(include_shared)
        sparql = (
            self._multi_hop_sparql(graphs, text, entity_type, limit, max_hops)
            if multi_hop
            else self._single_hop_sparql(graphs, text, entity_type, limit)
        )
        data = await self._fuseki().query(sparql)
        rows = list(data.get("results", {}).get("bindings", []))
        flattened = [self._flatten_row(row, multi_hop) for row in rows]
        result: dict[str, Any] = {
            "query": text,
            "entityType": entity_type,
            "results": flattened,
            "returnedCount": len(flattened),
            "multiHop": multi_hop,
            "includeShared": include_shared,
        }
        if multi_hop:
            result["maxHops"] = max_hops
        return result

    def _flatten_row(self, row: dict[str, Any], multi_hop: bool) -> dict[str, Any]:
        """bindings 原始行 → 平字段（资源 URI 剥前缀，类型取短名）"""
        if not multi_hop:
            return {
                "entity": self._node_ref(row.get("entity")),
                "entityType": self._type_short(row.get("entityType")),
                "name": self._node_ref(row.get("name")),
                "description": self._node_ref(row.get("description")),
            }
        hop_count = int(row["hopCount"]["value"])
        edges = [
            {
                "predicate": _short_name(row[f"p{step}"]["value"]),
                "node": self._node_ref(row.get(f"node{step}")),
            }
            for step in range(1, hop_count + 1)
        ]
        return {
            "start": self._node_ref(row.get("start")),
            "startType": self._type_short(row.get("entityType")),
            "end": self._node_ref(row.get("end")),
            "hopCount": hop_count,
            "edges": edges,
        }

    @staticmethod
    def _node_ref(node: dict[str, Any] | None) -> str | None:
        if node is None:
            return None
        if node.get("type") == "uri":
            return _display_reference(node["value"])
        return node["value"]

    @staticmethod
    def _type_short(node: dict[str, Any] | None) -> str | None:
        if node is None:
            return None
        return _short_name(node["value"])

    def _single_hop_sparql(
        self, graphs: list[str], text: str, entity_type: str | None, limit: int
    ) -> str:
        escaped = _escape(text)
        type_filter = self._type_filter(entity_type)
        return (
            f"{_PREFIXES}"
            "SELECT DISTINCT ?entity ?entityType ?name ?description\n"
            "WHERE {\n"
            f"  {_graph_open(graphs)}"
            "    ?entity rdf:type ?entityType .\n"
            "    OPTIONAL { ?entity om:name ?localName }\n"
            "    OPTIONAL { ?entity rdfs:label ?label }\n"
            "    OPTIONAL { ?entity rdfs:comment ?commentValue }\n"
            '    BIND(COALESCE(?localName, ?label, "") AS ?name)\n'
            '    BIND(COALESCE(?commentValue, "") AS ?description)\n'
            f"{type_filter}"
            '    FILTER(CONTAINS(LCASE(STR(?name)), LCASE("' + escaped + '"))\n'
            '        || CONTAINS(LCASE(STR(?label)), LCASE("' + escaped + '"))\n'
            '        || CONTAINS(LCASE(STR(?description)), LCASE("' + escaped + '")))\n'
            "  }\n"
            "}\n"
            f"ORDER BY ?name\nLIMIT {limit}"
        )

    def _multi_hop_sparql(
        self, graphs: list[str], text: str, entity_type: str | None, limit: int, max_hops: int
    ) -> str:
        escaped = _escape(text)
        type_filter = self._type_filter(entity_type)
        select_vars = "".join(f" ?p{hop} ?node{hop}" for hop in range(1, max_hops + 1))
        branches: list[str] = []
        for hop in range(1, max_hops + 1):
            steps: list[str] = []
            for step in range(1, hop + 1):
                anchor = "?start" if step == 1 else f"?node{step - 1}"
                steps.append(
                    f"{anchor} ?p{step} ?node{step} .\n"
                    f"        FILTER(?p{step} != rdf:type)\n"
                )
                if step < hop:
                    steps.append(f"        FILTER(isIRI(?node{step}))\n")
            branches.append(
                "    {\n"
                f"      {_graph_open(graphs)}"
                "        ?start ?startLabelPredicate ?startLabel .\n"
                f"        FILTER(?startLabelPredicate IN ({_RELATION_LABEL_PREDICATES}))\n"
                f'        FILTER(CONTAINS(LCASE(STR(?startLabel)), LCASE("{escaped}")))\n'
                "        ?start rdf:type ?entityType .\n"
                f"{type_filter}"
                + "".join(steps)
                + f"        BIND(?node{hop} AS ?end)\n"
                f"        BIND({hop} AS ?hopCount)\n"
                "      }\n"
                "    }"
            )
        return (
            f"{_PREFIXES}"
            "SELECT DISTINCT ?start ?entityType ?end ?hopCount"
            f"{select_vars}\n"
            "WHERE {\n"
            + "\n    UNION\n".join(branches)
            + "\n}\n"
            f"LIMIT {limit}"
        )

    def _type_filter(self, entity_type: str | None) -> str:
        if not entity_type or not entity_type.strip():
            return ""
        pattern = _escape(entity_type.strip())
        return f'    FILTER(regex(str(?entityType), "{pattern}$", "i"))\n'


class OntologyRelationshipService:
    """两实体间带证据关系路径（BFS 双向，边标 asserted/direction）"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    async def explain_relationship(
        self, from_ref: str, to_ref: str, max_hops: int = 2, limit: int = 5,
        include_shared: bool = False,
    ) -> dict[str, Any]:
        max_hops = _bounded_int(max_hops, 2, 1, _MAX_HOPS_LIMIT, "maxHops")
        limit = _bounded_int(limit, 5, 1, _MAX_PATH_LIMIT, "limit")
        source = _resolve_entity_ref(from_ref, "起点实体")
        target = _resolve_entity_ref(to_ref, "终点实体")
        if source == target:
            raise EntityValidationError("起点与终点须为不同实体")
        edges, inferred_only = await self._load_edges(include_shared)
        paths = self._search(edges, inferred_only, source, target, max_hops, limit)
        return {
            "from": _display_reference(source),
            "to": _display_reference(target),
            "maxHops": max_hops,
            "includeShared": include_shared,
            "paths": paths,
            "pathCount": len(paths),
        }

    async def _load_edges(
        self, include_shared: bool = False
    ) -> tuple[list[tuple[str, str, str]], set[tuple[str, str, str]]]:
        """整图拉资源间边（字面量宾语跳过）；规模保护同 fork MAX_EXPLORED_EDGES。
        同时拉推断图独有边（T21 物化推理产物，未物化恒空）供 asserted 判定；
        推断仍只读工作区推断图，不跨图现场推理"""
        graphs = await _resolve_query_graphs(include_shared)
        data = await self._fuseki().query(
            f"{_PREFIXES}"
            "SELECT DISTINCT ?s ?p ?o\n"
            "WHERE {\n"
            f"  {_graph_open(graphs)}"
            "    ?s ?p ?o . FILTER(isIRI(?s) && isIRI(?o))\n"
            "  }\n"
            "}\n"
            f"LIMIT {_MAX_EXPLORED_EDGES + 1}"
        )
        rows = list(data.get("results", {}).get("bindings", []))
        if len(rows) > _MAX_EXPLORED_EDGES:
            raise EntityValidationError(
                f"图集合边数超出路径搜索上限（{_MAX_EXPLORED_EDGES}），请缩小范围"
            )
        edges = list(dict.fromkeys(
            (row["s"]["value"], row["p"]["value"], row["o"]["value"]) for row in rows
        ))
        inferred_data = await self._fuseki().query(
            f"{_PREFIXES}"
            "SELECT ?s ?p ?o\n"
            "WHERE {\n"
            f"  GRAPH <{_inferred_graph(graphs[0])}> {{ ?s ?p ?o . FILTER(isIRI(?s) && isIRI(?o)) }}\n"
            "}\n"
            f"LIMIT {_MAX_EXPLORED_EDGES + 1}"
        )
        inferred_rows = list(inferred_data.get("results", {}).get("bindings", []))
        if len(inferred_rows) > _MAX_EXPLORED_EDGES:
            raise EntityValidationError(
                f"推断图边数超出路径搜索上限（{_MAX_EXPLORED_EDGES}），请重新运行推理"
            )
        inferred_only = {
            (row["s"]["value"], row["p"]["value"], row["o"]["value"])
            for row in inferred_rows
        } - set(edges)
        return edges, inferred_only

    def _search(
        self,
        edges: list[tuple[str, str, str]],
        inferred_only: set[tuple[str, str, str]],
        source: str,
        target: str,
        max_hops: int,
        limit: int,
    ) -> list[dict[str, Any]]:
        # 推断独有边并入搜索时裁剪 rdf:type 行（owlrl 类型推导噪音量大）
        search_edges = [*edges, *(e for e in inferred_only if e[1] != _RDF_TYPE)]
        adjacency: dict[str, list[tuple[str, str, str]]] = {}
        for subject, predicate, obj in search_edges:
            adjacency.setdefault(subject, []).append((subject, predicate, obj))
            adjacency.setdefault(obj, []).append((subject, predicate, obj))
        paths: list[dict[str, Any]] = []
        # 队列元素：(当前节点, 已走边, 路径内 visited 防环)；visited 逐路径独立——
        # 与 fork 同律，不同路径允许共享中间节点
        frontier: deque[tuple[str, list[tuple[str, str, str, str]], set[str]]] = deque()
        frontier.append((source, [], {source}))
        explored = 0
        while frontier and len(paths) < limit and explored < _MAX_EXPLORED_EDGES:
            current, walked, visited = frontier.popleft()
            if current == target and walked:
                paths.append(self._report(walked, inferred_only))
                continue
            if len(walked) >= max_hops:
                continue
            for subject, predicate, obj in adjacency.get(current, ()):
                explored += 1
                if subject == current:
                    direction, far = "forward", obj
                else:
                    direction, far = "inverse", subject
                if far in visited:
                    continue
                frontier.append((far, [*walked, (subject, predicate, obj, direction)], {*visited, far}))
        return paths

    def _report(
        self,
        walked: list[tuple[str, str, str, str]],
        inferred_only: set[tuple[str, str, str]],
    ) -> dict[str, Any]:
        edges: list[dict[str, Any]] = []
        summary_parts: list[str] = []
        for subject, predicate, obj, direction in walked:
            edge: dict[str, Any] = {
                "subject": _display_reference(subject),
                "predicate": predicate,
                "object": _display_reference(obj),
                "direction": direction,
                # 仅推断图独有的边标 inferred，断言图内皆 asserted
                "asserted": (subject, predicate, obj) not in inferred_only,
            }
            edges.append(edge)
            marker = _short_name(predicate)
            summary_parts.append(
                f"-[{marker}]->" if direction == "forward" else f"<-[{marker}]-"
            )
        return {"hops": len(walked), "summary": " ".join(summary_parts), "edges": edges}


class OntologyExplanationService:
    """实体证据链（断言/推理三元组分组）"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    async def explain(self, entity_ref: str, limit: int = 20, include_shared: bool = False) -> dict[str, Any]:
        limit = _bounded_int(limit, 20, 1, _MAX_EXPLAIN_LIMIT, "limit")
        entity = _resolve_entity_ref(entity_ref, "实体")
        graphs = await _resolve_query_graphs(include_shared)
        fuseki = self._fuseki()

        subject_rows = await fuseki.query(
            f"{_PREFIXES}"
            "SELECT DISTINCT ?p ?o WHERE {\n"
            f"  {_graph_open(graphs)}"
            f"    <{entity}> ?p ?o .\n"
            "  }\n"
            "}"
        )
        object_rows = await fuseki.query(
            f"{_PREFIXES}"
            "SELECT DISTINCT ?s ?p WHERE {\n"
            f"  {_graph_open(graphs)}"
            f"    ?s ?p <{entity}> .\n"
            "  }\n"
            "}"
        )
        asserted = _entity_triples(entity, subject_rows, object_rows)
        if not asserted:
            raise EntityNotFoundError(f"实体在图集合中无语句: {_display_reference(entity)}")
        # 推断三元组从物化推断图拉取（T21；未物化恒空；仍只读工作区推断图）
        inferred_subject_rows = await fuseki.query(
            f"{_PREFIXES}"
            "SELECT ?p ?o WHERE {\n"
            f"  GRAPH <{_inferred_graph(graphs[0])}> {{ <{entity}> ?p ?o }}\n"
            "}"
        )
        inferred_object_rows = await fuseki.query(
            f"{_PREFIXES}"
            "SELECT ?s ?p WHERE {\n"
            f"  GRAPH <{_inferred_graph(graphs[0])}> {{ ?s ?p <{entity}> }}\n"
            "}"
        )
        inferred = _entity_triples(entity, inferred_subject_rows, inferred_object_rows)
        return {
            "entity": _display_reference(entity),
            "includeShared": include_shared,
            "assertedTriples": asserted[:limit],
            "inferredTriples": inferred[:limit],
            "assertedCount": len(asserted),
            "inferredCount": len(inferred),
            "truncated": len(asserted) > limit or len(inferred) > limit,
        }


def _entity_triples(
    entity: str, subject_rows: dict[str, Any], object_rows: dict[str, Any]
) -> list[dict[str, str]]:
    """实体两向查询行 → 三元组列表（主图与推断图共用；跨图去重）"""
    triples: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    def _push(triple: dict[str, str]) -> None:
        key = (triple["subject"], triple["predicate"], triple["object"])
        if key not in seen:
            seen.add(key)
            triples.append(triple)

    for row in subject_rows.get("results", {}).get("bindings", []):
        _push(
            {
                "subject": _display_reference(entity),
                "predicate": row["p"]["value"],
                "object": _node_value(row["o"]),
            }
        )
    for row in object_rows.get("results", {}).get("bindings", []):
        _push(
            {
                "subject": _display_reference(row["s"]["value"]),
                "predicate": row["p"]["value"],
                "object": _display_reference(entity),
            }
        )
    return triples


def _node_value(node: dict[str, Any]) -> str:
    """宾语节点出站：资源 URI 剥前缀，字面量取值"""
    if node.get("type") == "uri":
        return _display_reference(node["value"])
    return node["value"]


def _short_name(uri: str) -> str:
    split = max(uri.rfind("#"), uri.rfind("/"))
    return uri[split + 1 :] if split >= 0 else uri


ontology_semantic_query_service = OntologySemanticQueryService()
ontology_relationship_service = OntologyRelationshipService()
ontology_explanation_service = OntologyExplanationService()
