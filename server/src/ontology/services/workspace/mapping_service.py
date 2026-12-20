"""工作区映射与推荐服务（T18，对齐 fork OntologyMappingService）

字段→本体属性映射 CRUD + suggest 推荐流水线，直写 Fuseki 工作区图（③ 层）。
数据模型对齐 fork + 本项目 T14/T16/T17 约定：
- 映射：rdf:type om:FieldMapping + om:workspaceKind "MAPPING" + om:workspaceId
  + om:sourceField + om:targetProperty（to_reference 规范化，同 T14/T17）
  + om:status（DRAFT/REVIEW/ACCEPTED/REJECTED）+ 可选 om:sourceType/om:confidence
  + om:version/om:updatedAt（fork 无版本锁，本项目统一乐观锁约定补齐）
- 冲突检测（fork validateMapping 同律）：同 sourceField 已有非 REJECTED
  映射且目标属性不同 → 400
- suggest 确定性评分流水线（fork 同移植，不落盘）：文本相似（ASCII
  camelCase/分隔符切分 + CJK 连续串字符 bigram；token 重叠 0.25+0.15n 封顶
  0.7 / 归一全等 1.0 / 单 token 子串 0.75）+ 工作区信号（样本值命中 0.9 /
  原生列血缘传播 0.8 / 同名已采纳映射 0.65 / 术语概念亲和 ≤0.85 纯增益），
  每字段 Top5，score≥0.75 标 RECOMMENDED
- fork 属性候选池为共享词表+工作区属性；本项目共享词表未引入，候选池 =
  T14 工作区属性（candidateSource 相应标注）
- 原生列血缘信号 best-effort：血缘查询任何异常按无信号处理（fork 仅捕
  EntityNotFound；血缘为可选信号，异常不阻断推荐）
- 更新/删除仅主语向（T17 同律，Jena 6.2 拆两次 update）
"""

import re
import uuid
from datetime import datetime, timezone
from typing import Any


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

_STATUSES = ("DRAFT", "REVIEW", "ACCEPTED", "REJECTED")

_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    "PREFIX om: <https://kcloudy.ai/ontology/>\n"
    "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"
    "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n"
)

_CJK_RUN = re.compile(r"[㐀-䶿一-鿿豈-﫿]+")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tokens(value: str) -> set[str]:
    """相似度 token 集：ASCII 走 camelCase/分隔符切分（>1 字符）；CJK 连续串
    追加字符 bigram（单字串以自身入集）——中文标签/描述不经切分会塌缩为空集"""
    lower = re.sub(r"([a-z])([A-Z])", r"\1 \2", value).lower()
    tokens = {token for token in re.split(r"[^a-z0-9]+", lower) if len(token) > 1}
    for match in _CJK_RUN.finditer(value):
        run = match.group()
        if len(run) == 1:
            tokens.add(run)
        for index in range(len(run) - 1):
            tokens.add(run[index : index + 2])
    return tokens


def _normalize_tokens(value: str) -> str:
    return "".join(sorted(_tokens(value)))


def _humanize(value: str) -> str:
    parts = [
        part
        for part in re.sub(r"([a-z])([A-Z])", r"\1 \2", value)
        .replace("_", " ")
        .replace("-", " ")
        .split()
        if part
    ]
    return " ".join(part[0].upper() + part[1:] for part in parts)


def _name_similarity(left: str, right: str) -> bool:
    """两字段名共享至少一个 token"""
    return bool(_tokens(left) & _tokens(right))


def _scored_candidate(field: str, meaning: str, prop: dict[str, Any]) -> dict[str, Any]:
    """文本相似评分（fork scoredCandidate 同移植）"""
    prop_name = str(prop.get("name", ""))
    label = str(prop.get("label", ""))
    target = str(prop.get("uri", ""))
    field_tokens = _tokens(field + " " + meaning)
    prop_tokens = _tokens(prop_name + " " + label)
    overlap = field_tokens & prop_tokens
    normalized_field = _normalize_tokens(field)
    normalized_property = _normalize_tokens(prop_name)
    # 单 token 子串加成才可信："orderstatus" 含 "status" 是弱命中，
    # "apidocumentation" 含 "id" 是噪音（fork 注释同律）
    shorter = (
        normalized_field if len(normalized_field) <= len(normalized_property) else normalized_property
    )
    single_token_substring = (
        len(field_tokens) == 1
        and len(prop_tokens) == 1
        and len(shorter) >= 3
        and (
            normalized_field.startswith(normalized_property)
            or normalized_field.endswith(normalized_property)
            or normalized_property.startswith(normalized_field)
            or normalized_property.endswith(normalized_field)
        )
    )
    if normalized_field == normalized_property:
        score = 1.0
    elif single_token_substring:
        score = 0.75
    elif not overlap:
        score = 0.0
    else:
        score = min(0.7, 0.25 + 0.15 * len(overlap))
    candidate: dict[str, Any] = {
        "uri": target,
        "label": label if label and label != "null" else prop_name,
        "score": round(score, 2),
        "evidence": "name_similarity" if not overlap else "token_overlap",
        "recommended": score >= 0.75,
    }
    return candidate


def _apply_signals(
    candidate: dict[str, Any],
    prop: dict[str, Any],
    inputs: tuple[set[str], list[dict[str, Any]], str, dict[str, str], set[str]],
) -> None:
    """工作区信号融合（fork applySignals 同移植）：样本值命中 0.9 压制、
    原生列血缘 0.8、同名已采纳 0.65、术语概念亲和纯增益 ≤0.85（只升不降）。
    inputs = (sample_matched, accepted, field_name, matched_concepts, lineage_fields)"""
    sample_matched, accepted, field_name, matched_concepts, lineage_fields = inputs
    uri = str(prop.get("uri"))
    score = float(candidate["score"])
    evidence = [candidate.pop("evidence")]
    if uri in sample_matched:
        score = max(score, 0.9)
        evidence.append("sample_value_match")
    for mapping in accepted:
        if str(mapping.get("targetProperty")) != uri:
            continue
        source_field = str(mapping.get("sourceField"))
        if source_field in lineage_fields:
            score = max(score, 0.8)
            evidence.append(f"native_lineage:{source_field}")
        elif _name_similarity(field_name, source_field):
            score = max(score, 0.65)
            evidence.append(f"similar_accepted_mapping:{source_field}")
    prop_tokens = _tokens(str(prop.get("name", "")) + " " + str(prop.get("label", "")))
    if any(_tokens(label) & prop_tokens for label in matched_concepts.values()):
        score = max(score, min(max(score, 0.25) + 0.1, 0.85))
        evidence.append("glossary_concept")
    candidate["score"] = round(score, 2)
    candidate["evidence"] = evidence
    candidate["recommended"] = score >= 0.75


def _string_set(raw: Any) -> set[str]:
    if not isinstance(raw, (list, tuple, set)):
        return set()
    return {str(item) for item in raw if str(item).strip()}


def _mapping_triples(resource_uri: str, item: dict[str, Any]) -> str:
    lines = [
        "rdf:type om:FieldMapping",
        'om:workspaceKind "MAPPING"',
        f'om:workspaceId "{_escape(item["id"])}"',
        f'om:sourceField "{_escape(item["sourceField"])}"',
        f'om:targetProperty <{item["targetProperty"]}>',
        f'om:status "{item["status"]}"',
        f"om:version {int(item['version'])}",
        f'om:updatedAt "{item["updatedAt"]}"^^xsd:dateTime',
    ]
    if item.get("sourceType"):
        lines.append(f'om:sourceType "{_escape(item["sourceType"])}"')
    if item.get("confidence") is not None:
        lines.append(f'om:confidence "{item["confidence"]}"')
    if item.get("createdBy"):
        lines.append(f'om:createdBy "{_escape(item["createdBy"])}"')
    if item.get("createdAt"):
        lines.append(f'om:createdAt "{item["createdAt"]}"^^xsd:dateTime')
    if item.get("reviewedBy"):
        lines.append(f'om:reviewedBy "{_escape(item["reviewedBy"])}"')
    if item.get("reviewedAt"):
        lines.append(f'om:reviewedAt "{item["reviewedAt"]}"^^xsd:dateTime')
    if item.get("reviewComment"):
        lines.append(f'om:reviewComment "{_escape(item["reviewComment"])}"')
    return f"<{resource_uri}> " + " ;\n".join(lines) + " ."


class OntologyMappingService:
    """字段→本体属性映射 CRUD + suggest 推荐 on 工作区图"""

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
        """主体域删旧插新（仅主语向；两次 update 拆请求——Jena 6.2 缺陷同前）"""
        graph = self._graph()
        fuseki = self._fuseki()
        await fuseki.update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )
        await fuseki.update(f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{triples}\n}} }}")

    async def _remove_subject(self, resource_uri: str) -> None:
        graph = self._graph()
        await self._fuseki().update(
            f"{_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{resource_uri}> ?p ?o }} }}"
        )

    # ---------- CRUD ----------

    async def list_mappings(self, search: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        graph = self._graph()
        filters = (
            f'\n    FILTER(CONTAINS(LCASE(STR(?field)), LCASE("{_escape(search)}"))'
            f' || CONTAINS(LCASE(STR(?property)), LCASE("{_escape(search)}")))'
            if search
            else ""
        )
        rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT ?res ?id ?field ?property ?sourceType ?confidence ?status ?version ?updatedAt\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    ?res om:workspaceKind "MAPPING" ;\n'
            "         om:workspaceId ?id ;\n"
            "         om:sourceField ?field ;\n"
            "         om:targetProperty ?property .\n"
            "    OPTIONAL { ?res om:sourceType ?sourceType }\n"
            "    OPTIONAL { ?res om:confidence ?confidence }\n"
            "    OPTIONAL { ?res om:status ?status }\n"
            "    OPTIONAL { ?res om:version ?version }\n"
            "    OPTIONAL { ?res om:updatedAt ?updatedAt }"
            f"{filters}\n"
            "  }\n"
            "}\n"
            "ORDER BY DESC(?updatedAt)\n"
            f"LIMIT {int(limit)}"
        )
        return [self._row_to_item(row) for row in rows]

    async def get_mapping(self, mapping_id: str) -> dict[str, Any]:
        _validate_id(mapping_id)
        graph = self._graph()
        rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT ?res ?id ?field ?property ?sourceType ?confidence ?status ?version ?updatedAt "
            "?createdBy ?createdAt ?reviewedBy ?reviewedAt ?reviewComment\n"
            "WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    ?res om:workspaceKind "MAPPING" ;\n'
            "         om:workspaceId ?id ;\n"
            "         om:sourceField ?field ;\n"
            "         om:targetProperty ?property .\n"
            f'    FILTER(?id = "{_escape(mapping_id)}")\n'
            "    OPTIONAL { ?res om:sourceType ?sourceType }\n"
            "    OPTIONAL { ?res om:confidence ?confidence }\n"
            "    OPTIONAL { ?res om:status ?status }\n"
            "    OPTIONAL { ?res om:version ?version }\n"
            "    OPTIONAL { ?res om:updatedAt ?updatedAt }\n"
            "    OPTIONAL { ?res om:createdBy ?createdBy }\n"
            "    OPTIONAL { ?res om:createdAt ?createdAt }\n"
            "    OPTIONAL { ?res om:reviewedBy ?reviewedBy }\n"
            "    OPTIONAL { ?res om:reviewedAt ?reviewedAt }\n"
            "    OPTIONAL { ?res om:reviewComment ?reviewComment }\n"
            "  }\n"
            "}"
        )
        if not rows:
            raise EntityNotFoundError(f"映射不存在: {mapping_id}")
        return self._row_to_item(rows[0])

    async def create_mapping(self, data: dict[str, Any], operator_id: str | None = None) -> dict[str, Any]:
        item = await self._validated_item(data, mapping_id=None)
        item["id"] = str(uuid.uuid4())
        item["version"] = 1
        item["updatedAt"] = _now()
        if operator_id:
            item["createdBy"] = operator_id
            item["createdAt"] = item["updatedAt"]
        graph = self._graph()
        body = _mapping_triples(RESOURCE_BASE + item["id"], item)
        await self._fuseki().update(
            f"{_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n{body}\n}} }}"
        )
        await self._record_revision("create", item, operator_id)
        return await self.get_mapping(item["id"])

    async def update_mapping(
        self, mapping_id: str, data: dict[str, Any], operator_id: str | None = None
    ) -> dict[str, Any]:
        current = await self.get_mapping(mapping_id)
        expected = data.get("expectedVersion")
        if expected is not None and int(expected) != current["version"]:
            raise EntityConflictError(
                f"版本冲突: 期望 v{expected}，当前 v{current['version']}"
            )
        item = await self._validated_item(data, mapping_id=mapping_id)
        item["id"] = mapping_id
        item["version"] = current["version"] + 1
        item["updatedAt"] = _now()
        # 主语整体重写会抹掉创建/审核谓词：既有创建与审核信息随写回带（历史不灭）
        for key in ("createdBy", "createdAt", "reviewedBy", "reviewedAt", "reviewComment"):
            if current.get(key) is not None:
                item[key] = current[key]
        await self._replace_subject(
            RESOURCE_BASE + mapping_id, _mapping_triples(RESOURCE_BASE + mapping_id, item)
        )
        await self._record_revision("update", item, operator_id)
        return await self.get_mapping(mapping_id)

    async def review_mapping(
        self,
        mapping_id: str,
        decision: str,
        comment: str | None = None,
        expected_version: int | None = None,
        operator_id: str | None = None,
    ) -> dict[str, Any]:
        """审核动作：ACCEPTED 采纳 / REJECTED 驳回（意见必填），版本校验后写状态与审核谓词"""
        normalized = str(decision or "").strip().upper()
        if normalized not in ("ACCEPTED", "REJECTED"):
            raise EntityValidationError("decision 须为 ACCEPTED/REJECTED")
        if normalized == "REJECTED" and not (comment or "").strip():
            raise EntityValidationError("驳回必须填写审核意见")
        current = await self.get_mapping(mapping_id)
        if expected_version is not None and int(expected_version) != current["version"]:
            raise EntityConflictError(
                f"版本冲突: 期望 v{expected_version}，当前 v{current['version']}"
            )
        item = {key: current[key] for key in current}
        item["status"] = normalized
        item["version"] = current["version"] + 1
        item["updatedAt"] = _now()
        if operator_id:
            item["reviewedBy"] = operator_id
        item["reviewedAt"] = _now()
        if (comment or "").strip():
            item["reviewComment"] = comment.strip()
        await self._replace_subject(
            RESOURCE_BASE + mapping_id, _mapping_triples(RESOURCE_BASE + mapping_id, item)
        )
        await self._record_revision("review", item, operator_id, comment=comment)
        return await self.get_mapping(mapping_id)

    async def delete_mapping(self, mapping_id: str, operator_id: str | None = None) -> None:
        current = await self.get_mapping(mapping_id)
        await self._record_revision("delete", current, operator_id)
        await self._remove_subject(RESOURCE_BASE + mapping_id)

    async def _record_revision(
        self,
        action: str,
        item: dict[str, Any],
        operator_id: str | None,
        comment: str | None = None,
    ) -> None:
        """记修订（尽力而为）：失败告警不回滚主操作（修订为附属审计面）"""
        from ontology.services.workspace.mapping_governance_service import (
            record_mapping_revision,
        )

        snapshot = {key: value for key, value in item.items() if key != "uri"}
        await record_mapping_revision(
            mapping_id=str(item["id"]),
            action=action,
            version=int(item["version"]),
            snapshot=snapshot,
            operator_id=operator_id,
            comment=comment,
        )

    # ---------- suggest 推荐流水线 ----------

    async def suggest_mappings(
        self, session: Any, data: dict[str, Any]
    ) -> dict[str, Any]:
        """确定性推荐（fork suggest 同移植，不落盘）：候选池+信号评分，每字段 Top5"""
        raw_fields = data.get("fields") or []
        fields = [
            raw if isinstance(raw, dict) else {"name": str(raw)} for raw in raw_fields if raw is not None
        ]
        if not fields:
            raise EntityValidationError("fields 不能为空：至少提供一个字段")
        properties = await self._property_universe()
        accepted = [
            mapping
            for mapping in await self.list_mappings(limit=1000)
            if str(mapping.get("status") or "").upper() == "ACCEPTED"
        ]
        property_uris = {str(prop["uri"]) for prop in properties}
        suggestions: list[dict[str, Any]] = []
        for field in fields:
            name = str(field.get("name", "")).strip()
            if not name:
                raise EntityValidationError("「字段名」不能为空")
            description = str(field.get("description", "")).strip()
            meaning = description or _humanize(name)
            source_type = str(field.get("dataType") or field.get("sourceType") or "")
            samples = _string_set(field.get("samples"))
            glossary_terms = _string_set(field.get("glossaryTerms"))
            inputs = (
                await self._sample_matches(samples, property_uris),
                accepted,
                name,
                await self._matching_concepts(glossary_terms),
                await self._native_lineage_fields(session, name),
            )
            candidates = []
            for prop in properties:
                candidate = _scored_candidate(name, meaning, prop)
                _apply_signals(candidate, prop, inputs)
                if candidate["score"] > 0:
                    candidates.append(candidate)
            candidates.sort(key=lambda c: (-c["score"], str(c["uri"])))
            item: dict[str, Any] = {"field": name, "meaning": meaning}
            if source_type:
                item["sourceType"] = source_type
            if inputs[3]:
                item["matchedConcepts"] = inputs[3]
            item["candidates"] = candidates[:5]
            suggestions.append(item)
        return {
            "suggestions": suggestions,
            "candidateSource": "WORKSPACE_MODEL_PROPERTIES+WORKSPACE_SIGNALS",
            "persisted": False,
        }

    # ---------- 校验 ----------

    async def _validated_item(self, data: dict[str, Any], mapping_id: str | None) -> dict[str, Any]:
        source_field = _require_text(data.get("sourceField"), "sourceField")
        target_property = _require_text(data.get("targetProperty"), "targetProperty")
        canonical = to_reference(target_property)
        status = str(data.get("status") or "DRAFT").strip().upper()
        if status not in _STATUSES:
            raise EntityValidationError("status 须为 DRAFT/REVIEW/ACCEPTED/REJECTED")
        confidence = data.get("confidence")
        if confidence is not None:
            confidence = float(confidence)
        await self._resolve_target_property(canonical)
        await self._check_conflict(mapping_id, source_field, canonical)
        item: dict[str, Any] = {
            "sourceField": source_field,
            "targetProperty": canonical,
            "status": status,
            "sourceType": (str(data.get("sourceType")).strip() or None)
            if data.get("sourceType") is not None
            else None,
            "confidence": confidence,
        }
        return item

    async def _resolve_target_property(self, canonical: str) -> None:
        for prop in await self._property_universe():
            if str(prop.get("uri")) == canonical:
                return
        raise EntityValidationError(f"未知本体属性: {canonical}")

    async def _check_conflict(
        self, mapping_id: str | None, source_field: str, canonical: str
    ) -> None:
        """同字段非 REJECTED 映射指向不同目标 → 400（fork validateMapping 同律，
        目标相同视为幂等重写放行；REJECTED 不构成占用）"""
        for mapping in await self.list_mappings(limit=1000):
            if mapping_id and mapping_id == mapping.get("id"):
                continue
            if str(mapping.get("status") or "").upper() == "REJECTED":
                continue
            if source_field == mapping.get("sourceField") and str(mapping.get("targetProperty")) != canonical:
                raise EntityValidationError(
                    f"MAPPING_CONFLICT: 字段「{source_field}」已映射到 {mapping.get('targetProperty')}"
                )

    # ---------- 内部 ----------

    async def _property_universe(self) -> list[dict[str, Any]]:
        """候选属性池：本项目共享词表未引入，取 T14 工作区属性"""
        from ontology.services.workspace.model_service import ontology_model_service

        return await ontology_model_service.list_properties()

    async def _sample_matches(self, samples: set[str], property_uris: set[str]) -> set[str]:
        """值等于任一样本的工作区属性 URI（个体/实例值证据）"""
        if not samples:
            return set()
        graph = self._graph()
        values = " ".join('"' + _escape(sample) + '"' for sample in sorted(samples))
        rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT DISTINCT ?p WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            "    ?s ?p ?v .\n"
            f"    VALUES ?sample {{ {values} }}\n"
            "    FILTER(STR(?v) = ?sample)\n"
            "  }\n"
            "}"
        )
        return {row["p"]["value"] for row in rows if row["p"]["value"] in property_uris}

    async def _matching_concepts(self, glossary_terms: set[str]) -> dict[str, str]:
        """prefLabel/altLabel 与术语共享 token 的 SKOS 概念（T17 概念图适配）"""
        matched: dict[str, str] = {}
        term_tokens: set[str] = set()
        for term in glossary_terms:
            term_tokens |= _tokens(term)
        if not term_tokens:
            return matched
        graph = self._graph()
        rows = await self._query_rows(
            f"{_PREFIXES}"
            "SELECT ?c ?label WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            '    { ?c om:workspaceKind "CONCEPT" ; skos:prefLabel ?label }\n'
            '    UNION\n'
            '    { ?c om:workspaceKind "CONCEPT" ; skos:altLabel ?label }\n'
            "  }\n"
            "}"
        )
        for row in rows:
            label = row["label"]["value"]
            if _tokens(label) & term_tokens:
                matched.setdefault(row["c"]["value"], label)
        return matched

    async def _native_lineage_fields(self, session: Any, source_field: str) -> set[str]:
        """原生列血缘连通字段（OM 列血缘存于表级边）：best-effort，任何异常
        按无信号处理（fork 仅捕 EntityNotFound；血缘信号不阻断推荐）"""
        from ontology.services.lineage.lineage_service import lineage_service

        last_dot = source_field.rfind(".")
        if last_dot <= 0:
            return set()
        table_fqn = source_field[:last_dot]
        try:
            graph = await lineage_service.get_lineage(
                session, collection="tables", ref=table_fqn, direction="both", depth=1
            )
        except Exception:
            return set()
        result: set[str] = set()
        for edge in graph.get("edges", []):
            for column in (edge.get("edgeJson") or {}).get("columnsLineage") or []:
                from_columns = column.get("fromColumns") or []
                to_column = column.get("toColumn")
                if to_column == source_field:
                    result.update(from_columns)
                elif to_column and source_field in from_columns:
                    result.add(to_column)
        return result

    @staticmethod
    def _row_to_item(row: dict[str, Any]) -> dict[str, Any]:
        property_uri = row["property"]["value"]
        return {
            "id": row["id"]["value"],
            "uri": row["res"]["value"],
            "sourceField": row["field"]["value"],
            "targetProperty": property_uri,
            "targetPropertyId": _display_reference(property_uri),
            "sourceType": row["sourceType"]["value"] if row.get("sourceType") else None,
            # om:confidence 落图是字符串字面量，出站转数值——前端 confidence.toFixed(2) 需 number
            "confidence": float(row["confidence"]["value"]) if row.get("confidence") else None,
            "status": row["status"]["value"] if row.get("status") else "DRAFT",
            "version": int(row["version"]["value"]) if row.get("version") else 1,
            "updatedAt": row["updatedAt"]["value"] if row.get("updatedAt") else None,
            "createdBy": row["createdBy"]["value"] if row.get("createdBy") else None,
            "createdAt": row["createdAt"]["value"] if row.get("createdAt") else None,
            "reviewedBy": row["reviewedBy"]["value"] if row.get("reviewedBy") else None,
            "reviewedAt": row["reviewedAt"]["value"] if row.get("reviewedAt") else None,
            "reviewComment": row["reviewComment"]["value"] if row.get("reviewComment") else None,
        }


ontology_mapping_service = OntologyMappingService()
