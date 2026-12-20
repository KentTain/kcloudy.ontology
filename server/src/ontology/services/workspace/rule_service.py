"""工作区推理规则服务（T16，对齐 fork OntologyRuleService 契约）

规则资源直写 Fuseki 工作区图（与 T14 建模同族）：rdf:type om:InferenceRule +
om:workspaceKind "RULE" + om:workspaceId/name/language/content/status/version/
updatedAt (+om:description)。language ∈ {SPARQL, JENARULE, SWRL}，status ∈
{DRAFT, ACTIVE}，execute 门控 ACTIVE。

执行面引擎适配（fork 为进程内 Jena 模型，本项目为 Fuseki HTTP，差异点）：
- SPARQL(CONSTRUCT) 规则全量可执行：注入 FROM 子句把查询数据集钉在当前租户
  工作区图（unionDefaultGraph 下裸 CONSTRUCT 会跨租户串数据，故自带 FROM/
  CONSTRUCT WHERE 简写的规则在保存时即拒绝）；派生 Turtle 原文透传 INSERT DATA
  进临时差集图，服务端 FILTER NOT EXISTS 求新增——零 Python 端 RDF 解析
- JENARULE/SWRL 规则可保存查看（fork「定义态管理」语义的扩展），执行需 Jena
  进程内规则引擎，dry-run/execute 降级 400；RDFS/OWL 语义推理由 T21
  inference_service（owlrl）承担，本服务仅管理规则定义态
"""

import re
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.graph_naming import current_workspace_graph
from ontology.services.workspace.model_service import (
    RESOURCE_BASE,
    _escape,
    _require_text,
    _validate_id,
    workspace_graph,
)

RULE_LANGUAGES = ("SPARQL", "JENARULE", "SWRL")
RULE_STATUSES = ("DRAFT", "ACTIVE")
DEFAULT_MAX_APPLIED_TRIPLES = 5000
MAX_APPLIED_TRIPLES_LIMIT = 50000
EXECUTE_SAMPLE_LIMIT = 20
DEFAULT_DRY_RUN_LIMIT = 20

_RULE_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    "PREFIX om: <https://kcloudy.ai/ontology/>\n"
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
)

_FROM_RE = re.compile(r"\bFROM\b", re.I)
_CONSTRUCT_RE = re.compile(r"\bCONSTRUCT\b", re.I)
_CONSTRUCT_SHORTHAND_RE = re.compile(r"\bCONSTRUCT\s+WHERE\b", re.I)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _bounded_int(value: Any, default: int, minimum: int, maximum: int, field: str) -> int:
    if value is None:
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise EntityValidationError(f"{field} 必须为整数") from None
    if number < minimum or number > maximum:
        raise EntityValidationError(f"{field} 须在 {minimum}-{maximum} 之间")
    return number


def _match_template_end(text: str, open_idx: int) -> int:
    """跳过字符串/注释/IRI 的花括号配对（CONSTRUCT 模板不嵌套 {}，深度归零即模板尾）"""
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "#":
            newline = text.find("\n", i)
            if newline < 0:
                return -1
            i = newline + 1
        elif ch in "\"'":
            if text.startswith(ch * 3, i):
                i += 3
                while i < n:
                    if text[i] == "\\":
                        i += 2
                    elif text.startswith(ch * 3, i):
                        i += 3
                        break
                    else:
                        i += 1
            else:
                i += 1
                while i < n:
                    if text[i] == "\\":
                        i += 2
                    elif text[i] == ch:
                        i += 1
                        break
                    else:
                        i += 1
        elif ch == "<":
            close = text.find(">", i + 1)
            i = close + 1 if close >= 0 else n
        else:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i
            i += 1
    return -1


def _check_sparql_shape(content: str) -> None:
    if _FROM_RE.search(content):
        raise EntityValidationError("SPARQL 规则不支持 FROM 子句：查询数据集由系统钉定为当前工作区图")
    if _CONSTRUCT_SHORTHAND_RE.search(content):
        raise EntityValidationError("SPARQL 规则须写全 CONSTRUCT 模板（不支持 CONSTRUCT WHERE 简写）")
    if not _CONSTRUCT_RE.search(content):
        raise EntityValidationError("SPARQL 规则必须是 CONSTRUCT 查询")


def _strip_prefix_only_turtle(raw: str) -> str:
    """剥离仅含 PREFIX/@prefix/@base 声明、注释与空行的 Turtle 序列化——零派生时
    返回空串，防止 INSERT DATA 收到无三元组正文被 Fuseki 以 400 拒绝
    （Fuseki text/turtle 空结果输出 SPARQL 风格大写 PREFIX 声明，两种形态都要剥）"""
    lines = []
    for line in raw.splitlines():
        stripped = line.strip()
        upper = stripped.upper()
        if (
            not stripped
            or stripped.startswith("#")
            or upper.startswith("@PREFIX")
            or upper.startswith("@BASE")
            or upper.startswith("PREFIX ")
            or upper.startswith("BASE ")
        ):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _inject_from(content: str, graph: str) -> str:
    """在 CONSTRUCT 模板后注入 FROM（数据集隔离，替代 fork 的进程内单模型）"""
    construct_at = _CONSTRUCT_RE.search(content).start()
    open_at = content.find("{", construct_at)
    if open_at < 0:
        raise EntityValidationError("SPARQL 规则缺少 CONSTRUCT 模板")
    end = _match_template_end(content, open_at)
    if end < 0:
        raise EntityValidationError("SPARQL 规则 CONSTRUCT 模板花括号不匹配")
    return f"{content[: end + 1]}\nFROM <{graph}>{content[end + 1 :]}"


def _normalize(data: dict[str, Any]) -> dict[str, Any]:
    language = str(data.get("language") or "SPARQL").strip().upper()
    if language not in RULE_LANGUAGES:
        raise EntityValidationError(f"language 须为 {'/'.join(RULE_LANGUAGES)}")
    status = str(data.get("status") or "DRAFT").strip().upper()
    if status not in RULE_STATUSES:
        raise EntityValidationError("status 须为 DRAFT 或 ACTIVE")
    content = _require_text(data.get("content"), "content")
    if language == "SPARQL":
        _check_sparql_shape(content)
    return {
        "name": _require_text(data.get("name"), "name"),
        "language": language,
        "status": status,
        "content": content,
        "description": (data.get("description") or "").strip() or None,
    }


def _rule_triples(resource_uri: str, item: dict[str, Any]) -> str:
    lines = [
        "rdf:type om:InferenceRule",
        'om:workspaceKind "RULE"',
        f'om:workspaceId "{_escape(item["id"])}"',
        f'om:name "{_escape(item["name"])}"',
        f'om:language "{item["language"]}"',
        f'om:status "{item["status"]}"',
        f'om:content "{_escape(item["content"])}"',
        f"om:version {int(item['version'])}",
        f'om:updatedAt "{item["updatedAt"]}"^^xsd:dateTime',
    ]
    if item.get("description"):
        lines.append(f'om:description "{_escape(item["description"])}"')
    return f"<{resource_uri}> " + " ;\n".join(lines) + " ."


class OntologyRuleService:
    """推理规则服务（规则 CRUD + dry-run/execute on 工作区图）"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    def _graph(self) -> str:
        return current_workspace_graph()

    async def _query_rows(self, sparql: str) -> list[dict[str, Any]]:
        data = await self._fuseki().query(sparql)
        return list(data.get("results", {}).get("bindings", []))

    # ---------- CRUD ----------

    async def list_rules(self, search: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        limit = _bounded_int(limit, 100, 1, 200, "limit")
        rows = await self._query_rows(self._list_sparql(self._graph(), search=search, limit=limit))
        return [self._row_to_rule(row) for row in rows]

    async def get_rule(self, rule_id: str) -> dict[str, Any]:
        _validate_id(rule_id)
        graph = self._graph()
        rows = await self._query_rows(self._list_sparql(graph, entity_id=rule_id))
        if not rows:
            raise EntityNotFoundError(f"规则不存在: {rule_id}")
        rule = self._row_to_rule(rows[0])
        content_rows = await self._query_rows(
            f"{_RULE_PREFIXES}"
            f"SELECT ?content WHERE {{ GRAPH <{graph}> {{ <{RESOURCE_BASE}{rule_id}> om:content ?content }} }}"
        )
        if not content_rows:
            raise EntityNotFoundError(f"规则内容缺失: {rule_id}")
        rule["content"] = content_rows[0]["content"]["value"]
        return rule

    async def create_rule(self, data: dict[str, Any]) -> dict[str, Any]:
        item = _normalize(data)
        item["id"] = str(uuid.uuid4())
        item["version"] = 1
        item["updatedAt"] = _now()
        graph = self._graph()
        await self._fuseki().update(
            f"{_RULE_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n"
            f"{_rule_triples(RESOURCE_BASE + item['id'], item)}\n}} }}"
        )
        return item

    async def update_rule(self, rule_id: str, data: dict[str, Any]) -> dict[str, Any]:
        _validate_id(rule_id)
        current = await self.get_rule(rule_id)
        expected = data.get("expectedVersion")
        if expected is None or int(expected) != current["version"]:
            raise EntityConflictError(
                f"版本冲突：当前 v{current['version']}，请求基于 v{expected}"
            )
        item = _normalize(data)
        item["id"] = rule_id
        item["version"] = current["version"] + 1
        item["updatedAt"] = _now()
        resource_uri = RESOURCE_BASE + rule_id
        graph = self._graph()
        fuseki = self._fuseki()
        await fuseki.update(
            f"{_RULE_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )
        await fuseki.update(
            f"{_RULE_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{_rule_triples(resource_uri, item)}\n}} }}"
        )
        return item

    async def delete_rule(self, rule_id: str) -> None:
        _validate_id(rule_id)
        await self.get_rule(rule_id)
        graph = self._graph()
        await self._fuseki().update(
            f"{_RULE_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{RESOURCE_BASE}{rule_id}> ?p ?o }} }}"
        )

    # ---------- dry-run / execute ----------

    async def dry_run(self, rule_id: str, limit: int | None = None) -> dict[str, Any]:
        _validate_id(rule_id)
        rule = await self.get_rule(rule_id)
        self._require_executable(rule)
        limit = _bounded_int(limit, DEFAULT_DRY_RUN_LIMIT, 1, 200, "limit")
        graph = self._graph()
        tmp = f"{graph}-rule-diff-{uuid.uuid4().hex[:8]}"
        inserted = False
        try:
            derived = await self._derive_turtle(graph, rule["content"])
            if derived.strip():
                await self._fuseki().update(
                    f"INSERT DATA {{ GRAPH <{tmp}> {{\n{derived}\n}} }}"
                )
                inserted = True
            total = await self._count_new(graph, tmp) if inserted else 0
            rows = (
                await self._query_rows(self._sample_sparql(graph, tmp, limit + 1))
                if inserted
                else []
            )
        finally:
            await self._cleanup_graph(tmp)
        return {
            "status": "COMPLETED",
            "dryRun": True,
            "inferredTripleCount": total,
            "truncated": total > limit,
            "triples": [self._row_to_triple(row) for row in rows[:limit]],
        }

    async def execute_rule(self, rule_id: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        _validate_id(rule_id)
        rule = await self.get_rule(rule_id)
        self._require_executable(rule)
        if rule["status"] != "ACTIVE":
            raise EntityValidationError("规则须为 ACTIVE 才可执行（当前 DRAFT，请先激活）")
        max_applied = _bounded_int(
            (data or {}).get("maxAppliedTriples"),
            DEFAULT_MAX_APPLIED_TRIPLES,
            1,
            MAX_APPLIED_TRIPLES_LIMIT,
            "maxAppliedTriples",
        )
        graph = self._graph()
        tmp = f"{graph}-rule-diff-{uuid.uuid4().hex[:8]}"
        inserted = False
        try:
            derived = await self._derive_turtle(graph, rule["content"])
            if derived.strip():
                await self._fuseki().update(
                    f"INSERT DATA {{ GRAPH <{tmp}> {{\n{derived}\n}} }}"
                )
                inserted = True
            total = await self._count_new(graph, tmp) if inserted else 0
            if total > max_applied:
                raise EntityValidationError(
                    f"推理新增 {total} 条超过 maxAppliedTriples={max_applied}"
                    f"（上限 {MAX_APPLIED_TRIPLES_LIMIT}，可调高后重试）"
                )
            if total:
                await self._fuseki().update(
                    f"WITH <{graph}> INSERT {{ ?s ?p ?o }} WHERE {{\n"
                    f"  GRAPH <{tmp}> {{ ?s ?p ?o .\n"
                    f"    FILTER NOT EXISTS {{ GRAPH <{graph}> {{ ?s ?p ?o }} }} }}\n"
                    "}"
                )
            base_rows = await self._query_rows(
                f"SELECT (COUNT(*) AS ?total) WHERE {{ GRAPH <{graph}> {{ ?s ?p ?o }} }}"
            )
            rows = (
                await self._query_rows(self._sample_sparql(graph, tmp, EXECUTE_SAMPLE_LIMIT + 1))
                if total
                else []
            )
        finally:
            await self._cleanup_graph(tmp)
        return {
            "status": "APPLIED",
            "appliedTripleCount": total,
            "baseTripleCount": int(base_rows[0]["total"]["value"]) if base_rows else 0,
            "maxAppliedTriples": max_applied,
            "triples": [self._row_to_triple(row) for row in rows[:EXECUTE_SAMPLE_LIMIT]],
            "executedAt": _now(),
        }

    # ---------- 内部 ----------

    def _require_executable(self, rule: dict[str, Any]) -> None:
        if rule["language"] != "SPARQL":
            raise EntityValidationError(
                f"{rule['language']} 规则需 Jena 进程内规则引擎，当前部署仅支持 SPARQL 规则执行"
                "（规则定义可正常保存与查看；RDFS/OWL 推理规划于后续版本）"
            )

    async def _derive_turtle(self, graph: str, content: str) -> str:
        _check_sparql_shape(content)
        sparql = _inject_from(content, graph)
        try:
            raw = await self._fuseki().query_raw(sparql, "text/turtle")
        except httpx.HTTPStatusError as error:
            detail = (error.response.text or "").strip()[:300]
            raise EntityValidationError(
                f"规则 SPARQL 执行失败（Fuseki 返回 {error.response.status_code}）：{detail}"
            ) from error
        return _strip_prefix_only_turtle(raw)

    async def _count_new(self, graph: str, tmp: str) -> int:
        rows = await self._query_rows(
            f"SELECT (COUNT(*) AS ?total) WHERE {{\n"
            f"  GRAPH <{tmp}> {{ ?s ?p ?o .\n"
            f"    FILTER NOT EXISTS {{ GRAPH <{graph}> {{ ?s ?p ?o }} }} }}\n"
            "}"
        )
        return int(rows[0]["total"]["value"]) if rows else 0

    def _sample_sparql(self, graph: str, tmp: str, limit: int) -> str:
        return (
            f"SELECT ?s ?p ?o WHERE {{\n"
            f"  GRAPH <{tmp}> {{ ?s ?p ?o .\n"
            f"    FILTER NOT EXISTS {{ GRAPH <{graph}> {{ ?s ?p ?o }} }} }}\n"
            "}\n"
            f"LIMIT {int(limit)}"
        )

    def _row_to_triple(self, row: dict[str, Any]) -> dict[str, str]:
        def display(term: dict[str, Any]) -> str:
            value = term["value"]
            if value.startswith(RESOURCE_BASE):
                return value[len(RESOURCE_BASE) :]
            return value

        return {
            "subject": display(row["s"]),
            "predicate": display(row["p"]),
            "object": display(row["o"]),
        }

    async def _cleanup_graph(self, graph_uri: str) -> None:
        try:
            await self._fuseki().delete_graph(graph_uri)
        except Exception:  # noqa: BLE001 - 清理尽力而为，残留临时图无害
            pass

    def _list_sparql(
        self,
        graph: str,
        search: str | None = None,
        limit: int = 100,
        entity_id: str | None = None,
    ) -> str:
        filters = ""
        if search:
            filters += f'\n    FILTER(CONTAINS(LCASE(STR(?name)), "{_escape(search.lower())}"))'
        if entity_id is not None:
            filters += f'\n    FILTER(?id = "{_escape(entity_id)}")'
        return (
            f"{_RULE_PREFIXES}"
            "SELECT ?res ?id ?name ?language ?status ?version ?updatedAt ?description\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            "    ?res rdf:type om:InferenceRule ;\n"
            '         om:workspaceKind "RULE" ;\n'
            "         om:workspaceId ?id ;\n"
            "         om:name ?name ;\n"
            "         om:language ?language ;\n"
            "         om:status ?status ;\n"
            "         om:version ?version ;\n"
            "         om:updatedAt ?updatedAt .\n"
            "    OPTIONAL { ?res om:description ?description }"
            f"{filters}\n"
            "  }\n"
            "}\n"
            "ORDER BY DESC(?updatedAt)\n"
            f"LIMIT {int(limit)}"
        )

    def _row_to_rule(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"]["value"],
            "uri": row["res"]["value"],
            "name": row["name"]["value"],
            "language": row["language"]["value"],
            "status": row["status"]["value"],
            "version": int(row["version"]["value"]),
            "updatedAt": row["updatedAt"]["value"],
            "description": row["description"]["value"] if row.get("description") else None,
        }


ontology_rule_service = OntologyRuleService()
