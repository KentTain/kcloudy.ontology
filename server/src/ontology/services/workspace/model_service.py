"""工作区 TBox 建模服务（T14，对齐 fork OntologyModelService）

OWL 类/属性 CRUD 直写 Fuseki 工作区图（③ 层）。数据模型对齐 fork：
- 类：rdf:type owl:Class + om:workspaceKind "CLASS" + om:workspaceId/name/version
  + rdfs:label/comment + rdfs:subClassOf（多父）
- 属性：rdf:type owl:DatatypeProperty|owl:ObjectProperty（按 propertyType）
  + om:propertyType + rdfs:domain/range（多值）
- 资源 URI https://kcloudy.ai/ontology/resource/{uuid}；om: 前缀缩写指向同命名空间
- 乐观版本：expectedVersion 不匹配抛 EntityConflictError（409）

图按租户+应用隔离（D3：application_id 恒 "default" 不出 API）；全部查询
GRAPH 限定，防 union 默认图跨租户串数据。Jena 6.2 在 updateTimeout 激活时
单 UPDATE 多 WHERE 操作有缺陷——更新/删除拆多次请求（见 docker/rdf-store/config.ttl）。
"""

import json
import re
import uuid
from typing import Any


from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client

OM_NAMESPACE = "https://kcloudy.ai/ontology/"
RESOURCE_BASE = OM_NAMESPACE + "resource/"
# 图派生收敛至 graph_naming（批 A2）；此处 re-export 保持既有 import 面兼容
from ontology.services.workspace.graph_naming import current_workspace_graph
from ontology.services.workspace.graph_naming import (  # noqa: E402
    DEFAULT_APPLICATION as DEFAULT_APPLICATION_ID,
    GRAPH_BASE,
    workspace_graph,
)

_PROPERTY_TYPES = ("DATATYPE", "OBJECT")
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)

_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
    "PREFIX owl: <http://www.w3.org/2002/07/owl#>\n"
    f"PREFIX om: <{OM_NAMESPACE}>\n"
)


def to_reference(value: str) -> str:
    """入站引用解析（fork reference() 三级）：http(s) 直通 / om: 展开 / 否则视为资源 id"""
    if value.startswith(("http://", "https://")):
        return value
    if value.startswith("om:"):
        return OM_NAMESPACE + value[3:]
    return RESOURCE_BASE + value


def _display_reference(uri: str) -> str:
    """出站还原：本模块资源 URI 剥前缀回 id，外部 URI 原样"""
    if uri.startswith(RESOURCE_BASE):
        return uri[len(RESOURCE_BASE) :]
    return uri


def _escape(text: str) -> str:
    """SPARQL 字符串字面量转义（防注入；换行等控制字符按 ECHAR 转义，
    裸换行在 SPARQL 字面量中非法）"""
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def _require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EntityValidationError(f"{field} 不能为空")
    return value.strip()


def _validate_id(entity_id: str) -> None:
    if not _UUID_RE.match(entity_id or ""):
        raise EntityValidationError("id 必须为 36 位 UUID")


def _class_triples(resource_uri: str, item: dict[str, Any]) -> str:
    lines = [
        "rdf:type owl:Class",
        'om:workspaceKind "CLASS"',
        f'om:workspaceId "{_escape(item["id"])}"',
        f'om:name "{_escape(item["name"])}"',
        f'rdfs:label "{_escape(item["label"])}"',
        f"om:version {int(item['version'])}",
    ]
    if item.get("comment"):
        lines.append(f'rdfs:comment "{_escape(item["comment"])}"')
    for parent in item.get("parentClass") or ():
        lines.append(f"rdfs:subClassOf <{to_reference(str(parent))}>")
    lines.extend(_glossary_term_lines(item))
    return f"<{resource_uri}> " + " ;\n".join(lines) + " ."


def _property_triples(resource_uri: str, item: dict[str, Any]) -> str:
    ptype = item["propertyType"]
    rdf_type = "owl:DatatypeProperty" if ptype == "DATATYPE" else "owl:ObjectProperty"
    lines = [
        f"rdf:type {rdf_type}",
        'om:workspaceKind "PROPERTY"',
        f'om:workspaceId "{_escape(item["id"])}"',
        f'om:name "{_escape(item["name"])}"',
        f'rdfs:label "{_escape(item["label"])}"',
        f"om:version {int(item['version'])}",
        f'om:propertyType "{ptype}"',
    ]
    if item.get("comment"):
        lines.append(f'rdfs:comment "{_escape(item["comment"])}"')
    for domain in item.get("domain") or ():
        lines.append(f"rdfs:domain <{to_reference(str(domain))}>")
    for range_ref in item.get("range") or ():
        lines.append(f"rdfs:range <{to_reference(str(range_ref))}>")
    lines.extend(_glossary_term_lines(item))
    return f"<{resource_uri}> " + " ;\n".join(lines) + " ."


def _glossary_term_lines(item: dict[str, Any]) -> list[str]:
    """术语绑定三元组：JSON 快照（只信服务端数据）+ businessTerm 引用"""
    lines: list[str] = []
    for term in item.get("glossaryTerms") or ():
        snapshot = {k: term[k] for k in ("id", "fqn", "name", "version") if term.get(k) is not None}
        lines.append(
            f'om:sourceGlossaryTerm "{_escape(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")))}"'
        )
        lines.append(f'om:businessTerm <{OM_NAMESPACE}business-term/{term["id"]}>')
    return lines


class OntologyModelService:
    """TBox 建模服务（类/属性 CRUD on 工作区图）"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    def _graph(self) -> str:
        return current_workspace_graph()

    # ---------- 类 ----------

    async def list_classes(self, search: str | None = None) -> list[dict[str, Any]]:
        sparql = self._list_sparql(self._graph(), "CLASS", search)
        return self._aggregate_classes(await self._query_rows(sparql))

    async def get_class(self, class_id: str) -> dict[str, Any]:
        _validate_id(class_id)
        sparql = self._get_sparql(self._graph(), "CLASS", class_id)
        items = self._aggregate_classes(await self._query_rows(sparql))
        if not items:
            raise EntityNotFoundError(f"类不存在: {class_id}")
        return items[0]

    async def create_class(self, data: dict[str, Any], session: Any = None) -> dict[str, Any]:
        item = self._normalize(data, "class")
        item["id"] = str(uuid.uuid4())
        item["version"] = 1
        item["glossaryTerms"] = await self._resolve_glossary_terms(session, data, None)
        graph = self._graph()
        body = _class_triples(RESOURCE_BASE + item["id"], item)
        await self._fuseki().update(
            f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{body}\n}} }}"
        )
        return item

    async def update_class(self, class_id: str, data: dict[str, Any], session: Any = None) -> dict[str, Any]:
        _validate_id(class_id)
        current = await self.get_class(class_id)
        self._check_version(current, data)
        item = self._normalize(data, "class")
        item["id"] = class_id
        item["version"] = current["version"] + 1
        item["glossaryTerms"] = await self._resolve_glossary_terms(session, data, current)
        await self._replace(RESOURCE_BASE + class_id, _class_triples(RESOURCE_BASE + class_id, item))
        return item

    async def delete_class(self, class_id: str) -> None:
        _validate_id(class_id)
        await self.get_class(class_id)
        await self._remove(RESOURCE_BASE + class_id)

    # ---------- 属性 ----------

    async def list_properties(self, search: str | None = None) -> list[dict[str, Any]]:
        sparql = self._list_sparql(self._graph(), "PROPERTY", search)
        return self._aggregate_properties(await self._query_rows(sparql))

    async def get_property(self, property_id: str) -> dict[str, Any]:
        _validate_id(property_id)
        sparql = self._get_sparql(self._graph(), "PROPERTY", property_id)
        items = self._aggregate_properties(await self._query_rows(sparql))
        if not items:
            raise EntityNotFoundError(f"属性不存在: {property_id}")
        return items[0]

    async def create_property(self, data: dict[str, Any], session: Any = None) -> dict[str, Any]:
        item = self._normalize(data, "property")
        item["id"] = str(uuid.uuid4())
        item["version"] = 1
        item["glossaryTerms"] = await self._resolve_glossary_terms(session, data, None)
        graph = self._graph()
        body = _property_triples(RESOURCE_BASE + item["id"], item)
        await self._fuseki().update(
            f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{body}\n}} }}"
        )
        return item

    async def update_property(self, property_id: str, data: dict[str, Any], session: Any = None) -> dict[str, Any]:
        _validate_id(property_id)
        current = await self.get_property(property_id)
        self._check_version(current, data)
        item = self._normalize(data, "property")
        item["id"] = property_id
        item["version"] = current["version"] + 1
        item["glossaryTerms"] = await self._resolve_glossary_terms(session, data, current)
        await self._replace(
            RESOURCE_BASE + property_id, _property_triples(RESOURCE_BASE + property_id, item)
        )
        return item

    async def delete_property(self, property_id: str) -> None:
        _validate_id(property_id)
        await self.get_property(property_id)
        await self._remove(RESOURCE_BASE + property_id)

    # ---------- 内部 ----------

    async def _resolve_glossary_terms(
        self, session: Any, data: dict[str, Any], current: dict[str, Any] | None
    ) -> list[dict[str, Any]]:
        """术语绑定解析：缺省保留原绑定；显式空列表解绑；提交 id 按服务端数据生成快照"""
        requested = data.get("glossaryTerms")
        refresh = bool(data.get("refreshGlossaryTerms"))
        if requested is None and not refresh:
            return list((current or {}).get("glossaryTerms") or [])
        ids = list(dict.fromkeys(
            str(term.get("id") or "").strip()
            for term in (requested or [])
            if isinstance(term, dict) and str(term.get("id") or "").strip()
        ))
        if refresh and not ids:
            raise EntityValidationError("refreshGlossaryTerms=true 时须提供 glossaryTerms 的 id 列表")
        if not ids:
            return []
        if session is None:
            raise EntityValidationError("术语绑定需要数据库会话")

        from ontology.services.glossary.glossary_service import glossary_term_service

        entities = await glossary_term_service.get_by_ids(session, ids)
        found = {entity.id: entity for entity in entities}
        missing = [entity_id for entity_id in ids if entity_id not in found]
        if missing:
            raise EntityNotFoundError(f"术语不存在: {', '.join(missing)}")
        return [
            {
                "id": entity.id,
                "fqn": entity.fully_qualified_name,
                "name": entity.name,
                "version": int(entity.version),
            }
            for entity in entities
        ]

    async def _query_rows(self, sparql: str) -> list[dict[str, Any]]:
        data = await self._fuseki().query(sparql)
        return list(data.get("results", {}).get("bindings", []))

    def _list_sparql(
        self, graph: str, kind: str, search: str | None = None, entity_id: str | None = None
    ) -> str:
        select_vars = "?ref" if kind == "CLASS" else "?domain ?range ?propertyType"
        optional_relation = (
            "OPTIONAL { ?res rdfs:subClassOf ?ref }"
            if kind == "CLASS"
            else "OPTIONAL { ?res om:propertyType ?propertyType }\n"
            "    OPTIONAL { ?res rdfs:domain ?domain }\n"
            "    OPTIONAL { ?res rdfs:range ?range }"
        )
        filters = ""
        if search:
            filters += f'\n    FILTER(CONTAINS(STR(?label), "{_escape(search)}"))'
        if entity_id is not None:
            filters += f'\n    FILTER(?id = "{_escape(entity_id)}")'
        return (
            f"{_PREFIXES}"
            f"SELECT ?res ?id ?name ?label ?comment ?version ?termJson {select_vars}\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            f'    ?res om:workspaceKind "{kind}" ;\n'
            "         om:workspaceId ?id ;\n"
            "         om:name ?name ;\n"
            "         rdfs:label ?label ;\n"
            "         om:version ?version .\n"
            "    OPTIONAL { ?res rdfs:comment ?comment }\n"
            "    OPTIONAL { ?res om:sourceGlossaryTerm ?termJson }\n"
            f"    {optional_relation}{filters}\n"
            "  }\n"
            "}\n"
            "ORDER BY ?label"
        )

    def _get_sparql(self, graph: str, kind: str, entity_id: str) -> str:
        return self._list_sparql(graph, kind, entity_id=entity_id)

    @staticmethod
    def _parse_term_json(row: dict[str, Any]) -> dict[str, Any] | None:
        term = row.get("termJson")
        if not term:
            return None
        try:
            snapshot = json.loads(term["value"])
        except (ValueError, TypeError):
            return None
        if isinstance(snapshot, dict) and snapshot.get("id"):
            return snapshot
        return None

    def _aggregate_classes(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        items: dict[str, dict[str, Any]] = {}
        for row in rows:
            resource_uri = row["res"]["value"]
            item = items.get(resource_uri)
            if item is None:
                item = {
                    "id": row["id"]["value"],
                    "uri": resource_uri,
                    "name": row["name"]["value"],
                    "label": row["label"]["value"],
                    "comment": row["comment"]["value"] if row.get("comment") else None,
                    "version": int(row["version"]["value"]),
                    "parentClass": [],
                    "glossaryTerms": [],
                }
                items[resource_uri] = item
            if row.get("ref"):
                ref = _display_reference(row["ref"]["value"])
                if ref not in item["parentClass"]:
                    item["parentClass"].append(ref)
            term = self._parse_term_json(row)
            if term and all(existing["id"] != term["id"] for existing in item["glossaryTerms"]):
                item["glossaryTerms"].append(term)
        return list(items.values())

    def _aggregate_properties(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        items: dict[str, dict[str, Any]] = {}
        for row in rows:
            resource_uri = row["res"]["value"]
            item = items.get(resource_uri)
            if item is None:
                item = {
                    "id": row["id"]["value"],
                    "uri": resource_uri,
                    "name": row["name"]["value"],
                    "label": row["label"]["value"],
                    "comment": row["comment"]["value"] if row.get("comment") else None,
                    "version": int(row["version"]["value"]),
                    "propertyType": (
                        row["propertyType"]["value"] if row.get("propertyType") else "DATATYPE"
                    ),
                    "domain": [],
                    "range": [],
                    "glossaryTerms": [],
                }
                items[resource_uri] = item
            for var, key in (("domain", "domain"), ("range", "range")):
                if row.get(var):
                    ref = _display_reference(row[var]["value"])
                    if ref not in item[key]:
                        item[key].append(ref)
            term = self._parse_term_json(row)
            if term and all(existing["id"] != term["id"] for existing in item["glossaryTerms"]):
                item["glossaryTerms"].append(term)
        return list(items.values())

    def _normalize(self, data: dict[str, Any], kind: str) -> dict[str, Any]:
        """入参归一化与校验（控制器传 model_dump()）"""
        if kind == "property":
            ptype = data.get("propertyType")
            if ptype not in _PROPERTY_TYPES:
                raise EntityValidationError("propertyType 须为 DATATYPE 或 OBJECT")
        item: dict[str, Any] = {
            "name": _require_text(data.get("name"), "name"),
            "label": _require_text(data.get("label"), "label"),
            "comment": (data.get("comment") or "").strip() or None,
        }
        if kind == "property":
            item["propertyType"] = ptype
            item["domain"] = [str(v).strip() for v in data.get("domain") or () if str(v).strip()]
            item["range"] = [str(v).strip() for v in data.get("range") or () if str(v).strip()]
        else:
            item["parentClass"] = [
                str(v).strip() for v in data.get("parentClass") or () if str(v).strip()
            ]
        return item

    def _check_version(self, current: dict[str, Any], data: dict[str, Any]) -> None:
        expected = data.get("expectedVersion")
        if expected is None or int(expected) != current["version"]:
            raise EntityConflictError(
                f"版本冲突：当前 v{current['version']}，请求基于 v{expected}"
            )

    async def _replace(self, resource_uri: str, triples: str) -> None:
        """删旧插新（Jena 6.2 缺陷：拆请求，非原子——中途失败留空窗，起步接受）"""
        graph = self._graph()
        fuseki = self._fuseki()
        await fuseki.update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )
        await fuseki.update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ ?s ?p <{resource_uri}> }} }}"
        )
        await fuseki.update(f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{triples}\n}} }}")

    async def _remove(self, resource_uri: str) -> None:
        """双向删除（主语三元组 + subClassOf/domain/range 宾语引用）"""
        graph = self._graph()
        fuseki = self._fuseki()
        await fuseki.update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )
        await fuseki.update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ ?s ?p <{resource_uri}> }} }}"
        )


ontology_model_service = OntologyModelService()
