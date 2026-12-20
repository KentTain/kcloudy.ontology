"""实体共享边表通用边工具（design.md D3：ports 复用边表）

relation 值扩展：portOf（数据产品端口）/ joinsOf / usageOf。
幂等加边/按 id 删边/按方向与实体类型过滤查询，ports 与 query usage 复用。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.models.entity_relation import EntityRelationEdge

RELATION_PORT = "portOf"
RELATION_JOINS = "joinsOf"
RELATION_USAGE = "usageOf"

DIRECTION_IN = "in"
DIRECTION_OUT = "out"


class EntityEdgeService:
    """共享边表通用读写（relation 值无关，调用方传 relation 常量）"""

    async def add_edge(
        self,
        session: AsyncSession,
        *,
        relation: str,
        from_id: str,
        from_entity: str,
        to_id: str,
        to_entity: str,
        edge_json: dict | None = None,
        tenant_id: str,
    ) -> tuple[EntityRelationEdge, bool]:
        """幂等加边：同 relation+from+to 已存在则原样返回（created=False）"""
        existing = await self._find(session, relation, from_id, to_id)
        if existing is not None:
            return existing, False
        edge = EntityRelationEdge(
            from_id=from_id,
            to_id=to_id,
            from_entity=from_entity,
            to_entity=to_entity,
            relation=relation,
            edge_json=edge_json or {},
            tenant_id=tenant_id,
        )
        session.add(edge)
        await session.flush()
        return edge, True

    async def remove_edge(
        self, session: AsyncSession, *, relation: str, from_id: str, to_id: str
    ) -> bool:
        """删边：不存在返回 False（调用方映射为明确错误）"""
        edge = await self._find(session, relation, from_id, to_id)
        if edge is None:
            return False
        await session.delete(edge)
        await session.flush()
        return True

    async def list_edges(
        self,
        session: AsyncSession,
        *,
        relation: str,
        from_id: str | None = None,
        to_id: str | None = None,
        direction: str | None = None,
    ) -> list[EntityRelationEdge]:
        """按端点/方向过滤边列表（auto filter 补租户条件）"""
        conditions = [EntityRelationEdge.relation == relation]
        if from_id is not None:
            conditions.append(EntityRelationEdge.from_id == from_id)
        if to_id is not None:
            conditions.append(EntityRelationEdge.to_id == to_id)
        result = await session.execute(select(EntityRelationEdge).where(*conditions))
        edges = list(result.scalars().all())
        if direction is not None:
            edges = [e for e in edges if e.edge_json.get("direction") == direction]
        return edges

    async def _find(
        self, session: AsyncSession, relation: str, from_id: str, to_id: str
    ) -> EntityRelationEdge | None:
        result = await session.execute(
            select(EntityRelationEdge).where(
                EntityRelationEdge.relation == relation,
                EntityRelationEdge.from_id == from_id,
                EntityRelationEdge.to_id == to_id,
            )
        )
        return result.scalars().first()


entity_edge_service = EntityEdgeService()
