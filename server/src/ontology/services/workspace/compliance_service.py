"""RDF/OWL 结构合规校验（T21，fork OntologyComplianceService 移植）

无依赖结构检查：解析 RDF 并校验 owl:Ontology 声明与基本类/属性词汇，输出
结构化报告（valid/errors/warnings + 五类计数）。不做 OWL 推理——整图一致
性检查归 inference_service（owlrl），SHACL 语义校验归 shacl_service。
"""

from __future__ import annotations

from typing import Any

from rdflib import Graph, Literal
from rdflib.namespace import OWL, RDF, RDFS

from ontology.common.exceptions import EntityValidationError
_FORMAT_TO_RDFLIB = {
    "TURTLE": "turtle",
    "RDFXML": "xml",
    "JSONLD": "json-ld",
    "NTRIPLES": "nt",
}

_FORMAT_ALIASES = {
    "TTL": "TURTLE",
    "TURTLE": "TURTLE",
    "RDFXML": "RDFXML",
    "RDF/XML": "RDFXML",
    "XML": "RDFXML",
    "JSONLD": "JSONLD",
    "JSON-LD": "JSONLD",
    "NTRIPLES": "NTRIPLES",
    "N-TRIPLES": "NTRIPLES",
    "NT": "NTRIPLES",
}

# 谓词宾语必须指向 RDF 资源的结构约束（字面量宾语即报告错误）
_RESOURCE_OBJECT_PREDICATES = (
    (RDFS.subClassOf, "INVALID_SUBCLASS_OBJECT"),
    (RDFS.subPropertyOf, "INVALID_SUBPROPERTY_OBJECT"),
    (RDFS.domain, "INVALID_DOMAIN_OBJECT"),
    (RDFS.range, "INVALID_RANGE_OBJECT"),
)

_EMPTY_COUNTS = {
    "ontologies": 0,
    "classes": 0,
    "objectProperties": 0,
    "datatypeProperties": 0,
    "individuals": 0,
}


def normalize_rdf_format(format: str | None) -> str:
    """归一 RDF 序列化格式（TURTLE/RDFXML/JSONLD/NTRIPLES），未知格式 400。"""
    if format is None or not format.strip():
        return "TURTLE"
    normalized = _FORMAT_ALIASES.get(format.strip().upper())
    if normalized is None:
        raise EntityValidationError(f"不支持的 RDF 格式: {format}")
    return normalized


def parse_rdf(content: str | None, format: str | None = None) -> Graph:
    """解析 RDF 文本为 rdflib 图；空内容或非法语法抛 400（T21 三服务共用）。"""
    normalized = normalize_rdf_format(format)
    graph = Graph()
    try:
        graph.parse(data=content or "", format=_FORMAT_TO_RDFLIB[normalized])
    except Exception as exc:
        raise EntityValidationError(f"内容不是合法的 {normalized} 格式 RDF: {exc}") from exc
    return graph


def _issue(code: str, message: str, subject: str | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {"code": code, "message": message}
    if subject:
        entry["subject"] = subject
    return entry


def _finish(
    report: dict[str, Any],
    errors: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
    graph: Graph | None,
) -> dict[str, Any]:
    report["valid"] = not errors
    report["errors"] = errors
    report["warnings"] = warnings
    if graph is None:
        report["tripleCount"] = 0
        report["counts"] = dict(_EMPTY_COUNTS)
    return report


def validate_rdf(
    content: str | None,
    format: str | None,
    require_ontology_declaration: bool = False,
) -> dict[str, Any]:
    """校验本体语法与基本 RDF/OWL 结构，返回结构化报告。"""
    normalized = normalize_rdf_format(format)
    report: dict[str, Any] = {"format": normalized}
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    if content is None or not content.strip():
        errors.append(_issue("EMPTY_DOCUMENT", "本体内容不能为空"))
        return _finish(report, errors, warnings, None)

    try:
        graph = parse_rdf(content, normalized)
    except EntityValidationError as exc:
        errors.append(_issue("INVALID_RDF", str(exc)))
        return _finish(report, errors, warnings, None)

    ontologies = list(graph.subjects(RDF.type, OWL.Ontology))
    class_count = len(list(graph.subjects(RDF.type, OWL.Class))) + len(
        list(graph.subjects(RDF.type, RDFS.Class))
    )
    object_property_count = len(list(graph.subjects(RDF.type, OWL.ObjectProperty)))
    datatype_property_count = len(list(graph.subjects(RDF.type, OWL.DatatypeProperty)))
    individual_count = len({s for s, p, _o in graph if p != RDF.type})

    if require_ontology_declaration and not ontologies:
        errors.append(
            _issue("MISSING_ONTOLOGY_DECLARATION", "文档必须声明至少一个 owl:Ontology 资源")
        )
    if len(ontologies) > 1:
        warnings.append(_issue("MULTIPLE_ONTOLOGY_DECLARATIONS", "文档声明了多个 owl:Ontology 资源"))
    for ontology in ontologies:
        if not any(True for _ in graph.objects(ontology, OWL.versionInfo)):
            warnings.append(_issue("MISSING_VERSION_INFO", "本体缺少 owl:versionInfo", str(ontology)))

    for predicate, code in _RESOURCE_OBJECT_PREDICATES:
        for subject, obj in graph.subject_objects(predicate):
            if isinstance(obj, Literal):
                errors.append(
                    _issue(code, f"{predicate} 的宾语必须是 RDF 资源", str(subject))
                )

    report["profile"] = "OWL_RDF" if ontologies else "RDF"
    report["tripleCount"] = len(graph)
    report["counts"] = {
        "ontologies": len(ontologies),
        "classes": class_count,
        "objectProperties": object_property_count,
        "datatypeProperties": datatype_property_count,
        "individuals": individual_count,
    }
    return _finish(report, errors, warnings, graph)


async def validate_document(
    payload: dict[str, Any], client: Any = None
) -> dict[str, Any]:
    """REST 契约封装（fork validation/rdf）：content 缺省=CONSTRUCT 工作区主图，
    source 标识数据出处，persisted 恒 False（本端点无副作用）"""
    from ontology.services.workspace.fuseki_client import get_fuseki_client
    from ontology.services.workspace.graph_naming import current_workspace_graph

    require_declaration = bool(payload.get("requireOntologyDeclaration"))
    content = payload.get("content")
    if isinstance(content, str) and content.strip():
        return {
            "validation": validate_rdf(content, payload.get("format"), require_declaration),
            "source": "REST_DRAFT_INPUT",
            "persisted": False,
        }
    graph = current_workspace_graph()
    fuseki = client if client is not None else get_fuseki_client()
    ttl = await fuseki.query_raw(
        f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{graph}> {{ ?s ?p ?o }} }}",
        "text/turtle",
    )
    return {
        "validation": validate_rdf(ttl, "TURTLE", require_declaration),
        "source": "APPLICATION_WORKSPACE",
        "persisted": False,
    }
