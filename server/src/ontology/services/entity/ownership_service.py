"""资产责任人服务（owner 设置 + "我的数据"聚合视图）"""

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import ASSET_SPECS, ASSET_V2_SPECS
from ontology.models.entity_relation import EntityRelationEdge
from ontology.registry import get_spec_by_collection
from ontology.services.entity.entity_repository import EntityRepository

RELATION_FOLLOWER = "followerOf"

_MY_DATA_SPECS: tuple[tuple[str, object], ...] = (
    *ASSET_SPECS.items(),
    *ASSET_V2_SPECS.items(),
)


class OwnershipService:
    """owner 引用存 payload.owner（OM EntityReference 形态）；我的数据跨资产表聚合"""

    async def set_owner(
        self,
        session: AsyncSession,
        collection_path: str,
        entity_fqn: str,
        owner: dict,
    ):
        repository = EntityRepository(get_spec_by_collection(collection_path))
        entity = await repository.get_by_fqn(session, entity_fqn)
        if entity is None:
            raise EntityNotFoundError(f"实体不存在: {entity_fqn}")
        payload = {**(entity.payload or {}), "owner": owner}
        return await repository.update_entity(session, entity.id, payload=payload)

    async def my_data(
        self, session: AsyncSession, user_id: str, follows: bool = False
    ) -> list[dict]:
        """按 owner.id 聚合当前用户资产；follows=true 叠加 followerOf 关注维度（并集）"""
        items: list[dict] = []
        for entity_type, spec in _MY_DATA_SPECS:
            model = spec.model
            from ontology.common.jsonb_utils import jsonb_extract_text

            conditions = [model.deleted.is_(False)]
            # D8：共享单表（om_asset_entity）必须按 entity_type 隔离
            if "entity_type" in model.__table__.columns:
                conditions.append(model.entity_type == entity_type)
            owner_match = jsonb_extract_text(model.payload, "owner", "id") == user_id
            if follows:
                followed_ids = await self._followed_ids(session, entity_type, user_id)
                conditions.append(or_(owner_match, model.id.in_(followed_ids)))
            else:
                conditions.append(owner_match)

            query = (
                select(model)
                .where(*conditions)
                .order_by(model.fully_qualified_name)
            )
            result = await session.execute(query)
            for entity in result.scalars().all():
                items.append(
                    {
                        "entityType": entity_type,
                        "id": entity.id,
                        "name": entity.name,
                        "fullyQualifiedName": entity.fully_qualified_name,
                        "displayName": (entity.payload or {}).get("displayName"),
                        "owner": (entity.payload or {}).get("owner"),
                    }
                )
        return items

    async def _followed_ids(
        self, session: AsyncSession, entity_type: str, user_id: str
    ) -> list[str]:
        result = await session.execute(
            select(EntityRelationEdge.to_id).where(
                EntityRelationEdge.relation == RELATION_FOLLOWER,
                EntityRelationEdge.from_id == user_id,
                EntityRelationEdge.to_entity == entity_type,
            )
        )
        return [row for row in result.scalars().all()]


ownership_service = OwnershipService()
