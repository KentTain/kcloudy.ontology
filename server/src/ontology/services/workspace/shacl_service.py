"""SHACL 语义校验服务（T21，fork OntologyShaclService 移植）

校验引擎以 pyshacl（W3C SHACL 标准实现，advanced=True 开启 SHACL-AF 扩展
规则）替代 fork 手写 evaluator。形状三来源（shapeSource）：请求内联
shapeContent、T19 工件库 shapeArtifactId、平台共享形状图 SHAPES_GRAPH；
数据两来源（dataSource）：请求内联 content、CONSTRUCT 工作区主图导出。
校验历史行写工作区主图（om:ShaclValidationReport 族，release 复制与 diff
排除该族），完整报告 JSON 经 reportJson 字面量持久化。
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from rdflib import Graph
from rdflib.namespace import RDF, SH


from ontology.common.exceptions import EntityNotFoundError, TenantContextMissingError
from ontology.services.workspace.artifact_service import ontology_artifact_service
from ontology.services.workspace.compliance_service import parse_rdf
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.graph_naming import current_workspace_graph
from ontology.services.workspace.model_service import (
    RESOURCE_BASE,
    _validate_id,
    workspace_graph,
)
from ontology.services.workspace.model_service import _escape as _escape_text

_PREFIXES = (
    "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
    f"PREFIX om: <https://kcloudy.ai/ontology/>\n"
)

SHAPES_GRAPH = "https://kcloudy.ai/ontology/graph/shapes"

_VALIDATION_KIND = "SHACL_VALIDATION"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _report_uri(history_id: str) -> str:
    return RESOURCE_BASE + history_id


def _result_field(graph: Graph, subject: Any, predicate: Any) -> str | None:
    node = graph.value(subject, predicate)
    return None if node is None else str(node)


def _run_shacl(data_graph: Graph, shapes_graph: Graph) -> dict[str, Any]:
    """pyshacl 同步执行并解析验证报告（延迟导入：pyshacl 拉起较重）"""
    import pyshacl

    conforms, results_graph, _text = pyshacl.validate(
        data_graph=data_graph, shacl_graph=shapes_graph, advanced=True
    )
    violations = 0
    warnings = 0
    results: list[dict[str, Any]] = []
    report_node = results_graph.value(predicate=RDF.type, object=SH.ValidationReport)
    if report_node is not None:
        for result in results_graph.objects(report_node, SH.result):
            severity = (
                _result_field(results_graph, result, SH.resultSeverity) or ""
            ).rsplit("#", 1)[-1]
            if severity == "Violation":
                violations += 1
            elif severity == "Warning":
                warnings += 1
            entry: dict[str, Any] = {
                "severity": severity or "Info",
                "focusNode": _result_field(results_graph, result, SH.focusNode),
            }
            for predicate, key in (
                (SH.resultPath, "path"),
                (SH.sourceShape, "sourceShape"),
                (SH.sourceConstraintComponent, "sourceConstraintComponent"),
                (SH.resultMessage, "message"),
                (SH.value, "value"),
            ):
                field = _result_field(results_graph, result, predicate)
                if field:
                    entry[key] = field
            results.append(entry)
    return {
        "conforms": bool(conforms),
        "resultCount": len(results),
        "violations": violations,
        "warnings": warnings,
        "checkedTriples": len(data_graph),
        "shapeCount": len(shapes_graph),
        "results": results,
    }


def _report_triples(history_id: str, report: dict[str, Any]) -> str:
    lines = [
        "rdf:type om:ShaclValidationReport",
        f'om:workspaceKind "{_VALIDATION_KIND}"',
        f'om:workspaceId "{history_id}"',
        f'om:generatedAt "{report["generatedAt"]}"',
        f'om:conforms "{"true" if report["conforms"] else "false"}"',
        f'om:violations {int(report["violations"])}',
        f'om:warnings {int(report["warnings"])}',
        f'om:resultCount {int(report["resultCount"])}',
        f'om:checkedTriples {int(report["checkedTriples"])}',
        f'om:shapeSource "{_escape_text(report["shapeSource"])}"',
        f'om:dataSource "{report["dataSource"]}"',
        f'om:reportJson "{_escape_text(json.dumps(report, ensure_ascii=False))}"',
    ]
    return f"<{_report_uri(history_id)}> " + " ;\n".join(lines) + " ."


class OntologyShaclService:
    """SHACL 校验：validate/validate_and_record/quality_report + 校验历史 on 工作区图"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    def _graph(self) -> str:
        return current_workspace_graph()

    async def _load_data(self, payload: dict[str, Any], graph: str) -> tuple[Graph, str]:
        content = payload.get("content")
        if isinstance(content, str) and content.strip():
            return parse_rdf(content, payload.get("format")), "REQUEST_DATA"
        ttl = await self._fuseki().query_raw(
            f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{graph}> {{ ?s ?p ?o }} }}",
            "text/turtle",
        )
        return parse_rdf(ttl, "TURTLE"), "APPLICATION_WORKSPACE"

    async def _load_shapes(
        self, payload: dict[str, Any], graph: str
    ) -> tuple[Graph, str]:
        shape_content = payload.get("shapeContent")
        if isinstance(shape_content, str) and shape_content.strip():
            return (
                parse_rdf(shape_content, payload.get("shapeFormat")),
                "REQUEST_SHAPE_CONTENT",
            )
        artifact_id = payload.get("shapeArtifactId")
        if isinstance(artifact_id, str) and artifact_id.strip():
            _validate_id(artifact_id)
            artifact = await ontology_artifact_service.get_artifact(artifact_id)
            return (
                parse_rdf(artifact["content"], artifact["format"]),
                f"APPLICATION_ARTIFACT:{artifact_id}",
            )
        ttl = await self._fuseki().query_raw(
            f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{SHAPES_GRAPH}> {{ ?s ?p ?o }} }}",
            "text/turtle",
        )
        return parse_rdf(ttl, "TURTLE"), "SHARED_SHAPES"

    async def validate(self, payload: dict[str, Any]) -> dict[str, Any]:
        graph = self._graph()
        data_graph, data_source = await self._load_data(payload, graph)
        shapes_graph, shape_source = await self._load_shapes(payload, graph)
        report = _run_shacl(data_graph, shapes_graph)
        report["shapeSource"] = shape_source
        report["dataSource"] = data_source
        report["generatedAt"] = _now_iso()
        return report

    async def validate_and_record(self, payload: dict[str, Any]) -> dict[str, Any]:
        report = await self.validate(payload)
        history_id = str(uuid.uuid4())
        report["historyId"] = history_id
        report["historyPersisted"] = True
        await self._fuseki().update(
            f"{_PREFIXES}INSERT DATA {{ GRAPH <{self._graph()}> {{\n"
            f"{_report_triples(history_id, report)}\n"
            "}}"
        )
        return report

    async def quality_report(self) -> dict[str, Any]:
        """全工作区数据 × 共享形状的整体质量报告（不落历史）"""
        return await self.validate({})

    async def history_list(self, limit: int = 50) -> list[dict[str, Any]]:
        graph = self._graph()
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?res ?workspaceId ?generatedAt ?conforms ?violations ?warnings\n"
            "       ?resultCount ?checkedTriples ?shapeSource ?dataSource\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?res rdf:type om:ShaclValidationReport ;\n"
            "       om:workspaceId ?workspaceId ;\n"
            "       om:generatedAt ?generatedAt ;\n"
            "       om:conforms ?conforms ;\n"
            "       om:violations ?violations ;\n"
            "       om:warnings ?warnings ;\n"
            "       om:resultCount ?resultCount ;\n"
            "       om:checkedTriples ?checkedTriples ;\n"
            "       om:shapeSource ?shapeSource ;\n"
            "       om:dataSource ?dataSource .\n"
            "}}\n"
            "ORDER BY DESC(?generatedAt)\n"
            f"LIMIT {int(limit)}"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        return [
            {
                "historyId": row["workspaceId"]["value"],
                "generatedAt": row["generatedAt"]["value"],
                "conforms": row["conforms"]["value"] == "true",
                "violations": int(row["violations"]["value"]),
                "warnings": int(row["warnings"]["value"]),
                "resultCount": int(row["resultCount"]["value"]),
                "checkedTriples": int(row["checkedTriples"]["value"]),
                "shapeSource": row["shapeSource"]["value"],
                "dataSource": row["dataSource"]["value"],
            }
            for row in rows
        ]

    async def history_get(self, history_id: str) -> dict[str, Any]:
        _validate_id(history_id)
        graph = self._graph()
        sparql = (
            f"{_PREFIXES}"
            "SELECT ?reportJson\n"
            f"WHERE {{ GRAPH <{graph}> {{\n"
            "  ?res rdf:type om:ShaclValidationReport ;\n"
            f'       om:workspaceId "{history_id}" ;\n'
            "       om:reportJson ?reportJson .\n"
            "}}"
        )
        rows = (await self._fuseki().query(sparql))["results"]["bindings"]
        if not rows:
            raise EntityNotFoundError(f"校验记录不存在: {history_id}")
        report = json.loads(rows[0]["reportJson"]["value"])
        report["historyId"] = history_id
        return report


ontology_shacl_service = OntologyShaclService()
