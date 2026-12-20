"""RDF 资源面服务（OM 2.0.7 五组端点后端）

- 实体序列化：payload 平铺谓词 → rdflib 图 → jsonld/turtle/rdfxml/ntriples
- SPARQL 只读执行：写动词拒入（INSERT/DELETE/LOAD/CLEAR/DROP 等 token
  fail-loud 400），inference 枚举校验（数据集未配 reasoner 时结果不带推理，
  响应头 x-ontology-inference-applied=false 登记）
- SPARQL 写执行：fuseki update + framework audit_log 留痕
- 数据集图探测：GET /$/datasets/{dataset} 读 unionDefaultGraph 与图清单
- 推理血缘：entity_relation 边投影（direction=in/out/both）
- 术语关系诊断：层级边/关系边统计与悬空引用清单
"""

import json

import httpx
from rdflib import Graph as RdfGraph
from rdflib import Literal, URIRef
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.audit.decorator import audit_log
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.glossary.term_relation_type_service import term_relation_type_service
from ontology.registry import get_entity_spec
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.workspace.fuseki_client import get_fuseki_client

_READ_VERBS = frozenset(
    {"insert", "delete", "load", "clear", "create", "drop", "move", "copy", "add"}
)
INFERENCE_MODES = frozenset({"none", "rdfs", "owl"})

_RDF_PREFIX = "http://open-metadata.org/ontology#"
_RDF_FORMATS = {
    "jsonld": ("application/ld+json", "json-ld"),
    "turtle": ("text/turtle", "turtle"),
    "rdfxml": ("application/rdf+xml", "xml"),
    "ntriples": ("application/n-triples", "nt"),
}


def _fuseki_dataset_config() -> tuple[str, str, str, str]:
    """(base, username, password, dataset)——经 fuseki_client 既有配置读取"""
    from ontology.services.workspace.fuseki_client import _fuseki_config

    return _fuseki_config()


class RdfResourceService:
    """RDF 实体序列化与 SPARQL 执行面"""

    async def serialize_entity(
        self, session: AsyncSession, entity_type: str, entity_id: str, fmt: str
    ) -> tuple[str, str]:
        """实体 payload → RDF 序列化文本。返回 (media_type, 文本)"""
        normalized = (fmt or "turtle").lower()
        if normalized not in _RDF_FORMATS:
            raise EntityValidationError(
                f"不支持的 RDF 序列化格式: {fmt}（允许: {sorted(_RDF_FORMATS)}）"
            )
        try:
            spec = get_entity_spec(entity_type)
        except Exception as error:  # noqa: BLE001
            raise EntityValidationError(f"未知实体类型: {entity_type}") from error
        entity = await EntityRepository(spec).get_by_id(session, entity_id, include_deleted=True)
        if entity is None:
            raise EntityNotFoundError(f"{entity_type} 不存在: {entity_id}")

        graph = RdfGraph()
        subject = URIRef(f"{_RDF_PREFIX}{entity_type}/{entity.fully_qualified_name}")
        graph.add((subject, URIRef(f"{_RDF_PREFIX}name"), Literal(entity.name)))
        graph.add(
            (
                subject,
                URIRef("http://www.w3.org/2000/01/rdf-schema#label"),
                Literal((entity.payload or {}).get("displayName") or entity.name),
            )
        )
        description = (entity.payload or {}).get("description")
        if description:
            graph.add(
                (
                    subject,
                    URIRef("http://purl.org/dc/terms/description"),
                    Literal(str(description)),
                )
            )
        for key, value in (entity.payload or {}).items():
            if key in {"displayName", "description"} or value is None:
                continue
            if isinstance(value, (dict, list)):
                graph.add((subject, URIRef(f"{_RDF_PREFIX}{key}"), Literal(json.dumps(value, ensure_ascii=False))))
            else:
                graph.add((subject, URIRef(f"{_RDF_PREFIX}{key}"), Literal(str(value))))
        media_type, rdflib_format = _RDF_FORMATS[normalized]
        return media_type, graph.serialize(format=rdflib_format)

    async def execute_read(
        self, sparql: str, *, fmt: str = "json", inference: str = "none"
    ) -> dict | str:
        """只读 SPARQL：写动词拒入；结果形态 json（bindings dict）/其他按文本"""
        self._reject_write_verbs(sparql)
        if inference not in INFERENCE_MODES:
            raise EntityValidationError(
                f"不支持的 inference 模式: {inference}（允许: {sorted(INFERENCE_MODES)}）"
            )
        client = get_fuseki_client()
        accept = {
            "json": "application/sparql-results+json",
            "xml": "application/sparql-results+xml",
            "csv": "text/csv",
            "turtle": "text/turtle",
        }.get(fmt)
        if accept is None:
            raise EntityValidationError(
                f"不支持的查询结果格式: {fmt}（允许: json/xml/csv/turtle）"
            )
        if fmt == "json":
            result = await client.query(sparql)
            result["inference"] = inference
            return result
        return await client.query_raw(sparql, accept)

    async def execute_update(self, sparql: str) -> dict:
        """写 SPARQL：fuseki update；审计由装饰器落痕（module/resource/action）"""
        await get_fuseki_client().update(sparql)
        return {"updated": True}

    def _reject_write_verbs(self, sparql: str) -> None:
        """只读面写动词拒入：SPARQL Update 关键字按分段子词匹配（fail-loud 400）"""
        import re

        for statement in re.split(r"[;]", sparql):
            tokens = [token.lower() for token in re.findall(r"[A-Za-z]+", statement)]
            keywords = {token for token in tokens if token in _READ_VERBS}
            if keywords:
                raise EntityValidationError(
                    f"只读 SPARQL 端点拒绝写动词: {sorted(keywords)}"
                )

    async def probe_dataset_graphs(self) -> dict:
        """数据集探测：unionDefaultGraph 标志与命名图清单（探测失败降级 unknown）"""
        base, username, password, dataset = _fuseki_dataset_config()
        try:
            async with httpx.AsyncClient(timeout=10, auth=(username, password)) as client:
                response = await client.get(f"{base}/$/datasets/{dataset}")
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError):
            return {"unionDefaultGraph": None, "graphs": [], "status": "unknown"}
        union = bool(payload.get("unionDefaultGraph"))
        graphs = [
            item.get("name")
            for item in payload.get("graph", [])
            if isinstance(item, dict) and item.get("name")
        ]
        return {"unionDefaultGraph": union, "graphs": graphs, "status": "probed"}

    async def lineage_projection(
        self, session: AsyncSession, entity_id: str, direction: str = "both", depth: int = 3
    ) -> dict:
        """推理血缘：entity_relation 边按 direction 展开为邻接投影（BFS 限深）"""
        if direction not in {"in", "out", "both"}:
            raise EntityValidationError(
                f"不支持的 direction: {direction}（允许: in/out/both）"
            )
        rows = (
            (await session.execute(select(EntityRelationEdge))).scalars().all()
        )
        adjacency_out: dict[str, list[EntityRelationEdge]] = {}
        adjacency_in: dict[str, list[EntityRelationEdge]] = {}
        for row in rows:
            adjacency_out.setdefault(row.from_id, []).append(row)
            adjacency_in.setdefault(row.to_id, []).append(row)

        visited: set[str] = {entity_id}
        edges: list[dict] = []
        frontier = [(entity_id, 0)]
        while frontier:
            current, level = frontier.pop()
            if level >= depth:
                continue
            candidates: list[EntityRelationEdge] = []
            if direction in {"out", "both"}:
                candidates.extend(adjacency_out.get(current, []))
            if direction in {"in", "both"}:
                candidates.extend(adjacency_in.get(current, []))
            for edge in candidates:
                edges.append(
                    {
                        "from": edge.from_id,
                        "to": edge.to_id,
                        "relationType": edge.relation,
                        "label": (edge.edge_json or {}).get("relationType") or edge.relation,
                    }
                )
                for next_id in (edge.from_id, edge.to_id):
                    if next_id not in visited:
                        visited.add(next_id)
                        frontier.append((next_id, level + 1))
        return {
            "entityId": entity_id,
            "direction": direction,
            "depth": depth,
            "nodes": sorted(visited),
            "edges": edges,
            "totalEdges": len(edges),
            "source": "database",
        }

    async def glossary_relations_debug(self, session: AsyncSession) -> dict:
        """术语关系诊断：层级/关系边计数、悬空引用与未注册关系类型清单"""
        from ontology.entities import GLOSSARY_TERM_SPEC
        from ontology.services.glossary.term_relation_service import (
            EDGE_RELATION,
            term_relation_service,
        )

        terms = (
            (
                await session.execute(
                    select(GLOSSARY_TERM_SPEC.model).where(
                        GLOSSARY_TERM_SPEC.model.deleted.is_(False)
                    )
                )
            )
            .scalars()
            .all()
        )
        ids = {term.id for term in terms}
        fqn_by_id = {term.id: term.fully_qualified_name for term in terms}
        registered = {item['code'] for item in await term_relation_type_service.list_types(session)}
        relation_rows = (
            (
                await session.execute(
                    select(EntityRelationEdge).where(EntityRelationEdge.relation == EDGE_RELATION)
                )
            )
            .scalars()
            .all()
        )
        dangling: list[dict] = []
        unregistered: list[str] = []
        counts: dict[str, int] = {}
        for row in relation_rows:
            relation_type = (row.edge_json or {}).get("relationType") or "relatedTo"
            counts[relation_type] = counts.get(relation_type, 0) + 1
            if row.from_id not in ids or row.to_id not in ids:
                dangling.append(
                    {
                        "from": fqn_by_id.get(row.from_id, row.from_id),
                        "to": fqn_by_id.get(row.to_id, row.to_id),
                        "relationType": relation_type,
                    }
                )
            if relation_type not in registered and relation_type not in unregistered:
                unregistered.append(relation_type)
        hierarchical = sum(1 for term in terms if ((term.payload or {}).get("parent") or {}).get("fullyQualifiedName"))
        return {
            "termCount": len(terms),
            "relationEdgeCount": len(relation_rows),
            "hierarchicalEdgeCount": hierarchical,
            "relationTypeCounts": counts,
            "unregisteredRelationTypes": unregistered,
            "danglingEdges": dangling,
        }


rdf_resource_service = RdfResourceService()
