"""能力问题（CQ）服务（双中心批 G，精简 fork OntologyCompetencyService）

问题定义以 cqPayload JSON 字面量整存于应用 CQ store 图（workspace 图 +
"-cq-store" 后缀）；save 乐观版本 + 上限 1000。

双模式（差异补齐批 E）：有 kind 为结构化问题（list/filter/relationship，
含 operator 过滤与 assertion 判定），仅 sparql 为 legacy SPARQL 模式（保留
执行路径，不参与结构化统计与导出）。结构化运行判定产出
passed/failed/blocked/error + results/evidence/missing/unexpected；run 记录
带内容指纹（排序 N-Triples SHA-256，上限 5 万条），供前端 stale 比对。
"""

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.model_service import _escape
from ontology.services.workspace.graph_naming import current_workspace_graph

_CQ_PREFIXES = "PREFIX om: <https://kcloudy.ai/ontology/>\n"
MAX_QUESTIONS = 1000
STORE_SUFFIX = "-cq-store"
OPERATORS = ("eq", "neq", "contains", "gt", "gte", "lt", "lte", "exists", "missing")
NUMERIC_OPERATORS = ("gt", "gte", "lt", "lte")
ASSERTIONS = ("nonempty", "empty", "count", "exact")
KINDS = ("list", "filter", "relationship")
FINGERPRINT_TRIPLE_LIMIT = 50000
CONTEXT_LIST_LIMIT = 5000
EVIDENCE_LIMIT = 100
OM_PROP_PREFIX = "https://kcloudy.ai/ontology/prop."
# URI 安全校验：classUri/propertyUri 直拼 IRI，禁空白/尖括号/花括号/引号等（防 IRI 闭合注入）
_URI_SAFE_RE = re.compile(r"""^[^\s<>"{}|^`\\]+$""")
_FROM_RE = re.compile(r"\bFROM\b", re.I)


def _validate_uri_safety(value: str, field: str) -> None:
    """URI 安全校验：直拼 IRI 的字段禁空白/尖括号/花括号/引号/反斜杠（防 IRI 闭合注入）"""
    if not _URI_SAFE_RE.match(value):
        raise EntityValidationError(
            f'{field} 含非法字符（禁空白/尖括号/花括号/引号/反斜杠）: {value!r}'
        )


def _cq_store_graph() -> str:
    return current_workspace_graph() + STORE_SUFFIX


class OntologyCompetencyService:
    """能力问题：CRUD（payload JSON 整存）/run（关联 SPARQL 执行）/context"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    # ---------- 问题 CRUD ----------

    async def list_questions(self) -> list[dict[str, Any]]:
        rows = await self._payload_rows("QUESTION", None)
        items = [self._normalize_mode(json.loads(row["payload"]["value"])) for row in rows if row.get("payload")]
        return sorted(items, key=lambda q: str(q.get("updatedAt") or ""), reverse=True)

    async def get_question(self, question_id: str) -> dict[str, Any]:
        payload = await self._load_payload("QUESTION", question_id)
        if payload is None:
            raise EntityNotFoundError(f"能力问题不存在: {question_id}")
        return self._normalize_mode(payload)

    async def save_question(self, data: dict[str, Any], question_id: str | None = None) -> dict[str, Any]:
        previous = None
        if question_id is not None:
            previous = await self._load_payload("QUESTION", question_id)
            if previous is None:
                raise EntityNotFoundError(f"能力问题不存在: {question_id}")
            expected = data.get("expectedVersion")
            if expected is None or int(expected) != int(previous.get("version", 0)):
                raise EntityConflictError(
                    f"VERSION_CONFLICT: 问题已被修改，当前 v{previous.get('version')}，请求基于 v{expected}"
                )
        else:
            if len(await self.list_questions()) >= MAX_QUESTIONS:
                raise EntityValidationError(f"每个应用最多支持 {MAX_QUESTIONS} 个能力问题")
        question = self._build_question(data, question_id, previous)
        if previous and previous.get("latestRun"):
            question["latestRun"] = previous["latestRun"]
        await self._replace_record("QUESTION", question["id"], question)
        return question

    async def delete_question(self, question_id: str) -> None:
        await self.get_question(question_id)
        await self._delete_record("QUESTION", question_id)

    def _build_question(
        self, data: dict[str, Any], question_id: str | None, previous: dict[str, Any] | None
    ) -> dict[str, Any]:
        """保存模型构造：有 kind 为结构化（E1 边界校验），仅 sparql 为 legacy"""
        kind = (data.get("kind") or "").strip() or None
        sparql_text = (data.get("sparql") or "").strip() or None
        question: dict[str, Any] = {
            "id": question_id or str(uuid.uuid4()),
            "name": (data.get("name") or "").strip() or "未命名能力问题",
            "description": (data.get("description") or "").strip() or None,
            "appId": "default",
            "version": (int(previous.get("version", 0)) + 1) if previous else 1,
            "updatedAt": datetime.now(timezone.utc).isoformat(),
            "purpose": (data.get("purpose") or "").strip() or None,
            "required": bool(data.get("required")),
        }
        if kind:
            self._validate_structured(data, kind)
            question.update(
                {
                    "mode": "STRUCTURED",
                    "kind": kind,
                    "classUri": (data.get("classUri") or "").strip(),
                    "propertyUri": (data.get("propertyUri") or "").strip() or None,
                    "operator": (data.get("operator") or "").strip() or None,
                    "value": data.get("value"),
                    "assertion": (data.get("assertion") or "nonempty"),
                    "expectedCount": data.get("expectedCount"),
                    "expected": data.get("expected"),
                    "sparql": sparql_text,
                }
            )
        else:
            if not sparql_text:
                raise EntityValidationError("sparql 不能为空：能力问题须关联验证查询（或提供结构化 kind）")
            question.update({"mode": "SPARQL", "sparql": sparql_text, "expected": data.get("expected")})
        return question

    @staticmethod
    def _validate_structured(data: dict[str, Any], kind: str) -> None:
        if kind not in KINDS:
            raise EntityValidationError(f"kind 须为 list/filter/relationship，收到: {kind}")
        class_uri = (data.get("classUri") or "").strip()
        if not class_uri:
            raise EntityValidationError("classUri 不能为空：结构化问题须指定目标类")
        _validate_uri_safety(class_uri, "classUri")
        property_uri = (data.get("propertyUri") or "").strip()
        if kind != "list" and not property_uri:
            raise EntityValidationError(f"propertyUri 不能为空：{kind} 问题须指定属性")
        if property_uri:
            _validate_uri_safety(property_uri, "propertyUri")
        operator = (data.get("operator") or "").strip() or None
        if kind == "filter" and not operator:
            raise EntityValidationError("operator 不能为空：filter 问题须指定过滤算子")
        if operator and operator not in OPERATORS:
            raise EntityValidationError(f"operator 不支持: {operator}（{', '.join(OPERATORS)}）")
        value = data.get("value")
        if operator in ("exists", "missing"):
            value = None
        elif operator:
            if value is None or not str(value).strip():
                raise EntityValidationError(f"operator={operator} 须提供 value")
            if operator in NUMERIC_OPERATORS:
                try:
                    float(str(value).strip())
                except ValueError as error:
                    raise EntityValidationError(f"operator={operator} 的 value 须为可解析数字") from error
        assertion = (data.get("assertion") or "nonempty")
        if assertion not in ASSERTIONS:
            raise EntityValidationError(f"assertion 须为 {'/'.join(ASSERTIONS)}，收到: {assertion}")
        if kind == "relationship" and assertion == "count" and data.get("expectedCount") is None:
            raise EntityValidationError("assertion=count 须提供 expectedCount（0-5000）")
        expected = data.get("expected")
        if assertion == "exact":
            if not isinstance(expected, list) or not expected:
                raise EntityValidationError("assertion=exact 须提供非空 expected URI 列表")
            if len(expected) > 5000:
                raise EntityValidationError("expected 上限 5000 项")

    # ---------- 运行 ----------

    async def run_question(self, question_id: str) -> dict[str, Any]:
        question = await self.get_question(question_id)
        graph = current_workspace_graph()
        mode = question.get("mode") or ("STRUCTURED" if question.get("kind") else "SPARQL")
        run: dict[str, Any] = {
            "id": str(uuid.uuid4()),
            "questionId": question_id,
            "appId": "default",
            "questionVersion": question.get("version"),
            "mode": mode,
            "definition": {"name": question.get("name"), "sparql": question.get("sparql")},
            "at": datetime.now(timezone.utc).isoformat(),
            "graph": graph,
            "actual": [],
            "results": [],
            "evidence": [],
        }
        try:
            run["fingerprint"] = await self._content_fingerprint(graph)
        except Exception as exc:  # noqa: BLE001 指纹失败同样落 RUN（超上限指引发可见）
            run["fingerprint"] = None
            run["status"] = "error"
            run["passed"] = None
            run["explanation"] = f"上下文指纹计算失败: {exc}"[:500]
            run["latestRun"] = self._latest_entry(run)
            await self._replace_record("RUN", run["id"], run, parent_id=question_id)
            question["latestRun"] = run["latestRun"]
            await self._replace_record("QUESTION", question_id, question)
            return run
        if mode == "STRUCTURED":
            await self._run_structured(question, graph, run)
        else:
            await self._run_legacy_sparql(question, graph, run)
        run["latestRun"] = self._latest_entry(run)
        await self._replace_record("RUN", run["id"], run, parent_id=question_id)
        # 更新问题 latestRun
        question["latestRun"] = run["latestRun"]
        await self._replace_record("QUESTION", question_id, question)
        return run

    @staticmethod
    def _latest_entry(run: dict[str, Any]) -> dict[str, Any]:
        return {
            "at": run["at"],
            "mode": run.get("mode"),
            "status": run.get("status"),
            "passed": run.get("passed"),
            "rowCount": run.get("rowCount", 0),
            "fingerprint": run.get("fingerprint"),
            "questionVersion": run.get("questionVersion"),
            "error": run.get("error"),
        }

    async def _run_legacy_sparql(self, question: dict[str, Any], graph: str, run: dict[str, Any]) -> None:
        """legacy SPARQL 模式：FROM 钉图执行，返回 rowCount/error，不做结构化判定"""
        try:
            # 审查发现④：数据集级端点 + unionDefaultGraph 会让裸 SELECT 跨应用/
            # 跨租户外泄——注入 FROM 钉在工作区图（rule_service 同律）；自带 FROM
            # 的查询拒绝（用户自定义图集不被覆盖）
            if _FROM_RE.search(question["sparql"]):
                raise EntityValidationError("验证查询不允许包含 FROM 子句（图集由服务端钉定）")
            sparql = question["sparql"] + f"\nFROM <{graph}>"
            data = await self._fuseki().query(sparql)
            bindings = data.get("results", {}).get("bindings", [])
            run["actual"] = [
                {key: cell.get("value") for key, cell in row.items()} for row in bindings[:100]
            ]
            run["rowCount"] = len(bindings)
            run["status"] = "completed"
            run["passed"] = None
        except Exception as exc:  # noqa: BLE001 执行失败同样落 RUN 记录（失败可追查）
            run["error"] = f"{type(exc).__name__}: {exc}"[:500]
            run["status"] = "error"
            run["passed"] = None

    async def history(self, question_id: str) -> list[dict[str, Any]]:
        await self.get_question(question_id)
        rows = await self._payload_rows("RUN", question_id)
        runs = [json.loads(row["payload"]["value"]) for row in rows if row.get("payload")]
        return sorted(runs, key=lambda r: str(r.get("at") or ""), reverse=True)[:20]

    # ---------- 上下文 ----------

    async def context(self) -> dict[str, Any]:
        graph = current_workspace_graph()
        counts = await self._kind_counts(graph)
        return {
            "graph": graph,
            "fingerprint": await self._content_fingerprint(graph),
            "counts": counts,
            "maxResults": 100,
            "classes": await self._kind_list(graph, "CLASS"),
            "properties": await self._kind_list(graph, "PROPERTY", with_type=True),
            "individuals": await self._kind_list(graph, "INDIVIDUAL"),
        }

    async def _content_fingerprint(self, graph: str) -> str:
        """内容指纹：全图三元组排序后 SHA-256（解决计数相同但内容已变的过期漏判）"""
        count_rows = await self._query_rows(
            f"{_CQ_PREFIXES}SELECT (COUNT(*) AS {chr(63)}count) WHERE {{ GRAPH <{graph}> {{ {chr(63)}s {chr(63)}p {chr(63)}o }} }}"
        )
        total = int(count_rows[0]["count"]["value"]) if count_rows else 0
        if total > FINGERPRINT_TRIPLE_LIMIT:
            raise EntityValidationError(
                f"工作区图三元组数（{total}）超过指纹上限 {FINGERPRINT_TRIPLE_LIMIT}，无法生成上下文"
            )
        data = await self._fuseki().query(
            f"{_CQ_PREFIXES}SELECT {chr(63)}s {chr(63)}p {chr(63)}o WHERE {{ GRAPH <{graph}> {{ {chr(63)}s {chr(63)}p {chr(63)}o }} }}"
        )
        lines = sorted(
            f'{row["s"]["value"]}|{row["p"]["value"]}|{row["o"]["value"]}'
            for row in data.get("results", {}).get("bindings", [])
        )
        return hashlib.sha256(("\n").join(lines).encode()).hexdigest()

    async def _kind_list(self, graph: str, kind: str, with_type: bool = False) -> list[dict[str, Any]]:
        """工作区类目清单（上下文弹窗选择源，上限 5000）"""
        type_var = " ?propertyType" if with_type else ""
        NL = chr(10)
        type_var = " ?propertyType" if with_type else ""
        type_line = (" ;" + NL + "         om:propertyType ?propertyType") if with_type else ""
        sparql = (
            _CQ_PREFIXES
            + "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>"
            + "SELECT ?res ?id ?name ?label" + type_var + " WHERE {" + NL
            + "  GRAPH <" + graph + "> {" + NL
            + '    ?res om:workspaceKind "' + kind + '" ;' + NL
            + "         om:workspaceId ?id ;" + NL
            + "         om:name ?name ;" + NL
            + "         rdfs:label ?label"
            + type_line + " ." + NL
            + "  }" + NL
            + "}" + NL
            + "ORDER BY ?name" + NL
            + "LIMIT " + str(CONTEXT_LIST_LIMIT)
        )
        rows = await self._query_rows(sparql)
        items: list[dict[str, Any]] = []
        for row in rows:
            item = {
                "uri": row["res"]["value"],
                "id": row["id"]["value"],
                "name": row["name"]["value"],
                "label": row["label"]["value"],
            }
            if with_type:
                item["propertyType"] = row["propertyType"]["value"] if row.get("propertyType") else "DATATYPE"
            items.append(item)
        return items

    # ---------- 结构化运行（差异补齐批 E） ----------

    async def _run_structured(self, question: dict[str, Any], graph: str, run: dict[str, Any]) -> None:
        """结构化求值：类闭包 → 实例收窄 → operator 过滤 → assertion 判定。
        模型缺项置 blocked（不判失败）；异常置 error。"""
        kind = question["kind"]
        class_uri = question["classUri"]
        try:
            if not await self._class_exists(graph, class_uri):
                run.update(status="blocked", passed=None,
                           explanation=f"类不存在: {class_uri}（请先在工作区建模该类）")
                return
            prop_full = None
            if kind != "list":
                prop = await self._property_info(graph, question["propertyUri"])
                if prop is None:
                    run.update(status="blocked", passed=None,
                               explanation=f"属性不存在: {question['propertyUri']}（请先在工作区建模该属性）")
                    return
                if kind == "relationship" and prop["propertyType"] != "OBJECT":
                    run.update(status="blocked", passed=None,
                               explanation="relationship 问题要求对象属性（OBJECT）")
                    return
                prop_full = OM_PROP_PREFIX + prop["name"]
            rows = await self._collect_rows(graph, class_uri, kind, prop_full)
            if kind == "filter":
                rows = self._evaluate_operator(rows, question["operator"], str(question.get("value") or ""))
            if kind == "relationship":
                rows = [row for row in rows if row["valueIsUri"]]
            if kind == "filter":
                # 多值属性：一实例多匹配行按实例去重（任一取值命中即计入一次）
                seen_uris: set[str] = set()
                deduped = []
                for row in rows:
                    if row["uri"] not in seen_uris:
                        seen_uris.add(row["uri"])
                        deduped.append(row)
                rows = deduped
            assertion = question.get("assertion") or "nonempty"
            actual = [row["value"] for row in rows] if kind == "relationship" else [row["uri"] for row in rows]
            passed, missing, unexpected = self._judge_assertion(assertion, actual, question)
            results = [
                {
                    "uri": row["uri"],
                    "label": row["name"],
                    "businessKey": row["businessKey"],
                    **({"value": row["value"]} if kind != "list" else {}),
                }
                for row in rows[:1000]
            ]
            evidence = results[:EVIDENCE_LIMIT]
            run.update(
                status="passed" if passed else "failed",
                passed=passed,
                rowCount=len(rows),
                actual=actual[:1000],
                results=results,
                evidence=evidence,
                evidenceLimited=len(results) > EVIDENCE_LIMIT,
            )
            if missing is not None:
                run["missing"] = missing
                run["unexpected"] = unexpected
        except Exception as exc:  # noqa: BLE001 执行失败落 RUN 可追查
            run.update(status="error", passed=None,
                       error=f"{type(exc).__name__}: {exc}"[:500])

    async def _class_exists(self, graph: str, class_uri: str) -> bool:
        sparql = (
            _CQ_PREFIXES
            + "ASK WHERE { GRAPH <" + graph + "> { <" + class_uri + '> om:workspaceKind "' + "CLASS" + '" } }'
        )
        data = await self._fuseki().query(sparql)
        return bool(data.get("boolean"))

    async def _property_info(self, graph: str, property_uri: str) -> dict[str, str] | None:
        sparql = (
            _CQ_PREFIXES
            + "SELECT ?name ?propertyType WHERE {"
            + " GRAPH <" + graph + "> { <" + property_uri + '> om:workspaceKind "PROPERTY" ;'
            + " om:name ?name ."
            + " OPTIONAL { <" + property_uri + "> om:propertyType ?propertyType } } }"
        )
        rows = await self._query_rows(sparql)
        if not rows:
            return None
        return {
            "name": rows[0]["name"]["value"],
            "propertyType": rows[0]["propertyType"]["value"] if rows[0].get("propertyType") else "DATATYPE",
        }

    async def _collect_rows(
        self, graph: str, class_uri: str, kind: str, prop_full: str | None
    ) -> list[dict[str, Any]]:
        """类闭包实例收集：rdf:type 经 rdfs:subClassOf* 命中闭包；kind=list 不取属性"""
        NL = chr(10)
        sparql = (
            _CQ_PREFIXES
            + "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>"
            + NL + "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>"
            + NL + "SELECT ?res ?name ?businessKey ?value WHERE {"
            + NL + "  GRAPH <" + graph + "> {"
            + NL + '    ?res om:workspaceKind ' + chr(34) + "INDIVIDUAL" + chr(34) + ' ;'
            + NL + "         om:name ?name ;"
            + NL + "         rdf:type ?c ."
            + NL + "    ?c rdfs:subClassOf* <" + class_uri + "> ."
            + NL + "    OPTIONAL { ?res om:businessKey ?businessKey }"
        )
        if prop_full:
            sparql += (
                NL + "    OPTIONAL { ?res ?p ?value . FILTER(?p = <" + prop_full + ">) }"
            )
        sparql += NL + "  }" + NL + "}" + NL + "LIMIT 5000"
        data = await self._fuseki().query(sparql)
        rows: list[dict[str, Any]] = []
        for row in data.get("results", {}).get("bindings", []):
            value_node = row.get("value")
            rows.append(
                {
                    "uri": row["res"]["value"],
                    "name": row["name"]["value"],
                    "businessKey": row["businessKey"]["value"] if row.get("businessKey") else None,
                    "value": value_node["value"] if value_node else None,
                    "valueIsUri": bool(value_node) and value_node.get("type") == "uri",
                }
            )
        return rows

    @staticmethod
    def _evaluate_operator(
        rows: list[dict[str, Any]], operator: str, value: str
    ) -> list[dict[str, Any]]:
        """operator 过滤（属性缺失行仅 exists/missing 可命中；数值算子要求两侧可解析）"""

        def numeric(raw: Any) -> float | None:
            try:
                return float(str(raw))
            except (TypeError, ValueError):
                return None

        matched: list[dict[str, Any]] = []
        for row in rows:
            cell = row["value"]
            if operator == "exists":
                keep = cell is not None
            elif operator == "missing":
                keep = cell is None
            elif cell is None:
                keep = False
            elif operator == "eq":
                keep = str(cell) == value
            elif operator == "neq":
                keep = str(cell) != value
            elif operator == "contains":
                keep = value.lower() in str(cell).lower()
            else:
                left, right = numeric(cell), numeric(value)
                if left is None or right is None:
                    keep = False
                elif operator == "gt":
                    keep = left > right
                elif operator == "gte":
                    keep = left >= right
                elif operator == "lt":
                    keep = left < right
                else:
                    keep = left <= right
            if keep:
                matched.append(row)
        return matched

    @staticmethod
    def _judge_assertion(
        assertion: str, actual: list[str], question: dict[str, Any]
    ) -> tuple[bool, list[str] | None, list[str] | None]:
        """断言判定；exact 额外产出 missing/unexpected"""
        if assertion == "nonempty":
            return len(actual) > 0, None, None
        if assertion == "empty":
            return len(actual) == 0, None, None
        if assertion == "count":
            expected_count = int(question.get("expectedCount") or 0)
            return len(actual) == expected_count, None, None
        expected = [str(item) for item in question.get("expected") or []]
        actual_set = set(actual)
        expected_set = set(expected)
        missing = [item for item in expected if item not in actual_set]
        unexpected = [item for item in actual if item not in expected_set]
        return not missing and not unexpected, missing, unexpected

    @staticmethod
    def _normalize_mode(payload: dict[str, Any]) -> dict[str, Any]:
        """宽读：存量记录无 mode 字段时按 kind 推导（有 kind 结构化 / 仅 sparql legacy）"""
        if not payload.get("mode"):
            payload["mode"] = "STRUCTURED" if payload.get("kind") else "SPARQL"
        return payload

    # ---------- 内部 ----------

    async def _payload_rows(self, kind: str, parent_id: str | None) -> list[dict[str, Any]]:
        graph = _cq_store_graph()
        parent_filter = ""
        if parent_id is not None:
            parent_filter = f' ; om:cqParent "{_escape(parent_id)}"'
        sparql = (
            f"{_CQ_PREFIXES}"
            "SELECT ?res ?payload WHERE {\n"
            f"  GRAPH <{graph}> {{\n"
            f'    ?res om:cqKind "{kind}"{parent_filter} ;\n'
            "         om:cqPayload ?payload .\n"
            "  }\n"
            "}\n"
        )
        data = await self._fuseki().query(sparql)
        return list(data.get("results", {}).get("bindings", []))

    async def _load_payload(self, kind: str, record_id: str) -> dict[str, Any] | None:
        rows = await self._payload_rows(kind, None)
        for row in rows:
            if row["res"]["value"].endswith(record_id):
                return json.loads(row["payload"]["value"])
        return None

    async def _replace_record(self, kind: str, record_id: str, payload: dict[str, Any], parent_id: str | None = None) -> None:
        graph = _cq_store_graph()
        fuseki = self._fuseki()
        uri = f"{graph}/record/{record_id}"
        await fuseki.update(f"{_CQ_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{uri}> ?p ?o }} }}")
        parent_line = f' ;\n  om:cqParent "{_escape(parent_id)}"' if parent_id else ""
        body = (
            f"{_CQ_PREFIXES}INSERT DATA {{ GRAPH <{graph}> {{\n"
            f"  <{uri}> om:cqKind \"{kind}\"{parent_line} ;\n"
            f'  om:cqPayload "{_escape(json.dumps(payload, ensure_ascii=False))}" .\n'
            "} }"
        )
        await fuseki.update(body)

    async def _delete_record(self, kind: str, record_id: str) -> None:
        graph = _cq_store_graph()
        uri = f"{graph}/record/{record_id}"
        await self._fuseki().update(f"{_CQ_PREFIXES}DELETE WHERE {{ GRAPH <{graph}> {{ <{uri}> ?p ?o }} }}")

    async def _kind_counts(self, graph: str) -> dict[str, int]:
        sparql = (
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
            "PREFIX om: <https://kcloudy.ai/ontology/>\n"
            "SELECT ?kind (COUNT(DISTINCT ?res) AS ?count) WHERE {\n"
            f"  GRAPH <{graph}> {{ ?res om:workspaceKind ?kind }}\n"
            "}\nGROUP BY ?kind"
        )
        rows = await self._query_rows(sparql)
        return {row["kind"]["value"]: int(row["count"]["value"]) for row in rows}

    async def _query_rows(self, sparql: str) -> list[dict[str, Any]]:
        data = await self._fuseki().query(sparql)
        return list(data.get("results", {}).get("bindings", []))


ontology_competency_service = OntologyCompetencyService()
