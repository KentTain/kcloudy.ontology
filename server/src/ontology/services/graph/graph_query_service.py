"""图查询服务（AGE 优先，SQL 边表递归回退；接口契约不变，design.md D5）"""

from sqlalchemy import or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from loguru import logger
from framework.entity.registry import ENTITY_REGISTRY

from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.entity.entity_repository import EntityRepository

_logger = logger.bind(name=__name__)

_MAX_HOPS = 5


def _parse_agtype_string(value) -> str:
    """AGE agtype 字符串形如 '\"xxx\"'，剥离引号"""
    if value is None:
        return ""
    parsed = str(value)
    if parsed.startswith('"') and parsed.endswith('"'):
        return parsed[1:-1]
    return parsed


class GraphQueryService:
    """邻居/路径/子图查询；AGE 不可用自动回退 SQL（响应标注数据源降级）"""

    async def neighbors(
        self,
        session: AsyncSession,
        entity_id: str,
        *,
        entity_type_filter: str | None = None,
    ) -> dict:
        from ontology.services.graph.age_graph_service import escape_cypher, graph_name_for_tenant

        graph_name = graph_name_for_tenant()
        safe_id = escape_cypher(entity_id)
        type_clause = ""
        if entity_type_filter:
            type_clause = f" WHERE m:{escape_cypher(entity_type_filter)}"
        sql = text(
            f"SELECT * FROM ag_catalog.cypher('{graph_name}', $$ "
            f"MATCH (n {{eid: '{safe_id}'}})-[]-(m) "
            f"{type_clause} "
            f"RETURN m.eid, m.name, m.fqn, m.deleted LIMIT 100 $$"
            f") AS (eid agtype, name agtype, fqn agtype, deleted agtype)"
        )
        try:
            result = await session.execute(sql)
            nodes = [
                {
                    "id": _parse_agtype_string(row[0]),
                    "name": _parse_agtype_string(row[1]),
                    "fullyQualifiedName": _parse_agtype_string(row[2]),
                    "deleted": str(row[3]).lower() == "true",
                }
                for row in result.all()
            ]
            return {"nodes": nodes, "source": "age"}
        except Exception as error:  # noqa: BLE001 回退路径
            _logger.warning(f"AGE 邻居查询失败，回退 SQL: {error}")
            # 失败语句污染事务，回滚后走 SQL 回退
            await session.rollback()
            return await self._neighbors_fallback(session, entity_id, entity_type_filter)

    async def _neighbors_fallback(
        self, session: AsyncSession, entity_id: str, entity_type_filter: str | None
    ) -> dict:
        edges = await self._edges_touching(session, entity_id)
        neighbor_ids: list[str] = []
        for edge in edges:
            other = edge.to_id if edge.from_id == entity_id else edge.from_id
            if other not in neighbor_ids:
                neighbor_ids.append(other)
        nodes = await self._load_nodes(session, neighbor_ids, edges)
        if entity_type_filter:
            nodes = [node for node in nodes if node["entityType"] == entity_type_filter]
        return {"nodes": nodes, "source": "fallback"}

    async def paths(
        self, session: AsyncSession, from_id: str, to_id: str, *, max_hops: int = _MAX_HOPS
    ) -> dict:
        """两端点间路径（<= max_hops 跳）；BFS 于边表（AGE shortestPath 解析复杂，
        边表规模（元数据级）下 BFS 足够，且天然契约一致）"""
        max_hops = min(max_hops, _MAX_HOPS)
        edges = list(
            (await session.execute(select(EntityRelationEdge))).scalars().all()
        )
        adjacency: dict[str, list[str]] = {}
        for edge in edges:
            adjacency.setdefault(edge.from_id, []).append(edge.to_id)
            adjacency.setdefault(edge.to_id, []).append(edge.from_id)

        from collections import deque

        queue = deque([(from_id, [from_id])])
        visited = {from_id}
        found: list[list[str]] = []
        while queue:
            current, path = queue.popleft()
            if current == to_id:
                found.append(path)
                continue
            if len(path) > max_hops:
                continue
            for neighbor in adjacency.get(current, []):
                if neighbor not in visited or neighbor == to_id:
                    visited.add(neighbor)
                    queue.append((neighbor, [*path, neighbor]))
            if len(found) >= 5:
                break

        if not found:
            return {"paths": [], "nodes": [], "source": "fallback"}

        involved: list[str] = []
        for path in found:
            for node_id in path:
                if node_id not in involved:
                    involved.append(node_id)
        nodes = await self._load_nodes(session, involved, edges)
        return {
            "paths": [{"nodeIds": path} for path in found],
            "nodes": nodes,
            "source": "fallback",
        }

    async def subgraph(
        self, session: AsyncSession, entity_id: str, *, depth: int = 1
    ) -> dict:
        """种子节点 depth 跳内诱导子图（BFS 展开节点 + 端点均在集内的边）"""
        depth = min(depth, _MAX_HOPS)
        all_edges = list(
            (await session.execute(select(EntityRelationEdge))).scalars().all()
        )
        adjacency: dict[str, list[str]] = {}
        for edge in all_edges:
            adjacency.setdefault(edge.from_id, []).append(edge.to_id)
            adjacency.setdefault(edge.to_id, []).append(edge.from_id)

        from collections import deque

        reached = {entity_id}
        queue = deque([(entity_id, 0)])
        while queue:
            current, level = queue.popleft()
            if level >= depth:
                continue
            for neighbor in adjacency.get(current, []):
                if neighbor not in reached:
                    reached.add(neighbor)
                    queue.append((neighbor, level + 1))

        edges = [
            edge
            for edge in all_edges
            if edge.from_id in reached and edge.to_id in reached
        ]
        nodes = await self._load_nodes(session, list(reached), edges)
        return {
            "nodes": nodes,
            "edges": [
                {"fromId": edge.from_id, "toId": edge.to_id, "relation": edge.relation}
                for edge in edges
            ],
            "source": "fallback",
        }

    async def _edges_touching(self, session: AsyncSession, entity_id: str):
        query = select(EntityRelationEdge).where(
            or_(
                EntityRelationEdge.from_id == entity_id,
                EntityRelationEdge.to_id == entity_id,
            )
        )
        return list((await session.execute(query)).scalars().all())

    async def _load_nodes(
        self, session: AsyncSession, node_ids: list[str], edges
    ) -> list[dict]:
        type_by_id = {edge.from_id: edge.from_entity for edge in edges}
        type_by_id.update({edge.to_id: edge.to_entity for edge in edges})

        nodes: list[dict] = []
        for node_id in node_ids:
            entity_type = type_by_id.get(node_id)
            spec = ENTITY_REGISTRY.get(entity_type) if entity_type else None
            if spec is None:
                continue
            repository = EntityRepository(spec)
            entity = await repository.get_by_id(session, node_id, include_deleted=True)
            if entity is not None:
                nodes.append(
                    {
                        "id": entity.id,
                        "entityType": entity_type,
                        "name": entity.name,
                        "fullyQualifiedName": entity.fully_qualified_name,
                        "deleted": entity.deleted,
                    }
                )
        return nodes


graph_query_service = GraphQueryService()
