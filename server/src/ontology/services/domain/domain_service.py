"""domain/dataProduct 治理域服务（层级/派生/资产挂载与计数）"""

from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntitySpecNotFoundError,
)
from ontology.entities import (
    CLASSIFICATION_SPEC,
    DATA_PRODUCT_SPEC,
    DOMAIN_SPEC,
    GLOSSARY_TERM_SPEC,
    TAG_SPEC,
)
from ontology.models.classification import TagEntity
from ontology.models.domain import DataProductEntity, DomainEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.registry import get_entity_spec, get_spec_by_collection
from ontology.schemas.domain.domain import DataProductCreate, DomainCreate
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.classification.tag_application_service import TAG_EDGE_RELATION

ASSET_EDGE_RELATION = "assetOf"
# C1：标签族计数扩面（挂载/摘除仍走 tag application 通道，≙ 裁定）
TAG_TARGET_KINDS = frozenset({"tags", "classifications"})
COUNT_TARGET_KINDS = TAG_TARGET_KINDS | {"glossaryTerm", "domain", "dataProduct"}


class DomainService:
    """业务域层级、数据产品派生与资产挂载"""

    def __init__(self) -> None:
        self.repository: EntityRepository[DomainEntity] = EntityRepository(DOMAIN_SPEC)
        self.data_product_repository: EntityRepository[DataProductEntity] = EntityRepository(
            DATA_PRODUCT_SPEC
        )
        self.tag_repository = EntityRepository(TAG_SPEC)
        self.classification_repository = EntityRepository(CLASSIFICATION_SPEC)
        self.glossary_term_repository = EntityRepository(GLOSSARY_TERM_SPEC)

    async def create_domain(self, session: AsyncSession, body: dict) -> DomainEntity:
        schema = DomainCreate(**body)
        parent_fqn = schema.parent
        base = None
        if parent_fqn:
            parent = await self.repository.get_by_fqn(session, parent_fqn)
            if parent is None:
                raise EntityNotFoundError(f"父域不存在: {parent_fqn}")
            base = parent.fully_qualified_name
        payload = {k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName", "parent")}
        if parent_fqn:
            payload["parent"] = {"fullyQualifiedName": parent_fqn, "type": "domain"}
        return await self.repository.create(
            session,
            name=schema.name,
            payload=payload,
            fully_qualified_name=f"{base}.{schema.name}" if base else schema.name,
        )

    async def create_data_product(self, session: AsyncSession, body: dict) -> DataProductEntity:
        schema = DataProductCreate(**body)
        domain = await self.repository.get_by_fqn(session, schema.domain)
        if domain is None:
            raise EntityNotFoundError(f"域不存在: {schema.domain}")
        payload = {k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName", "domain")}
        payload["domain"] = {
            "id": domain.id,
            "type": "domain",
            "fullyQualifiedName": domain.fully_qualified_name,
        }
        return await self.data_product_repository.create(
            session,
            name=schema.name,
            payload=payload,
            fully_qualified_name=f"{domain.fully_qualified_name}.{schema.name}",
        )

    async def _list_domains(self, session: AsyncSession) -> list[DomainEntity]:
        query = select(DomainEntity).where(DomainEntity.deleted.is_(False)).order_by(DomainEntity.fully_qualified_name)
        result = await session.execute(query)
        return list(result.scalars().all())

    async def hierarchy(self, session: AsyncSession) -> list[dict]:
        """以根域为树返回完整层级（GET /domains/hierarchy）"""
        domains = await self._list_domains(session)
        nodes = {
            domain.id: {
                "id": domain.id,
                "name": domain.name,
                "fullyQualifiedName": domain.fully_qualified_name,
                "displayName": (domain.payload or {}).get("displayName"),
                "domainType": (domain.payload or {}).get("domainType"),
                "childrenCount": 0,
                "children": [],
            }
            for domain in domains
        }
        roots: list[dict] = []
        for domain in domains:
            parent_fqn = (domain.payload or {}).get("parent", {}).get("fullyQualifiedName")
            parent = None
            if parent_fqn:
                for candidate in domains:
                    if candidate.fully_qualified_name == parent_fqn:
                        parent = candidate
                        break
            if parent is not None and parent.id in nodes and parent.id != domain.id:
                nodes[parent.id]["children"].append(nodes[domain.id])
                nodes[parent.id]["childrenCount"] += 1
            else:
                roots.append(nodes[domain.id])
        return roots

    async def add_asset(
        self,
        session: AsyncSession,
        collection_path: str,
        entity_fqn: str,
        target_kind: str,
        target_fqn: str,
    ) -> EntityRelationEdge:
        """把资产挂到域/数据产品（edge relation=assetOf）"""
        if target_kind in TAG_TARGET_KINDS:
            # OM tag assets ≙ tag application 面（tagOf 边），不走 assetOf 挂载
            raise EntityConflictError(
                f"标签族资产挂载走 tag application 端点: {target_kind}"
            )
        spec = get_spec_by_collection(collection_path)
        entity_repository = EntityRepository(spec)
        entity = await entity_repository.get_by_fqn(session, entity_fqn)
        if entity is None:
            raise EntityNotFoundError(f"资产不存在: {entity_fqn}")

        target = await self._find_target(session, target_kind, target_fqn)

        edge = EntityRelationEdge(
            from_id=entity.id,
            to_id=target.id,
            from_entity=spec.entity_type,
            to_entity=target_kind,
            relation=ASSET_EDGE_RELATION,
            edge_json={"targetKind": target_kind},
            tenant_id=TenantContext.get_tenant_id(),
        )
        session.add(edge)
        await session.flush([edge])
        return edge

    async def remove_asset(
        self,
        session: AsyncSession,
        collection_path: str,
        entity_fqn: str,
        target_kind: str,
        target_fqn: str,
    ) -> None:
        if target_kind in TAG_TARGET_KINDS:
            raise EntityConflictError(
                f"标签族资产摘除走 tag application 端点: {target_kind}"
            )
        spec = get_spec_by_collection(collection_path)
        entity_repository = EntityRepository(spec)
        entity = await entity_repository.get_by_fqn(session, entity_fqn)
        if entity is None:
            raise EntityNotFoundError(f"资产不存在: {entity_fqn}")
        target = await self._find_target(session, target_kind, target_fqn)
        query = delete(EntityRelationEdge).where(
            and_(
                EntityRelationEdge.relation == ASSET_EDGE_RELATION,
                EntityRelationEdge.from_id == entity.id,
                EntityRelationEdge.to_id == target.id,
            )
        )
        await session.execute(query)

    async def list_assets(
        self,
        session: AsyncSession,
        target_kind: str,
        target_fqn: str,
        *,
        entity_type: str | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """OM GET /domains/{id}/assets 对齐：assetOf 边反向分页列出挂接资产

        total 为边数（与 OM 行为一致：软删实体边保留在计数中，行输出时剔除）。
        """
        target = await self._find_target(session, target_kind, target_fqn)
        condition = and_(
            EntityRelationEdge.relation == ASSET_EDGE_RELATION,
            EntityRelationEdge.to_id == target.id,
        )
        if entity_type:
            condition = and_(condition, EntityRelationEdge.from_entity == entity_type)
        total = (
            await session.execute(select(func.count()).where(condition))
        ).scalar_one()
        edge_rows = (
            await session.execute(
                select(EntityRelationEdge.from_entity, EntityRelationEdge.from_id)
                .where(condition)
                .order_by(EntityRelationEdge.created_at, EntityRelationEdge.id)
                .offset(offset)
                .limit(limit)
            )
        ).all()
        by_type: dict[str, list[str]] = {}
        for row_entity_type, row_from_id in edge_rows:
            by_type.setdefault(row_entity_type, []).append(row_from_id)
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
        items = [
            entity_to_om_dict(entity_index[from_id])
            for _, from_id in edge_rows
            if from_id in entity_index
        ]
        return items, total

    async def bulk_add_assets(
        self,
        session: AsyncSession,
        target_kind: str,
        target_fqn: str,
        assets: list[dict],
    ) -> dict:
        """OM PUT /{name}/assets/add 对齐：全量预检后逐条幂等挂载"""
        target = await self._find_target(session, target_kind, target_fqn)
        resolved = await self._resolve_asset_refs(session, assets)
        added: list[str] = []
        for spec, entity in resolved:
            exists = (
                await session.execute(
                    select(func.count()).where(
                        and_(
                            EntityRelationEdge.relation == ASSET_EDGE_RELATION,
                            EntityRelationEdge.from_id == entity.id,
                            EntityRelationEdge.to_id == target.id,
                        )
                    )
                )
            ).scalar_one()
            if exists:
                continue
            session.add(
                EntityRelationEdge(
                    from_id=entity.id,
                    to_id=target.id,
                    from_entity=spec.entity_type,
                    to_entity=target_kind,
                    relation=ASSET_EDGE_RELATION,
                    edge_json={"targetKind": target_kind},
                    tenant_id=TenantContext.get_tenant_id(),
                )
            )
            added.append(
                {
                    "id": entity.id,
                    "type": spec.entity_type,
                    "fullyQualifiedName": entity.fully_qualified_name,
                }
            )
        if added:
            await session.flush()
        return {"success": added, "failed": []}

    async def bulk_remove_assets(
        self,
        session: AsyncSession,
        target_kind: str,
        target_fqn: str,
        assets: list[dict],
    ) -> dict:
        """OM PUT /{name}/assets/remove 对齐：全量预检后逐条摘除"""
        target = await self._find_target(session, target_kind, target_fqn)
        resolved = await self._resolve_asset_refs(session, assets)
        removed: list[dict] = []
        for spec, entity in resolved:
            query = delete(EntityRelationEdge).where(
                and_(
                    EntityRelationEdge.relation == ASSET_EDGE_RELATION,
                    EntityRelationEdge.from_id == entity.id,
                    EntityRelationEdge.to_id == target.id,
                )
            )
            result = await session.execute(query)
            if (result.rowcount or 0) > 0:
                removed.append(
                    {
                        "id": entity.id,
                        "type": spec.entity_type,
                        "fullyQualifiedName": entity.fully_qualified_name,
                    }
                )
        return {"success": removed, "failed": []}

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

    async def asset_counts(
        self, session: AsyncSession, target_kind: str, target_fqn: str
    ) -> dict:
        if target_kind not in COUNT_TARGET_KINDS:
            raise EntityNotFoundError(f"未知挂载目标类型: {target_kind}")
        target = await self._find_target(session, target_kind, target_fqn)
        condition = EntityRelationEdge.to_id == target.id
        if target_kind in TAG_TARGET_KINDS:
            relation = TAG_EDGE_RELATION
            if target_kind == "classifications":
                # 分类计数聚合其标签族的全部 tagOf 边
                condition = EntityRelationEdge.to_id.in_(
                    select(TagEntity.id).where(
                        TagEntity.fully_qualified_name.like(f"{target_fqn}.%")
                    )
                )
        else:
            relation = ASSET_EDGE_RELATION
        query = (
            select(EntityRelationEdge.from_entity, func.count())
            .where(
                EntityRelationEdge.relation == relation,
                condition,
            )
            .group_by(EntityRelationEdge.from_entity)
        )
        result = await session.execute(query)
        buckets = {entity_type: int(count) for entity_type, count in result.all()}
        return {"count": sum(buckets.values()), "counts": buckets}

    async def _find_target(self, session: AsyncSession, target_kind: str, target_fqn: str):
        repositories = {
            "domain": self.repository,
            "dataProduct": self.data_product_repository,
            "tags": self.tag_repository,
            "classifications": self.classification_repository,
            "glossaryTerm": self.glossary_term_repository,
        }
        repository = repositories.get(target_kind)
        if repository is None:
            raise EntityNotFoundError(f"未知挂载目标类型: {target_kind}")
        target = await repository.get_by_fqn(session, target_fqn)
        if target is None:
            raise EntityNotFoundError(f"{target_kind} 不存在: {target_fqn}")
        return target


domain_service = DomainService()
