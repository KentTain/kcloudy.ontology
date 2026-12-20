"""Table 实体关系图（C4 任务组 6，design D7）

语义裁定：OM 该端点为 FQN 层级与显式关系混合图；本项目以 **FQN 包含链**
（database → databaseSchema → table）为边集，沿包含链上下遍历至深度上限，
服务段（FQN 首段）不计入上游。响应 Map 键控：nodes 按 fqn（entity 摘要 +
带符号 nodeDepth，上游为负/下游为正/根为 0），upstreamEdges/downstreamEdges
按 docId（fromId--->toId）。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import ASSET_SPECS
from ontology.services.entity.entity_repository import EntityRepository

_CHAIN_TYPES = ("database", "databaseSchema", "table")
_TYPE_BY_DEPTH = {2: "database", 3: "databaseSchema"}


def _chain_type_by_depth(depth: int) -> str:
    return _TYPE_BY_DEPTH.get(depth, "table")


def _upstream_prefixes(root_fqn: str) -> list[tuple[str, str]]:
    """容器链前缀（服务段除外）：[(fqn, entity_type)]，由近及远"""
    segments = root_fqn.split(".")
    return [
        (".".join(segments[:depth]), _chain_type_by_depth(depth))
        for depth in range(len(segments) - 1, 1, -1)
    ]


def _entity_ref(entity, entity_type: str) -> dict:
    return {
        "id": str(entity.id),
        "type": entity_type,
        "name": entity.name,
        "fullyQualifiedName": entity.fully_qualified_name,
    }


def _edge_key(from_fqn: str, to_fqn: str) -> str:
    return f"{from_fqn}--->{to_fqn}"


async def _fetch_entity(session: AsyncSession, entity_type: str, fqn: str, *, include_deleted: bool):
    return await EntityRepository(ASSET_SPECS[entity_type]).get_by_fqn(
        session, fqn, include_deleted=include_deleted
    )


async def _find_root(session: AsyncSession, root_fqn: str, *, include_deleted: bool):
    for entity_type in _CHAIN_TYPES:
        entity = await _fetch_entity(
            session, entity_type, root_fqn, include_deleted=include_deleted
        )
        if entity is not None:
            return entity_type, entity
    raise EntityNotFoundError(f"实体不存在: {root_fqn}")


async def _children(
    session: AsyncSession, parent_fqn: str, *, include_deleted: bool
) -> list[tuple[str, object]]:
    """直接子资产（fqn 前缀且余段无点）：三类链资产并查"""
    found: list[tuple[str, object]] = []
    for entity_type in _CHAIN_TYPES:
        model = ASSET_SPECS[entity_type].model
        query = select(model).where(model.fully_qualified_name.like(f"{parent_fqn}.%"))
        if not include_deleted:
            query = query.where(model.deleted.is_(False))
        for entity in (await session.execute(query)).scalars().all():
            remainder = entity.fully_qualified_name[len(parent_fqn) + 1 :]
            if "." not in remainder:
                found.append((entity_type, entity))
    return found


async def entity_relationship_graph(
    session: AsyncSession,
    root_fqn: str,
    *,
    upstream_depth: int = 3,
    downstream_depth: int = 3,
    include_deleted: bool = False,
    direction: str = "Both",
) -> dict:
    """以 root_fqn 为根的包含链关系图（Map 键控；租户隔离由查询拦截器保证）"""
    root_type, root = await _find_root(session, root_fqn, include_deleted=include_deleted)
    root_ref = _entity_ref(root, root_type)
    nodes: dict[str, dict] = {root_fqn: {"entity": root_ref, "nodeDepth": 0}}
    upstream_edges: dict[str, dict] = {}
    downstream_edges: dict[str, dict] = {}

    if direction != "Downstream":
        chain_child = root_fqn
        offset = 0
        for prefix_fqn, entity_type in _upstream_prefixes(root_fqn):
            if offset >= upstream_depth:
                break
            entity = await _fetch_entity(
                session, entity_type, prefix_fqn, include_deleted=include_deleted
            )
            if entity is None:
                continue
            offset += 1
            ref = _entity_ref(entity, entity_type)
            nodes[prefix_fqn] = {"entity": ref, "nodeDepth": -offset}
            upstream_edges[_edge_key(prefix_fqn, chain_child)] = {
                "fromEntity": ref,
                "toEntity": nodes[chain_child]["entity"],
            }
            chain_child = prefix_fqn

    if direction != "Upstream":
        parents = [root_fqn]
        for level in range(1, downstream_depth + 1):
            next_parents: list[str] = []
            for parent_fqn in parents:
                for child_type, child in await _children(
                    session, parent_fqn, include_deleted=include_deleted
                ):
                    child_fqn = child.fully_qualified_name
                    if child_fqn not in nodes:
                        nodes[child_fqn] = {
                            "entity": _entity_ref(child, child_type),
                            "nodeDepth": level,
                        }
                    downstream_edges[_edge_key(parent_fqn, child_fqn)] = {
                        "fromEntity": nodes[parent_fqn]["entity"],
                        "toEntity": nodes[child_fqn]["entity"],
                    }
                    next_parents.append(child_fqn)
            parents = next_parents
            if not parents:
                break

    return {
        "nodes": nodes,
        "upstreamEdges": upstream_edges,
        "downstreamEdges": downstream_edges,
    }
