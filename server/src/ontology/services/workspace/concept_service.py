"""工作区 SKOS 概念服务（T17，对齐 fork OntologyConceptSchemeService/OntologyConceptService）

SKOS 体系（ConceptScheme）/概念（Concept）CRUD + 术语库导入，直写 Fuseki
工作区图（③ 层）。数据模型对齐 fork：
- 体系：rdf:type skos:ConceptScheme + om:workspaceKind "CONCEPT_SCHEME"
  + om:workspaceId/skos:prefLabel/om:status/om:version/om:updatedAt
  + skos:definition(description) + om:glossaryFqn（导入溯源，更新保留）
- 概念：rdf:type skos:Concept + om:workspaceKind "CONCEPT" + skos:prefLabel
  + skos:altLabel*/skos:definition*（多值）+ skos:inScheme
  + skos:broader*/skos:narrower*（引用解析 to_reference 三级，同 T14）
- 状态白名单 DRAFT/PUBLISHED；资源 URI RESOURCE_BASE/{uuid}
- 更新/删除仅主语向（DELETE WHERE { <uri> ?p ?o }）：skos:inScheme/broader
  入边不受影响，fork resourceModel.removeAll 同律
- 术语导入（fork importFromGlossary）：确定性 id——Java nameUUIDFromBytes
  等价（无命名空间 md5 → uuid3），seed 含 tenant_id（fork 用 applicationId，
  本项目 D3 application 恒 default，改租户为隔离维度）；体系/概念逐资源
  DELETE WHERE + INSERT DATA 拆两次 update 幂等替换（Jena 6.2 缺陷同
  model_service）；broader 仅当父术语 fqn 在同批 terms 内；概念带
  om:glossaryTermFqn + om:sourceSystem 溯源注解，手工更新随全删丢失不重写
"""

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any

from framework.tenant.context import TenantContext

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
    _display_reference,
    _escape,
    _require_text,
    _validate_id,
    to_reference,
    workspace_graph,
)

SKOS_NAMESPACE = "http://www.w3.org/2004/02/skos/core#"

_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    "PREFIX om: <https://kcloudy.ai/ontology/>\n"
    f"PREFIX skos: <{SKOS_NAMESPACE}>\n"
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
)

_STATUSES = ("DRAFT", "PUBLISHED")

_IN_SCHEME = SKOS_NAMESPACE + "inScheme"
_BROADER = SKOS_NAMESPACE + "broader"
_NARROWER = SKOS_NAMESPACE + "narrower"
_ALT_LABEL = SKOS_NAMESPACE + "altLabel"
_DEFINITION = SKOS_NAMESPACE + "definition"

_SOURCE_SYSTEM_OPENMETADATA = "OpenMetadata"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _deterministic_uuid(seed: str) -> str:
    """Java UUID.nameUUIDFromBytes 等价：无命名空间 md5 摘要 → uuid3 位修正"""
    digest = hashlib.md5(seed.encode("utf-8"), usedforsecurity=False).digest()
    return str(uuid.UUID(bytes=digest, version=3))


def _normalize_status(data: dict[str, Any]) -> str:
    status = str(data.get("status") or "DRAFT").strip().upper()
    if status not in _STATUSES:
        raise EntityValidationError("status 须为 DRAFT 或 PUBLISHED")
    return status


def _scheme_triples(resource_uri: str, item: dict[str, Any]) -> str:
    lines = [
        "rdf:type skos:ConceptScheme",
        'om:workspaceKind "CONCEPT_SCHEME"',
        f'om:workspaceId "{_escape(item["id"])}"',
        f'skos:prefLabel "{_escape(item["prefLabel"])}"',
        f'om:status "{item["status"]}"',
        f"om:version {int(item['version'])}",
        f'om:updatedAt "{item["updatedAt"]}"^^xsd:dateTime',
    ]
    if item.get("description"):
        lines.append(f'skos:definition "{_escape(item["description"])}"')
    if item.get("glossaryFqn"):
        lines.append(f'om:glossaryFqn "{_escape(item["glossaryFqn"])}"')
    return f"<{resource_uri}> " + " ;\n".join(lines) + " ."


def _concept_triples(resource_uri: str, item: dict[str, Any]) -> str:
    lines = [
        "rdf:type skos:Concept",
        'om:workspaceKind "CONCEPT"',
        f'om:workspaceId "{_escape(item["id"])}"',
        f'skos:prefLabel "{_escape(item["prefLabel"])}"',
        f'om:status "{item["status"]}"',
        f"om:version {int(item['version'])}",
        f'om:updatedAt "{item["updatedAt"]}"^^xsd:dateTime',
    ]
    for alt in item.get("altLabel") or ():
        lines.append(f'skos:altLabel "{_escape(str(alt))}"')
    for text in item.get("definition") or ():
        lines.append(f'skos:definition "{_escape(str(text))}"')
    if item.get("scheme"):
        lines.append(f"skos:inScheme <{to_reference(str(item['scheme']))}>")
    for ref in item.get("broader") or ():
        lines.append(f"skos:broader <{to_reference(str(ref))}>")
    for ref in item.get("narrower") or ():
        lines.append(f"skos:narrower <{to_reference(str(ref))}>")
    # 导入溯源注解：仅导入路径携带（fork 同律，手工 CRUD 不写）
    if item.get("glossaryTermFqn"):
        lines.append(f'om:glossaryTermFqn "{_escape(item["glossaryTermFqn"])}"')
        lines.append(f'om:sourceSystem "{_escape(item["sourceSystem"])}"')
    return f"<{resource_uri}> " + " ;\n".join(lines) + " ."


def _term_key(term: dict[str, Any]) -> str | None:
    """术语身份键：fqn || fullyQualifiedName || name（fork termValue 同序）"""
    for field in ("fqn", "fullyQualifiedName", "name"):
        value = str(term.get(field) or "").strip()
        if value:
            return value
    return None


class _SkosService:
    """体系/概念共享的图操作底座"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    def _graph(self) -> str:
        return current_workspace_graph()

    async def _query_rows(self, sparql: str) -> list[dict[str, Any]]:
        data = await self._fuseki().query(sparql)
        return list(data.get("results", {}).get("bindings", []))

    async def _replace_subject(self, resource_uri: str, triples: str) -> None:
        """主体域删旧插新（仅主语向；两次 update 拆请求——Jena 6.2 缺陷同 model_service）"""
        graph = self._graph()
        fuseki = self._fuseki()
        await fuseki.update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )
        await fuseki.update(f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{triples}\n}} }}")

    async def _remove_subject(self, resource_uri: str) -> None:
        """仅删主语向三元组（inScheme/broader 入边保留，fork removeAll 同律）"""
        graph = self._graph()
        await self._fuseki().update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )


class OntologyConceptSchemeService(_SkosService):
    """SKOS 体系（ConceptScheme）CRUD on 工作区图"""

    async def list_schemes(self, search: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        graph = self._graph()
        filters = (
            f'\n    FILTER(CONTAINS(LCASE(STR(?label)), LCASE("{_escape(search)}")))'
            if search
            else ""
        )
        rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT ?res ?id ?label ?status ?version ?updatedAt ?definition ?glossaryFqn\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    ?res om:workspaceKind "CONCEPT_SCHEME" ;\n'
            "         om:workspaceId ?id ;\n"
            "         skos:prefLabel ?label .\n"
            "    OPTIONAL { ?res om:status ?status }\n"
            "    OPTIONAL { ?res om:version ?version }\n"
            "    OPTIONAL { ?res om:updatedAt ?updatedAt }\n"
            "    OPTIONAL { ?res skos:definition ?definition }\n"
            "    OPTIONAL { ?res om:glossaryFqn ?glossaryFqn }"
            f"{filters}\n"
            "  }\n"
            "}\n"
            "ORDER BY ?label"
        )
        items = [
            {
                "id": row["id"]["value"],
                "uri": row["res"]["value"],
                "prefLabel": row["label"]["value"],
                "status": row["status"]["value"] if row.get("status") else "DRAFT",
                "version": int(row["version"]["value"]) if row.get("version") else 1,
                "updatedAt": row["updatedAt"]["value"] if row.get("updatedAt") else None,
                "description": row["definition"]["value"] if row.get("definition") else None,
                "glossaryFqn": row["glossaryFqn"]["value"] if row.get("glossaryFqn") else None,
            }
            for row in rows
        ]
        return items[:limit]

    async def get_scheme(self, scheme_id: str) -> dict[str, Any]:
        _validate_id(scheme_id)
        graph = self._graph()
        rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT ?res ?label ?status ?version ?updatedAt ?definition ?glossaryFqn\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    ?res om:workspaceKind "CONCEPT_SCHEME" ;\n'
            f'         om:workspaceId "{_escape(scheme_id)}" ;\n'
            "         skos:prefLabel ?label .\n"
            "    OPTIONAL { ?res om:status ?status }\n"
            "    OPTIONAL { ?res om:version ?version }\n"
            "    OPTIONAL { ?res om:updatedAt ?updatedAt }\n"
            "    OPTIONAL { ?res skos:definition ?definition }\n"
            "    OPTIONAL { ?res om:glossaryFqn ?glossaryFqn }\n"
            "  }\n"
            "}"
        )
        if not rows:
            raise EntityNotFoundError(f"体系不存在: {scheme_id}")
        row = rows[0]
        return {
            "id": scheme_id,
            "uri": row["res"]["value"],
            "prefLabel": row["label"]["value"],
            "status": row["status"]["value"] if row.get("status") else "DRAFT",
            "version": int(row["version"]["value"]) if row.get("version") else 1,
            "updatedAt": row["updatedAt"]["value"] if row.get("updatedAt") else None,
            "description": row["definition"]["value"] if row.get("definition") else None,
            "glossaryFqn": row["glossaryFqn"]["value"] if row.get("glossaryFqn") else None,
        }

    async def create_scheme(self, data: dict[str, Any]) -> dict[str, Any]:
        item: dict[str, Any] = {
            "prefLabel": _require_text(data.get("prefLabel"), "prefLabel"),
            "description": (data.get("description") or "").strip() or None,
            "status": _normalize_status(data),
            "glossaryFqn": None,
        }
        item["id"] = str(uuid.uuid4())
        item["version"] = 1
        item["updatedAt"] = _now()
        graph = self._graph()
        body = _scheme_triples(RESOURCE_BASE + item["id"], item)
        await self._fuseki().update(
            f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{body}\n}} }}"
        )
        return item

    async def update_scheme(self, scheme_id: str, data: dict[str, Any]) -> dict[str, Any]:
        _validate_id(scheme_id)
        current = await self.get_scheme(scheme_id)
        expected = data.get("expectedVersion")
        if expected is None or int(expected) != current["version"]:
            raise EntityConflictError(
                f"版本冲突：当前 v{current['version']}，请求基于 v{expected}"
            )
        item: dict[str, Any] = {
            "id": scheme_id,
            "prefLabel": _require_text(data.get("prefLabel"), "prefLabel"),
            "description": (data.get("description") or "").strip() or None,
            "status": _normalize_status(data),
            "version": current["version"] + 1,
            "updatedAt": _now(),
            # 导入溯源保留（fork：只更新可编辑字段，provenance 不动）
            "glossaryFqn": current.get("glossaryFqn"),
        }
        await self._replace_subject(
            RESOURCE_BASE + scheme_id, _scheme_triples(RESOURCE_BASE + scheme_id, item)
        )
        return item

    async def delete_scheme(self, scheme_id: str) -> None:
        _validate_id(scheme_id)
        await self.get_scheme(scheme_id)
        graph = self._graph()
        rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT (COUNT(DISTINCT ?concept) AS ?count) WHERE {\n"
            f"  GRAPH <{graph}> {{ ?concept skos:inScheme <{RESOURCE_BASE + scheme_id}> }}\n"
            "}"
        )
        count = int(rows[0]["count"]["value"]) if rows else 0
        if count:
            raise EntityValidationError(
                f"该体系下仍有 {count} 个概念，请先迁移或删除概念后再删除体系"
            )
        await self._remove_subject(RESOURCE_BASE + scheme_id)


class OntologyConceptService(_SkosService):
    """SKOS 概念（Concept）CRUD + 术语库导入 on 工作区图"""

    async def list_concepts(
        self, search: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        graph = self._graph()
        filters = (
            f'\n    FILTER(CONTAINS(LCASE(STR(?label)), LCASE("{_escape(search)}")))'
            if search
            else ""
        )
        rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT ?res ?id ?label ?status ?version ?updatedAt\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    ?res om:workspaceKind "CONCEPT" ;\n'
            "         om:workspaceId ?id ;\n"
            "         skos:prefLabel ?label .\n"
            "    OPTIONAL { ?res om:status ?status }\n"
            "    OPTIONAL { ?res om:version ?version }\n"
            "    OPTIONAL { ?res om:updatedAt ?updatedAt }"
            f"{filters}\n"
            "  }\n"
            "}\n"
            "ORDER BY ?label"
        )
        items = [self._concept_row(row) for row in rows][:limit]
        # 列表与单条 get 同形（altLabel/definition/broader/narrower/scheme），
        # 缺键时前端 SkosConceptPanel 渲染 item.altLabel.length 崩溃
        await self._attach_concept_properties(items, graph)
        return items

    async def get_concept(self, concept_id: str) -> dict[str, Any]:
        _validate_id(concept_id)
        graph = self._graph()
        base_rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT ?res ?id ?label ?status ?version ?updatedAt\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    ?res om:workspaceKind "CONCEPT" ;\n'
            # 字面量过滤（om:workspaceId "xxx"）只做匹配不产生 ?id 绑定——
            # SELECT 投影 ?id 而 WHERE 从未绑定，Fuseki 出行即缺 id 键，
            # _concept_row 取 row["id"] KeyError 500（0355fa12a 只补投影未中病）。
            # 改变量绑定+FILTER：行内携带 id，过滤语义不变
            "         om:workspaceId ?id ;\n"
            "         skos:prefLabel ?label .\n"
            f'    FILTER(STR(?id) = "{_escape(concept_id)}")\n'
            "    OPTIONAL { ?res om:status ?status }\n"
            "    OPTIONAL { ?res om:version ?version }\n"
            "    OPTIONAL { ?res om:updatedAt ?updatedAt }\n"
            "  }\n"
            "}"
        )
        if not base_rows:
            raise EntityNotFoundError(f"概念不存在: {concept_id}")
        item = self._concept_row(base_rows[0])
        await self._attach_concept_properties([item], graph)
        return item

    async def _attach_concept_properties(
        self, items: list[dict[str, Any]], graph: str
    ) -> None:
        """批量补概念多值属性（altLabel/definition/broader/narrower/scheme）

        一次 SPARQL 拉全部资源属性后按 uri 分组合并（列表避免 N+1）；
        无属性概念也落空数组键，保证列表/单条出站 shape 一致。
        """
        if not items:
            return
        by_uri = {item["uri"]: item for item in items}
        uri_filter = ", ".join(f"<{uri}>" for uri in by_uri)
        prop_rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT ?res ?predicate ?value WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            "    ?res ?predicate ?value .\n"
            f"    FILTER(?res IN ({uri_filter}))\n"
            # 谓词常量是完整 URI 字符串，IN 列表必须包尖括号（裸内插 http:// 为
            # SPARQL 语法错误 → Fuseki 400 → concepts 接口 500，监视轮 ㊸ 复现实证）
            f"    FILTER(?predicate IN (<{_ALT_LABEL}>, <{_DEFINITION}>, <{_IN_SCHEME}>,"
            f" <{_BROADER}>, <{_NARROWER}>))\n"
            "  }\n"
            "}"
        )
        for item in items:
            item["altLabel"] = []
            item["definition"] = []
            item["broader"] = []
            item["narrower"] = []
            item["scheme"] = None
        for row in prop_rows:
            item = by_uri.get(row["res"]["value"])
            if item is None:
                continue
            node = row["value"]
            value = _display_reference(node["value"]) if node.get("type") == "uri" else node["value"]
            predicate = row["predicate"]["value"]
            if predicate == _ALT_LABEL:
                item["altLabel"].append(value)
            elif predicate == _DEFINITION:
                item["definition"].append(value)
            elif predicate == _BROADER:
                item["broader"].append(value)
            elif predicate == _NARROWER:
                item["narrower"].append(value)
            elif predicate == _IN_SCHEME:
                item["scheme"] = value

    async def create_concept(self, data: dict[str, Any]) -> dict[str, Any]:
        item = self._normalize_concept(data)
        item["id"] = str(uuid.uuid4())
        item["version"] = 1
        item["updatedAt"] = _now()
        graph = self._graph()
        body = _concept_triples(RESOURCE_BASE + item["id"], item)
        await self._fuseki().update(
            f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{body}\n}} }}"
        )
        return item

    async def update_concept(self, concept_id: str, data: dict[str, Any]) -> dict[str, Any]:
        _validate_id(concept_id)
        current = await self.get_concept(concept_id)
        expected = data.get("expectedVersion")
        if expected is None or int(expected) != current["version"]:
            raise EntityConflictError(
                f"版本冲突：当前 v{current['version']}，请求基于 v{expected}"
            )
        item = self._normalize_concept(data)
        item["id"] = concept_id
        item["version"] = current["version"] + 1
        item["updatedAt"] = _now()
        await self._replace_subject(
            RESOURCE_BASE + concept_id, _concept_triples(RESOURCE_BASE + concept_id, item)
        )
        return item

    async def delete_concept(self, concept_id: str) -> None:
        _validate_id(concept_id)
        await self.get_concept(concept_id)
        await self._remove_subject(RESOURCE_BASE + concept_id)

    async def import_from_glossary(self, data: dict[str, Any]) -> dict[str, Any]:
        """术语库导入（fork importFromGlossary 同律：确定性 id 幂等替换）"""
        tenant_id = TenantContext.get_tenant_id()
        if not tenant_id:
            raise TenantContextMissingError("术语导入要求租户上下文")
        glossary = data.get("glossary") or {}
        glossary_fqn = str(data.get("glossaryFqn") or "").strip()
        glossary_label = ""
        if isinstance(glossary, dict):
            if not glossary_fqn:
                glossary_fqn = str(glossary.get("name") or "").strip()
            glossary_label = (
                str(glossary.get("displayName") or "").strip()
                or str(glossary.get("name") or "").strip()
            )
        if not glossary_label:
            glossary_label = str(data.get("glossaryName") or "").strip()
        if not glossary_label:
            glossary_label = "Glossary"
        if not glossary_fqn:
            glossary_fqn = glossary_label
        terms = list(data.get("terms") or [])
        if not terms:
            raise EntityValidationError("terms 不能为空：请至少选择一个术语")

        graph = current_workspace_graph()
        fuseki = self._fuseki()
        now = _now()

        scheme_id = _deterministic_uuid(f"glossary-scheme:{tenant_id}:{glossary_fqn}")
        scheme_uri = RESOURCE_BASE + scheme_id
        scheme_item: dict[str, Any] = {
            "id": scheme_id,
            "prefLabel": glossary_label,
            "status": "PUBLISHED",
            "version": 1,
            "updatedAt": now,
            "glossaryFqn": glossary_fqn,
        }
        await fuseki.update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{scheme_uri}> ?p ?o }} }}"
        )
        await fuseki.update(
            f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n"
            f"{_scheme_triples(scheme_uri, scheme_item)}\n}} }}"
        )

        id_by_fqn: dict[str, str] = {}
        for term in terms:
            key = _term_key(term)
            if key:
                id_by_fqn[key] = _deterministic_uuid(f"glossary-term:{tenant_id}:{key}")

        imported = 0
        for term in terms:
            key = _term_key(term)
            if not key:
                continue
            parent_key = str(term.get("parentFqn") or term.get("parent") or "").strip()
            broader_id = id_by_fqn.get(parent_key) if parent_key and parent_key != key else None
            item: dict[str, Any] = {
                "id": id_by_fqn[key],
                "prefLabel": (
                    str(term.get("displayName") or "").strip()
                    or str(term.get("name") or "").strip()
                    or key
                ),
                "status": "PUBLISHED",
                "version": 1,
                "updatedAt": now,
                "altLabel": [
                    str(s).strip() for s in term.get("synonyms") or () if str(s).strip()
                ],
                "definition": [str(term["description"]).strip()] if term.get("description") else [],
                "scheme": scheme_uri,
                "broader": [broader_id] if broader_id else [],
                "narrower": [],
                "glossaryTermFqn": key,
                "sourceSystem": _SOURCE_SYSTEM_OPENMETADATA,
            }
            concept_uri = RESOURCE_BASE + item["id"]
            await fuseki.update(
                f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{concept_uri}> ?p ?o }} }}"
            )
            await fuseki.update(
                f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n"
                f"{_concept_triples(concept_uri, item)}\n}} }}"
            )
            imported += 1
        return {"schemeId": scheme_id, "glossary": glossary_label, "imported": imported}

    def _normalize_concept(self, data: dict[str, Any]) -> dict[str, Any]:
        return {
            "prefLabel": _require_text(data.get("prefLabel"), "prefLabel"),
            "altLabel": [str(v).strip() for v in data.get("altLabel") or () if str(v).strip()],
            "definition": [
                str(v).strip() for v in data.get("definition") or () if str(v).strip()
            ],
            "scheme": str(data.get("scheme") or "").strip() or None,
            "broader": [str(v).strip() for v in data.get("broader") or () if str(v).strip()],
            "narrower": [str(v).strip() for v in data.get("narrower") or () if str(v).strip()],
            "status": _normalize_status(data),
        }

    @staticmethod
    def _concept_row(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"]["value"],
            "uri": row["res"]["value"],
            "prefLabel": row["label"]["value"],
            "status": row["status"]["value"] if row.get("status") else "DRAFT",
            "version": int(row["version"]["value"]) if row.get("version") else 1,
            "updatedAt": row["updatedAt"]["value"] if row.get("updatedAt") else None,
        }


ontology_concept_scheme_service = OntologyConceptSchemeService()
ontology_concept_service = OntologyConceptService()
