"""metric 资产挂接服务（OM appliedTo 边：from=metric → to=asset）

OM 2.0.7 MetricResource/MetricRepository 契约对齐：
- PUT /metrics/{name}/assets/add|remove：幂等逐条挂/摘，全量预检（任一资产不存在
  即 404 零落库）；空资产列表 = 空成功
- GET /metrics/{id}/assets：每资产带 lineage 方向标注（upstream/downstream/unrelated，
  单跳直连血缘推导，非递归）与 affectsHealth（仅直连上游 Table 为 true）；
  q/entityType/direction 过滤后计数分页（total = 过滤后命中数，OM 同语义）
- PATCH assets 只读（400）；导入/PUT 更新 null=不变、显式列表=镜像重删、[]=全清
- 资产边不落 payload：CSV 导入不含 assets 列，天然「不变」语义
"""

from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.common.json_patch import JsonPatchError
from ontology.entities import METRIC_SPEC
from ontology.models.entity_relation import EntityRelationEdge
from ontology.models.metric import MetricEntity
from ontology.registry import (
    EntitySpecNotFoundError,
    get_entity_spec,
    get_spec_by_collection,
)
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.lineage.lineage_service import LINEAGE_RELATION
from ontology.services.metric.metric_asset_direction import resolve_directions

APPLIED_TO_RELATION = "appliedTo"

_DIRECTIONS = ("upstream", "downstream", "unrelated")


def _asset_ref(entity_type: str, entity) -> dict:
    return {
        "id": entity.id,
        "type": entity_type,
        "name": entity.name,
        "fullyQualifiedName": entity.fully_qualified_name,
        "displayName": (entity.payload or {}).get("displayName"),
    }


def _metric_ref(metric) -> dict:
    return {
        "id": metric.id,
        "type": METRIC_SPEC.entity_type,
        "name": metric.name,
        "fullyQualifiedName": metric.fully_qualified_name,
        "displayName": (metric.payload or {}).get("displayName"),
    }


class MetricAssetService:
    """指标资产挂接（appliedTo 边族）与方向标注读面"""

    def __init__(self) -> None:
        self.metric_repository: EntityRepository = EntityRepository(METRIC_SPEC)

    async def bulk_add_assets(
        self, session: AsyncSession, metric_fqn: str, assets: list[dict]
    ) -> dict:
        """OM PUT /{name}/assets/add 对齐：全量预检后逐条幂等挂载"""
        metric = await self._require_metric_by_fqn(session, metric_fqn)
        resolved = await self._resolve_asset_refs(session, assets)
        existing_ids = await self._linked_asset_ids(session, metric.id)
        added: list[dict] = []
        for spec, entity in resolved:
            if entity.id in existing_ids:
                continue
            session.add(
                EntityRelationEdge(
                    from_id=metric.id,
                    to_id=entity.id,
                    from_entity=METRIC_SPEC.entity_type,
                    to_entity=spec.entity_type,
                    relation=APPLIED_TO_RELATION,
                    edge_json={},
                    tenant_id=metric.tenant_id,
                )
            )
            existing_ids.add(entity.id)
            added.append(_asset_ref(spec.entity_type, entity))
        if added:
            await session.flush()
        return {"success": added, "failed": []}

    async def bulk_remove_assets(
        self, session: AsyncSession, metric_fqn: str, assets: list[dict]
    ) -> dict:
        """OM PUT /{name}/assets/remove 对齐：全量预检后逐条摘除"""
        metric = await self._require_metric_by_fqn(session, metric_fqn)
        resolved = await self._resolve_asset_refs(session, assets)
        removed: list[dict] = []
        for spec, entity in resolved:
            result = await session.execute(
                delete(EntityRelationEdge).where(
                    and_(
                        EntityRelationEdge.relation == APPLIED_TO_RELATION,
                        EntityRelationEdge.from_id == metric.id,
                        EntityRelationEdge.to_id == entity.id,
                    )
                )
            )
            if (result.rowcount or 0) > 0:
                removed.append(_asset_ref(spec.entity_type, entity))
        return {"success": removed, "failed": []}

    async def list_assets(
        self,
        session: AsyncSession,
        metric,
        *,
        entity_type: str | None = None,
        direction: str | None = None,
        q: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """OM GET /{id}/assets 对齐：方向标注 + 过滤后计数分页

        软删/缺失资产剔除，total 为过滤后命中数（OM listAssets 同语义）。
        """
        if direction is not None and direction not in _DIRECTIONS:
            raise EntityValidationError(
                f"非法方向: {direction}（可选 {'/'.join(_DIRECTIONS)}）"
            )
        edge_rows = await self._linked_edge_rows(session, metric.id)
        entities = await self._resolve_entities(session, edge_rows)
        asset_ids = [to_id for _, to_id in edge_rows if to_id in entities]
        upstream_ids, downstream_ids = await resolve_directions(
            session, metric.id, asset_ids
        )
        needle = q.strip().lower() if q and q.strip() else None
        items: list[dict] = []
        for row_entity_type, to_id in edge_rows:
            entity = entities.get(to_id)
            if entity is None:
                continue
            if entity_type and row_entity_type != entity_type:
                continue
            if to_id in upstream_ids:
                asset_direction = "upstream"
            elif to_id in downstream_ids:
                asset_direction = "downstream"
            else:
                asset_direction = "unrelated"
            if direction and asset_direction != direction:
                continue
            if needle and not self._matches(entity, needle):
                continue
            items.append(
                {
                    "asset": _asset_ref(row_entity_type, entity),
                    "direction": asset_direction,
                    "affectsHealth": row_entity_type == "table"
                    and asset_direction == "upstream",
                }
            )
        return items[offset : offset + limit], len(items)

    async def enrich_assets(
        self, session: AsyncSession, entity, result: dict, fields: set[str] | None
    ) -> None:
        """metric 详情 assets 出站字段（detail_enricher 钩子）

        仅显式 fields 请求 assets 时展开（OM ?fields= 契约；资产集可能很大，
        与 relatedTerms 的详情常驻语义有意区分）。
        """
        if fields is None or "assets" not in fields:
            return
        edge_rows = await self._linked_edge_rows(session, entity.id)
        entities = await self._resolve_entities(session, edge_rows)
        result["assets"] = [
            _asset_ref(row_entity_type, entities[to_id])
            for row_entity_type, to_id in edge_rows
            if to_id in entities
        ]

    async def list_metrics_for_asset(
        self, session: AsyncSession, asset_collection: str, asset_ref: str
    ) -> dict:
        """资产→指标反查（OM AIContextFinder findFrom APPLIED_TO 语义，本项目只读面）

        asset_ref 兼容 FQN 与 ID；资产类型兼容实体类型（table）与集合路径
        （tables——inner 工具面/hr NL 问数传集合名）；软删指标剔除。
        """
        try:
            spec = get_entity_spec(asset_collection)
        except EntitySpecNotFoundError:
            try:
                spec = get_spec_by_collection(asset_collection)
            except EntitySpecNotFoundError as error:
                raise EntityNotFoundError(
                    f"未知资产类型: {asset_collection}"
                ) from error
        repository = EntityRepository(spec)
        asset = await repository.get_by_fqn(session, asset_ref)
        if asset is None:
            asset = await repository.get_by_id(session, asset_ref)
        if asset is None:
            raise EntityNotFoundError(f"资产不存在: {asset_ref}")
        result = await session.execute(
            select(MetricEntity)
            .join(
                EntityRelationEdge,
                EntityRelationEdge.from_id == MetricEntity.id,
            )
            .where(
                and_(
                    EntityRelationEdge.relation == APPLIED_TO_RELATION,
                    EntityRelationEdge.to_id == asset.id,
                    EntityRelationEdge.from_entity == METRIC_SPEC.entity_type,
                    MetricEntity.deleted.is_(False),
                )
            )
            .order_by(EntityRelationEdge.created_at, EntityRelationEdge.id)
        )
        metrics = result.scalars().all()
        return {"data": [_metric_ref(metric) for metric in metrics]}

    async def apply_assets_mirror(self, session: AsyncSession, metric, assets) -> None:
        """PUT 更新/创建的 assets 镜像重删（OM clearEntitySpecificRelationshipsForMany）

        assets 为 None（键缺席）= 不变；显式列表 = 全量预检后镜像替换
        （存量边不在新集合内的重删、缺失的补挂）；[] = 显式全清。
        """
        if assets is None:
            return
        resolved = await self._resolve_asset_refs(session, assets)
        target_ids = {entity.id for _, entity in resolved}
        stale_condition = and_(
            EntityRelationEdge.relation == APPLIED_TO_RELATION,
            EntityRelationEdge.from_id == metric.id,
        )
        if target_ids:
            stale_condition = and_(
                stale_condition, EntityRelationEdge.to_id.not_in(target_ids)
            )
        await session.execute(delete(EntityRelationEdge).where(stale_condition))
        existing_ids = await self._linked_asset_ids(session, metric.id)
        added = False
        for spec, entity in resolved:
            if entity.id in existing_ids:
                continue
            session.add(
                EntityRelationEdge(
                    from_id=metric.id,
                    to_id=entity.id,
                    from_entity=METRIC_SPEC.entity_type,
                    to_entity=spec.entity_type,
                    relation=APPLIED_TO_RELATION,
                    edge_json={},
                    tenant_id=metric.tenant_id,
                )
            )
            added = True
        if added:
            await session.flush()

    def assert_patchable(self, entity_type: str, operations: list[dict]) -> None:
        """PATCH assets 只读护栏（OM validateMetricPatch 对齐）：触碰 assets 400"""
        if entity_type != METRIC_SPEC.entity_type:
            return
        for operation in operations or []:
            path = str(operation.get("path") or "")
            if path == "/assets" or path.startswith("/assets/"):
                raise JsonPatchError(
                    "assets 为只读字段，请经 PUT 全量更新或"
                    " /metrics/{name}/assets/add|remove 端点维护"
                )

    async def _require_metric_by_fqn(self, session: AsyncSession, metric_fqn: str):
        metric = await self.metric_repository.get_by_fqn(session, metric_fqn)
        if metric is None:
            raise EntityNotFoundError(f"metric 不存在: {metric_fqn}")
        return metric

    async def count_linked_assets(self, session: AsyncSession, metric_id: str) -> int:
        """挂接资产计数（observability 上限护栏用）

        count 走实体列形态——``select(func.count())`` 裸计数会绕过租户自动过滤。
        """
        result = await session.execute(
            select(func.count(EntityRelationEdge.id)).where(
                and_(
                    EntityRelationEdge.relation == APPLIED_TO_RELATION,
                    EntityRelationEdge.from_id == metric_id,
                )
            )
        )
        return int(result.scalar() or 0)

    async def _linked_edge_rows(self, session: AsyncSession, metric_id: str):
        result = await session.execute(
            select(EntityRelationEdge.to_entity, EntityRelationEdge.to_id)
            .where(
                and_(
                    EntityRelationEdge.relation == APPLIED_TO_RELATION,
                    EntityRelationEdge.from_id == metric_id,
                )
            )
            .order_by(EntityRelationEdge.created_at, EntityRelationEdge.id)
        )
        return result.all()

    async def _linked_asset_ids(self, session: AsyncSession, metric_id: str) -> set[str]:
        result = await session.execute(
            select(EntityRelationEdge.to_id).where(
                and_(
                    EntityRelationEdge.relation == APPLIED_TO_RELATION,
                    EntityRelationEdge.from_id == metric_id,
                )
            )
        )
        return set(result.scalars().all())

    async def _resolve_entities(self, session: AsyncSession, edge_rows) -> dict:
        by_type: dict[str, list[str]] = {}
        for row_entity_type, to_id in edge_rows:
            by_type.setdefault(row_entity_type, []).append(to_id)
        entity_index: dict[str, object] = {}
        for row_entity_type, ids in by_type.items():
            spec = get_entity_spec(row_entity_type)
            result = await session.execute(
                select(spec.model).where(
                    spec.model.id.in_(ids), spec.model.deleted.is_(False)
                )
            )
            for row in result.scalars().all():
                entity_index[row.id] = row
        return entity_index

    async def _resolve_asset_refs(
        self, session: AsyncSession, assets: list[dict]
    ) -> list[tuple[object, object]]:
        """批量资产引用全量预检：任一失败即抛 404（原子性，零落库）"""
        resolved: list[tuple[object, object]] = []
        for asset in assets or []:
            asset_type = asset.get("type")
            if not asset_type:
                raise EntityNotFoundError(f"资产引用缺少 type: {asset}")
            try:
                spec = get_entity_spec(asset_type)
            except EntitySpecNotFoundError as error:
                raise EntityNotFoundError(f"未知资产类型: {asset_type}") from error
            repository = EntityRepository(spec)
            entity = None
            if asset.get("fullyQualifiedName"):
                entity = await repository.get_by_fqn(
                    session, asset["fullyQualifiedName"]
                )
            elif asset.get("id"):
                entity = await repository.get_by_id(session, asset["id"])
            if entity is None:
                raise EntityNotFoundError(
                    f"资产不存在: {asset.get('fullyQualifiedName') or asset.get('id')}"
                )
            resolved.append((spec, entity))
        return resolved

    @staticmethod
    def _matches(entity, needle: str) -> bool:
        display_name = (entity.payload or {}).get("displayName") or ""
        return (
            needle in entity.name.lower()
            or needle in str(display_name).lower()
            or needle in entity.fully_qualified_name.lower()
        )


metric_asset_service = MetricAssetService()
