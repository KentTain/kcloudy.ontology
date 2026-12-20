"""metric 资产 lineage 方向推导（OM findUpstreamAssetIds/findDownstreamAssetIds 对齐）

单跳直连推导（OM 同语义，非递归）：血缘边 relation=lineage，from=上游 → to=下游。
- upstream：资产 → metric 的直连边（资产供数给指标，驱动其健康度）
- downstream：metric → 资产的直连边（资产消费指标）
- 无直连边 = unrelated
"""

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.lineage.lineage_service import LINEAGE_RELATION


async def resolve_directions(
    session: AsyncSession, metric_id: str, asset_ids: list[str]
) -> tuple[set[str], set[str]]:
    """返回 (上游资产 ID 集, 下游资产 ID 集)"""
    if not asset_ids:
        return set(), set()
    upstream_rows = await session.execute(
        select(EntityRelationEdge.from_id).where(
            and_(
                EntityRelationEdge.relation == LINEAGE_RELATION,
                EntityRelationEdge.to_id == metric_id,
                EntityRelationEdge.from_id.in_(asset_ids),
            )
        )
    )
    downstream_rows = await session.execute(
        select(EntityRelationEdge.to_id).where(
            and_(
                EntityRelationEdge.relation == LINEAGE_RELATION,
                EntityRelationEdge.from_id == metric_id,
                EntityRelationEdge.to_id.in_(asset_ids),
            )
        )
    )
    return set(upstream_rows.scalars().all()), set(downstream_rows.scalars().all())
