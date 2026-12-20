"""工作区实例（ABox）服务（双中心批 C1，对齐 fork OntologyIndividualService）

Individual 资源直写 Fuseki 工作区图：rdf:type 目标类 + om:workspaceKind
"INDIVIDUAL" + om:workspaceId/name/businessKey/version (+om:sourceSystem) +
属性字面量三元组（om:prop.{key} → 字面量）。businessKey 命中时按
stableId(应用, 类, 业务键) 确定性 UUID（同键重复创建 409），否则随机 UUID。
generate 同步批量：逐行按 businessKeyField 提取业务键，已存在键跳过
（幂等），映射 mappings 缺省直用行内同名键。
"""

import hashlib
import re
import uuid
from typing import Any

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.graph_naming import (
    CURRENT_APPLICATION,
    current_workspace_graph,
)
from ontology.services.workspace.model_service import RESOURCE_BASE, _escape, _require_text, _validate_id

_INDIVIDUAL_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
    "PREFIX owl: <http://www.w3.org/2002/07/owl#>\n"
    "PREFIX om: <https://kcloudy.ai/ontology/>\n"
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
)


def _current_application() -> str:
    """当前应用名（stableId 派生用；审查发现⑥：两处调用硬编码 default 致
    跨应用同（类,业务键)共享资源 URI——导入混合/虚假 409）"""
    return CURRENT_APPLICATION.get()


def stable_individual_id(application: str, class_ref: str, business_key: str) -> str:
    """确定性 UUID（对齐 Java stableId：MD5(application|class|businessKey) UUID 形态）"""
    digest = hashlib.md5(f"{application}|{class_ref}|{business_key}".encode()).hexdigest()
    return f"{digest[0:8]}-{digest[8:12]}-{digest[12:16]}-{digest[16:20]}-{digest[20:32]}"


def _to_reference(value: str) -> str:
    """入站引用解析（model_service.to_reference 同律，避免循环 import 内联）"""
    if value.startswith(("http://", "https://")):
        return value
    if value.startswith("om:"):
        return "https://kcloudy.ai/ontology/" + value[3:]
    return RESOURCE_BASE + value


def _literal(key: str, value: Any) -> str:
    """属性字面量三元组（bool/int/float 强类型，其余字符串转义；不带结尾句点，
    由 _triples 统一拼接）"""
    predicate = f"om:prop.{_escape(key)}"
    if isinstance(value, bool):
        return f"{predicate} {str(value).lower()}"
    if isinstance(value, int):
        return f"{predicate} {value}"
    if isinstance(value, float):
        return f'{predicate} "{value}"^^xsd:double'
    return f'{predicate} "{_escape(str(value))}"'


# 属性键白名单：允许 Unicode 字母数字、下划线、点、连字符等；
# 禁空白/冒号/斜杠/引号/尖括号/花括号（URI 需先经 _property_name 归一为属性名）
_PROPERTY_KEY_RE = re.compile(r"^[^\s:/\\\"'<>{}\[\]]+$")


def _property_name(key: str, uri_index: dict[str, str]) -> str:
    """属性键归一：属性 URI → 工作区属性 om:name；名称键原样；非法键 fail-loud"""
    key = str(key).strip()
    if key.startswith(RESOURCE_BASE):
        name = uri_index.get(key)
        if not name:
            raise EntityValidationError(f"未知本体属性: {key}（请先建模该属性或改用属性名）")
        return name
    if not _PROPERTY_KEY_RE.match(key):
        raise EntityValidationError(f"属性键不合法: {key!r}（使用属性名，禁止 URI/空白/冒号/斜杠）")
    return key


class OntologyIndividualService:
    """ABox 实例服务（实例 CRUD + 同步批量生成，工作区图持久化）"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    async def _graph(self) -> str:
        return current_workspace_graph()

    # ---------- 查询 ----------

    async def list_individuals(
        self, search: str | None = None, limit: int = 1000
    ) -> list[dict[str, Any]]:
        graph = await self._graph()
        filters = ""
        if search:
            filters += f'\n    FILTER(CONTAINS(STR(?name), "{_escape(search)}"))'
        sparql = (
            f"{_INDIVIDUAL_PREFIXES}"
            "SELECT ?res ?id ?name ?class ?version ?businessKey ?sourceSystem\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    ?res om:workspaceKind "INDIVIDUAL" ;\n'
            "         om:workspaceId ?id ;\n"
            "         om:name ?name ;\n"
            "         om:version ?version ;\n"
            "         rdf:type ?class .\n"
            "    OPTIONAL { ?res om:businessKey ?businessKey }\n"
            "    OPTIONAL { ?res om:sourceSystem ?sourceSystem }\n"
            "    FILTER(?class != owl:NamedIndividual)\n"
            f"{filters}\n"
            "  }\n"
            "}\n"
            f"ORDER BY ?name\nLIMIT {int(limit)}"
        )
        rows = await self._query_rows(sparql)
        return self._aggregate(rows)

    async def get_individual(self, individual_id: str) -> dict[str, Any]:
        _validate_id(individual_id)
        graph = await self._graph()
        # 属性谓词前缀 om:prop. 不能写成 STR(om:prop.)——PN_LOCAL 不允许以
        # 点结尾，解析器把尾点吞成语句终结符致 SPARQL 400（2026-12-06 修复），
        # 用 om 前缀展开后的字符串字面量比较
        sparql = (
            f"{_INDIVIDUAL_PREFIXES}"
            "SELECT ?res ?id ?name ?class ?version ?businessKey ?sourceSystem ?prop ?value\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            f'    <{RESOURCE_BASE}{individual_id}> om:workspaceKind "INDIVIDUAL" ;\n'
            "         om:workspaceId ?id ;\n"
            "         om:name ?name ;\n"
            "         om:version ?version ;\n"
            "         rdf:type ?class .\n"
            "    OPTIONAL { ?res om:businessKey ?businessKey }\n"
            "    OPTIONAL { ?res om:sourceSystem ?sourceSystem }\n"
            '    OPTIONAL { ?res ?prop ?value\n'
            '               FILTER(STRSTARTS(STR(?prop), "https://kcloudy.ai/ontology/prop.")) }\n'
            "  }\n"
            "}\n"
        )
        rows = await self._query_rows(sparql)
        items = self._aggregate(rows, with_properties=True)
        if not items:
            raise EntityNotFoundError(f"实例不存在: {individual_id}")
        return items[0]

    # ---------- 写入 ----------

    async def create_individual(self, data: dict[str, Any]) -> dict[str, Any]:
        graph = await self._graph()
        class_ref = self._resolve_class(data)
        business_key = (data.get("businessKey") or "").strip() or None
        individual_id = (
            stable_individual_id(_current_application(), class_ref, business_key)
            if business_key
            else str(uuid.uuid4())
        )
        if await self._exists(graph, individual_id):
            raise EntityConflictError(
                f"INDIVIDUAL_EXISTS: 业务键已存在于该类 (businessKey={business_key})"
            )
        item = self._normalize(
            data, class_ref, business_key, individual_id, version=1,
            uri_index=await self._property_index(),
        )
        await self._insert(graph, item)
        return item

    async def update_individual(self, individual_id: str, data: dict[str, Any]) -> dict[str, Any]:
        current = await self.get_individual(individual_id)
        expected = data.get("expectedVersion")
        if expected is None or int(expected) != current["version"]:
            raise EntityConflictError(
                f"版本冲突：当前 v{current['version']}，请求基于 v{expected}"
            )
        graph = await self._graph()
        class_ref = self._resolve_class(data)
        business_key = (data.get("businessKey") or current.get("businessKey") or "").strip() or None
        item = self._normalize(
            data, class_ref, business_key, individual_id, version=current["version"] + 1,
            uri_index=await self._property_index(),
        )
        await self._replace(graph, RESOURCE_BASE + individual_id, item)
        return item

    async def delete_individual(self, individual_id: str) -> None:
        _validate_id(individual_id)
        await self.get_individual(individual_id)
        graph = await self._graph()
        resource_uri = RESOURCE_BASE + individual_id
        fuseki = self._fuseki()
        await fuseki.update(
            f"{_INDIVIDUAL_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )

    async def generate_individuals(self, data: dict[str, Any]) -> dict[str, Any]:
        """同步批量生成（fork generate）：rows 非空对象数组；已存在业务键跳过"""
        rows = data.get("rows")
        if not isinstance(rows, list) or not rows:
            raise EntityValidationError("rows 须为非空对象数组")
        class_ref = self._resolve_class(data)
        key_field = (data.get("businessKeyField") or "").strip() or None
        source_system = (data.get("sourceSystem") or "").strip() or None
        mappings = data.get("mappings") or []
        graph = await self._graph()
        created = skipped = 0
        errors: list[str] = []
        uri_index = await self._property_index()
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append(f"rows[{index}] 须为对象")
                continue
            business_key = str(row.get(key_field)).strip() if key_field and row.get(key_field) is not None else None
            individual_id = (
                stable_individual_id(_current_application(), class_ref, business_key)
                if business_key
                else str(uuid.uuid4())
            )
            if business_key and await self._exists(graph, individual_id):
                skipped += 1
                continue
            name = str(row.get("name") or business_key or f"row-{index}")
            properties = self._mapped_properties(row, mappings, uri_index)
            item = {
                "id": individual_id,
                "uri": RESOURCE_BASE + individual_id,
                "name": name,
                "label": name,
                "class": class_ref,
                "businessKey": business_key,
                "sourceSystem": source_system,
                "version": 1,
                "properties": properties,
            }
            await self._insert(graph, item)
            created += 1
        return {
            "created": created,
            "skipped": skipped,
            "errors": errors,
            "total": len(rows),
        }

    # ---------- 内部 ----------

    @staticmethod
    def _resolve_class(data: dict[str, Any]) -> str:
        class_value = (data.get("class") or "").strip()
        if not class_value:
            raise EntityValidationError("class 不能为空：请指定目标本体类")
        return _to_reference(class_value)

    @staticmethod
    def _mapped_properties(
        row: dict[str, Any], mappings: list[dict[str, Any]], uri_index: dict[str, str]
    ) -> dict[str, Any]:
        properties: dict[str, Any] = {}
        if mappings:
            for mapping in mappings:
                source = str(mapping.get("sourceField") or "").strip()
                target = str(mapping.get("targetProperty") or "").strip()
                if source and target and source in row:
                    properties[_property_name(target, uri_index)] = row[source]
        else:
            for key, value in row.items():
                if value is not None:
                    properties[_property_name(key, uri_index)] = value
        return properties

    async def _property_index(self) -> dict[str, str]:
        """工作区属性 URI → om:name 索引（属性键归一用，单请求内复用）"""
        graph = await self._graph()
        sparql = (
            f"{_INDIVIDUAL_PREFIXES}"
            "SELECT ?res ?name\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    ?res om:workspaceKind "PROPERTY" ;\n'
            "         om:name ?name .\n"
            "  }\n"
            "}\n"
        )
        rows = await self._query_rows(sparql)
        return {row["res"]["value"]: row["name"]["value"] for row in rows}

    def _normalize(
        self,
        data: dict[str, Any],
        class_ref: str,
        business_key: str | None,
        individual_id: str,
        version: int,
        uri_index: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        name = _require_text(data.get("name") or business_key, "name")
        if not name:
            raise EntityValidationError("name 不能为空（缺业务键时必填）")
        properties_raw = data.get("properties")
        if properties_raw is not None and not isinstance(properties_raw, dict):
            raise EntityValidationError("properties 须为对象")
        index = uri_index or {}
        properties = {
            _property_name(k, index): v
            for k, v in (properties_raw or {}).items()
            if v is not None
        }
        return {
            "id": individual_id,
            "uri": RESOURCE_BASE + individual_id,
            "name": name,
            "label": name,
            "class": class_ref,
            "businessKey": business_key,
            "sourceSystem": (data.get("sourceSystem") or "").strip() or None,
            "version": version,
            "properties": properties,
        }

    async def _exists(self, graph: str, individual_id: str) -> bool:
        sparql = (
            f"{_INDIVIDUAL_PREFIXES}"
            "SELECT ?res WHERE {\n"
            f"  GRAPH <{graph}> {{ <{RESOURCE_BASE}{individual_id}> om:workspaceId ?id }}\n"
            "}\nLIMIT 1"
        )
        rows = await self._query_rows(sparql)
        return bool(rows)

    async def _insert(self, graph: str, item: dict[str, Any]) -> None:
        triples = self._triples(item)
        await self._fuseki().update(
            f"{_INDIVIDUAL_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{triples}\n}} }}"
        )

    async def _replace(self, graph: str, resource_uri: str, item: dict[str, Any]) -> None:
        fuseki = self._fuseki()
        await fuseki.update(
            f"{_INDIVIDUAL_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )
        triples = self._triples(item)
        await fuseki.update(
            f"{_INDIVIDUAL_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{triples}\n}} }}"
        )

    @staticmethod
    def _triples(item: dict[str, Any]) -> str:
        lines = [
            "rdf:type <" + item["class"] + ">",
            'om:workspaceKind "INDIVIDUAL"',
            f'om:workspaceId "{_escape(item["id"])}"',
            f'om:name "{_escape(item["name"])}"',
            f"om:version {int(item['version'])}",
        ]
        if item.get("businessKey"):
            lines.append(f'om:businessKey "{_escape(item["businessKey"])}"')
        if item.get("sourceSystem"):
            lines.append(f'om:sourceSystem "{_escape(item["sourceSystem"])}"')
        for key, value in (item.get("properties") or {}).items():
            lines.append(_literal(key, value))
        return f"<{item['uri']}> " + " ;\n".join(lines) + " ."

    @staticmethod
    def _aggregate(rows: list[dict[str, Any]], with_properties: bool = False) -> list[dict[str, Any]]:
        items: dict[str, dict[str, Any]] = {}
        for row in rows:
            uri = row["res"]["value"]
            item = items.get(uri)
            if item is None:
                item = {
                    "id": row["id"]["value"],
                    "uri": uri,
                    "name": row["name"]["value"],
                    "class": _display_ref(row["class"]["value"]),
                    "version": int(row["version"]["value"]),
                    "businessKey": row["businessKey"]["value"] if row.get("businessKey") else None,
                    "sourceSystem": row["sourceSystem"]["value"] if row.get("sourceSystem") else None,
                    "properties": {},
                }
                items[uri] = item
            if with_properties and row.get("prop") and row.get("value"):
                prop_key = str(row["prop"]["value"]).rsplit("prop.", 1)[-1]
                item["properties"][prop_key] = row["value"].get("value")
        return list(items.values())

    async def _query_rows(self, sparql: str) -> list[dict[str, Any]]:
        data = await self._fuseki().query(sparql)
        return list(data.get("results", {}).get("bindings", []))


def _display_ref(uri: str) -> str:
    """出站还原：本模块资源 URI 剥前缀回 id，外部 URI 原样"""
    if uri.startswith(RESOURCE_BASE):
        return uri[len(RESOURCE_BASE):]
    return uri


ontology_individual_service = OntologyIndividualService()
