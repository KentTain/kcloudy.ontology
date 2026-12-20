"""元数据级知识图谱 AGE 投影（design.md D5）

图名 ontology_{tenant_id}；节点 = 元数据实体（表/术语/标签/服务...），
边 = entity_relation 全量投影（contains/tagOf/assetOf/lineage...）。
禁止存储业务实例数据（提案裁定）。
"""

import re

from loguru import logger
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from framework.entity.registry import ENTITY_REGISTRY

from ontology.services.entity.entity_repository import EntityRepository

_logger = logger.bind(name=__name__)

_GRAPH_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")

# 投影白名单：关系类别 -> Cypher 关系类型（大写驼峰）
EDGE_RELATION_TYPES = {
    "termRelation": "RELATED_TO",
    "tagOf": "TAGGED",
    "assetOf": "ASSET_OF",
    "lineage": "LINEAGE",
}


def graph_name_for_tenant(tenant_id: str | None = None) -> str:
    """按租户派生 AGE 图名（ontology_{tenant}）"""
    resolved = tenant_id or TenantContext.get_tenant_id() or "default"
    return f"ontology_{resolved.replace('-', '_').lower()}"


def _validate_graph_name(graph_name: str) -> str:
    if not _GRAPH_NAME_RE.match(graph_name):
        raise ValueError(f"非法 AGE 图名: {graph_name!r}")
    return graph_name


def escape_cypher(value: str | None) -> str:
    """转义 Cypher 字符串字面量（防注入，对齐 ai 模块范式）"""
    if value is None:
        return ""
    return str(value).replace("\\", "\\\\").replace("'", "\\'")


class AgeGraphService:
    """元数据级图谱投影：建图 / 节点与边 upsert / 增量同步 / 全量重建"""

    async def ensure_graph(self, session: AsyncSession, tenant_id: str | None = None) -> str:
        graph_name = _validate_graph_name(graph_name_for_tenant(tenant_id))
        result = await session.execute(
            text("SELECT count(*) FROM ag_catalog.ag_graph WHERE name = :name"),
            {"name": graph_name},
        )
        if result.scalar() == 0:
            # 并发消费者同租户首次建图竞态：advisory 锁内二次确认，防重复建图互报已存在
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"age_graph:{graph_name}"},
            )
            result = await session.execute(
                text("SELECT count(*) FROM ag_catalog.ag_graph WHERE name = :name"),
                {"name": graph_name},
            )
            if result.scalar() == 0:
                await session.execute(text(f"SELECT ag_catalog.create_graph('{graph_name}')"))
                _logger.info(f"ontology AGE 图已创建: {graph_name}")
        return graph_name

    async def drop_graph(self, session: AsyncSession, tenant_id: str | None = None) -> None:
        graph_name = _validate_graph_name(graph_name_for_tenant(tenant_id))
        result = await session.execute(
            text("SELECT count(*) FROM ag_catalog.ag_graph WHERE name = :name"),
            {"name": graph_name},
        )
        if result.scalar():
            await session.execute(text(f"SELECT ag_catalog.drop_graph('{graph_name}', true)"))
            _logger.info(f"ontology AGE 图已删除: {graph_name}")

    async def upsert_node(
        self,
        session: AsyncSession,
        *,
        graph_name: str,
        entity_type: str,
        entity_id: str,
        name: str,
        fqn: str,
        deleted: bool,
    ) -> None:
        """MERGE 节点（按 eid 唯一），属性带类型/名称/FQN/deleted"""
        label = escape_cypher(entity_type)
        safe_id = escape_cypher(entity_id)
        safe_name = escape_cypher(name)
        safe_fqn = escape_cypher(fqn)
        await session.execute(
            text(
                f"SELECT * FROM ag_catalog.cypher('{graph_name}', $$ "
                f"MERGE (n:{label} {{eid: '{safe_id}'}}) "
                f"SET n.name = '{safe_name}', n.fqn = '{safe_fqn}', "
                f"n.deleted = {str(deleted).lower()} $$) AS (v agtype)"
            )
        )

    async def delete_node(self, session: AsyncSession, *, graph_name: str, entity_id: str) -> None:
        safe_id = escape_cypher(entity_id)
        await session.execute(
            text(
                f"SELECT * FROM ag_catalog.cypher('{graph_name}', $$ "
                f"MATCH (n {{eid: '{safe_id}'}}) DETACH DELETE n $$) AS (v agtype)"
            )
        )

    async def upsert_edge(
        self,
        session: AsyncSession,
        *,
        graph_name: str,
        from_id: str,
        to_id: str,
        relation_type: str,
    ) -> None:
        """MERGE 有向边（端点节点若缺失先建占位，由投影顺序最终补全属性）"""
        rel = escape_cypher(relation_type)
        safe_from = escape_cypher(from_id)
        safe_to = escape_cypher(to_id)
        await session.execute(
            text(
                f"SELECT * FROM ag_catalog.cypher('{graph_name}', $$ "
                f"MATCH (a {{eid: '{safe_from}'}}), (b {{eid: '{safe_to}'}}) "
                f"MERGE (a)-[r:{rel}]->(b) $$) AS (v agtype)"
            )
        )

    async def project_entity(
        self, session: AsyncSession, *, entity_type: str, entity_id: str, tenant_id: str | None = None
    ) -> str:
        """单实体增量投影（事件消费入口）：节点 upsert + 关系边投影"""
        # 并发消费者同图写入会撞 AGE 标签建表/MERGE 目录冲突（DuplicateTableError、
        # Entity failed to be updated）：图级 advisory 锁把同图投影全序化，
        # 与 ensure_graph 的建图锁同键（advisory 锁会话内可重入，事务末释放）
        graph_name = graph_name_for_tenant(tenant_id)
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"age_graph:{graph_name}"},
        )
        graph_name = await self.ensure_graph(session, tenant_id)
        spec = ENTITY_REGISTRY[entity_type]
        repository = EntityRepository(spec)
        entity = await repository.get_by_id(session, entity_id, include_deleted=True)
        if entity is None:
            # 实体已物理清除或跨租户不可见：图中摘除
            await self.delete_node(session, graph_name=graph_name, entity_id=entity_id)
            return graph_name
        if entity.deleted:
            await self.delete_node(session, graph_name=graph_name, entity_id=entity_id)
            return graph_name

        await self.upsert_node(
            session,
            graph_name=graph_name,
            entity_type=entity_type,
            entity_id=entity_id,
            name=entity.name,
            fqn=entity.fully_qualified_name,
            deleted=False,
        )
        await self._project_edges_for(session, graph_name=graph_name, entity_id=entity_id)
        return graph_name

    async def _project_edges_for(
        self, session: AsyncSession, *, graph_name: str, entity_id: str
    ) -> None:
        from sqlalchemy import or_, select

        from ontology.models.entity_relation import EntityRelationEdge

        query = select(EntityRelationEdge).where(
            or_(
                EntityRelationEdge.from_id == entity_id,
                EntityRelationEdge.to_id == entity_id,
            )
        )
        edges = list((await session.execute(query)).scalars().all())
        for edge in edges:
            relation_type = EDGE_RELATION_TYPES.get(edge.relation)
            if relation_type is None:
                continue
            await self.upsert_edge(
                session,
                graph_name=graph_name,
                from_id=edge.from_id,
                to_id=edge.to_id,
                relation_type=relation_type,
            )

    async def resync(
        self, session: AsyncSession, tenant_id: str | None = None
    ) -> dict:
        """全量重建：drop + 全实体投影（边随端点实体逐个补投影）"""
        graph_name = await self.ensure_graph(session, tenant_id)
        await self.drop_graph(session, tenant_id)
        await self.ensure_graph(session, tenant_id)

        node_count = 0
        for entity_type, spec in ENTITY_REGISTRY.items():
            repository = EntityRepository(spec)
            entities = await repository.list_entities(
                session, limit=10000, include_deleted=False
            )
            for entity in entities:
                await self.upsert_node(
                    session,
                    graph_name=graph_name,
                    entity_type=entity_type,
                    entity_id=entity.id,
                    name=entity.name,
                    fqn=entity.fully_qualified_name,
                    deleted=False,
                )
                node_count += 1
            for entity in entities:
                await self._project_edges_for(
                    session, graph_name=graph_name, entity_id=entity.id
                )
        _logger.info(f"ontology 图谱全量重建完成: {graph_name}, nodes={node_count}")
        return {"graph": graph_name, "nodes": node_count}


age_graph_service = AgeGraphService()
