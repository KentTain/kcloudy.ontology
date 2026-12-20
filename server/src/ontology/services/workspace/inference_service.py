"""RDFS/OWL RL 推理服务（T21，fork OntologyInferenceService 移植）

owlrl 规则引擎两档推理（fork 五档裁剪为 RDFS / OWL_RL），对请求内容或
工作区主图+本体图合并集做闭包展开；推断三元组 = 展开后差集（剔除 owlrl
一致性错误写入的 err:ErrorMessage 族）。materialize=true 将推断结果整图
写入 `{workspaceGraph}-inferred`（先 DROP 后 INSERT，供查询面区分
asserted/inferred 与 explain 拉取推导行）。本形态为离线物化，无现场
推理会话，故 fork 的 inferenceLevel 请求参数不入查询契约。
"""

from datetime import datetime, timezone
from typing import Any

from rdflib import Graph
from rdflib.namespace import RDF
from rdflib.term import BNode, Literal, URIRef


from ontology.common.exceptions import EntityValidationError, TenantContextMissingError
from ontology.services.workspace.compliance_service import parse_rdf
from ontology.services.workspace.fuseki_client import FusekiClient, get_fuseki_client
from ontology.services.workspace.graph_naming import current_workspace_graph

ONTOLOGY_GRAPH = "https://kcloudy.ai/ontology/graph/ontology"

INFERRED_SUFFIX = "-inferred"

SAMPLE_LIMIT = 20
DEFAULT_MAX_MATERIALIZED = 5000
MAX_MATERIALIZED_LIMIT = 50000

_ERR_NAMESPACE = "http://www.daml.org/2002/03/agents/agent-ont#"
_ERR_TYPE = URIRef(_ERR_NAMESPACE + "ErrorMessage")
_ERR_MESSAGE = URIRef(_ERR_NAMESPACE + "error")

_LEVEL_ALIASES = {
    "RDFS": "RDFS",
    "OWL": "OWL_RL",
    "OWL_RL": "OWL_RL",
    "OWL2RL": "OWL_RL",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_level(level: str | None) -> str:
    """归一推理档位（RDFS | OWL_RL），空缺默认 RDFS，未知档位 400"""
    if level is None or not level.strip():
        return "RDFS"
    normalized = _LEVEL_ALIASES.get(level.strip().upper())
    if normalized is None:
        raise EntityValidationError(f"不支持的推理档位: {level}（可选 RDFS / OWL_RL）")
    return normalized


def _triple_item(triple: tuple[Any, Any, Any]) -> dict[str, str]:
    def term(node: Any) -> str:
        if isinstance(node, BNode):
            return f"_:{node}"
        return str(node)

    return {
        "subject": term(triple[0]),
        "predicate": term(triple[1]),
        "object": term(triple[2]),
    }


def _expand(graph: Graph, level: str) -> None:
    """owlrl 闭包展开（原地写入 graph；延迟导入：owlrl 拉起较重）"""
    from owlrl import DeductiveClosure, OWLRL_Semantics, RDFS_Semantics

    closure_class = RDFS_Semantics if level == "RDFS" else OWLRL_Semantics
    # rdfs_closure=True：OWL 档叠加 RDFS 规则；公理注入保持关闭使差集仅含
    # 内容推导行。OWL RL 标准规则集会推导 sameAs 自反等词汇级三元组，属标准行为。
    DeductiveClosure(closure_class, rdfs_closure=True).expand(graph)


def _run_inference(
    graph: Graph, level: str
) -> tuple[dict[str, Any], set[tuple[Any, Any, Any]]]:
    base = set(graph)
    _expand(graph, level)
    after = set(graph)
    err_nodes = set(graph.subjects(RDF.type, _ERR_TYPE))
    err_triples = {t for t in after if t[0] in err_nodes}
    inferred = after - base - err_triples
    errors = [
        str(message)
        for message in (graph.value(err, _ERR_MESSAGE) for err in err_nodes)
        if message is not None
    ]
    sample = [_triple_item(t) for t in sorted(inferred, key=str)[:SAMPLE_LIMIT]]
    report = {
        "inferenceLevel": level,
        "baseTripleCount": len(base),
        "inferredTripleCount": len(inferred),
        "sampleInferredTriples": sample,
        "consistency": {
            "consistent": not errors,
            "errors": errors,
            "warnings": [],
        },
        "generatedAt": _now_iso(),
    }
    return report, inferred


class OntologyInferenceService:
    """RDFS/OWL RL 推理：run（可选物化写回）on 工作区图"""

    def __init__(self, client: FusekiClient | None = None) -> None:
        self._client = client

    def _fuseki(self) -> FusekiClient:
        return self._client if self._client is not None else get_fuseki_client()

    def _graph(self) -> str:
        return current_workspace_graph()

    async def _load_workspace_graph(self) -> Graph:
        fuseki = self._fuseki()
        graph = Graph()
        for graph_uri in (self._graph(), ONTOLOGY_GRAPH):
            ttl = await fuseki.query_raw(
                f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{graph_uri}> {{ ?s ?p ?o }} }}",
                "text/turtle",
            )
            graph.parse(data=ttl, format="turtle")
        return graph

    async def _materialize(
        self, graph: str, inferred: set[tuple[Any, Any, Any]], max_triples: int
    ) -> dict[str, Any]:
        if len(inferred) > max_triples:
            raise EntityValidationError(
                f"推断三元组数 {len(inferred)} 超过物化上限 {max_triples}，"
                "可调大 maxMaterializedTriples（上限 "
                f"{MAX_MATERIALIZED_LIMIT}）或缩小推理范围"
            )
        inferred_graph = Graph()
        for triple in inferred:
            inferred_graph.add(triple)
        nt = inferred_graph.serialize(format="nt")
        fuseki = self._fuseki()
        target = graph + INFERRED_SUFFIX
        await fuseki.delete_graph(target)
        await fuseki.update(
            f"INSERT DATA {{ GRAPH <{target}> {{\n{nt}\n}} }}"
        )
        return {
            "materialized": True,
            "materializedGraph": target,
            "materializedTriples": len(inferred),
        }

    async def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        level = normalize_level(payload.get("inferenceLevel"))
        content = payload.get("content")
        materialize = bool(payload.get("materialize"))
        if isinstance(content, str) and content.strip():
            if materialize:
                raise EntityValidationError("填写了自定义推理内容时无法物化写回")
            graph = parse_rdf(content, payload.get("format"))
            report, _inferred = _run_inference(graph, level)
            report["source"] = "REQUEST_DATA"
            return report
        graph = await self._load_workspace_graph()
        report, inferred = _run_inference(graph, level)
        report["source"] = "APPLICATION_WORKSPACE"
        if materialize:
            max_triples = payload.get("maxMaterializedTriples")
            max_triples = int(max_triples) if max_triples is not None else DEFAULT_MAX_MATERIALIZED
            if max_triples <= 0 or max_triples > MAX_MATERIALIZED_LIMIT:
                raise EntityValidationError(
                    f"maxMaterializedTriples 须在 1-{MAX_MATERIALIZED_LIMIT} 之间"
                )
            report.update(await self._materialize(self._graph(), inferred, max_triples))
        return report


ontology_inference_service = OntologyInferenceService()
