"""标签挂载/摘除服务（任意实体；payload 与 tagOf 边双写；互斥校验）"""

from sqlalchemy import delete, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from ontology.entities import CLASSIFICATION_SPEC, TAG_SPEC
from ontology.models.entity_relation import EntityRelationEdge
from ontology.registry import get_spec_by_collection
from ontology.services.entity.entity_repository import EntityRepository

TAG_EDGE_RELATION = "tagOf"


class TagApplicationService:
    """把标签挂到任意实体 / 从实体摘除（OM addTag/removeTag 语义）"""

    def __init__(self) -> None:
        self.tag_repository = EntityRepository(TAG_SPEC)
        self.classification_repository = EntityRepository(CLASSIFICATION_SPEC)

    def _entity_repository(self, collection_path: str) -> EntityRepository:
        spec = get_spec_by_collection(collection_path)
        return EntityRepository(spec)

    async def apply_tag(
        self,
        session: AsyncSession,
        collection_path: str,
        entity_fqn: str,
        tag_fqn: str,
    ):
        repository = self._entity_repository(collection_path)
        entity = await repository.get_by_fqn(session, entity_fqn)
        if entity is None:
            raise EntityNotFoundError(f"实体不存在: {entity_fqn}")

        tag = await self.tag_repository.get_by_fqn(session, tag_fqn)
        classification_row = None
        if tag is None:
            # OM 语义：tagFQN 允许为分类根（分类级打标，无标签子实体）
            classification_row = await self.classification_repository.get_by_fqn(
                session, tag_fqn
            )
            if classification_row is None:
                raise EntityNotFoundError(f"标签不存在: {tag_fqn}")

        tags = list((entity.payload or {}).get("tags") or [])
        if any(t.get("tagFQN") == tag_fqn for t in tags):
            raise EntityConflictError(f"标签已挂载: {tag_fqn}")

        # 互斥校验：同 mutuallyExclusive 分类下仅允许一个标签
        classification_fqn = (tag.payload or {}).get("classification", {}).get(
            "fullyQualifiedName", tag_fqn.split(".")[0]
        ) if tag is not None else tag_fqn
        classification = await self.classification_repository.get_by_fqn(
            session, classification_fqn
        )
        if classification is not None and (classification.payload or {}).get(
            "mutuallyExclusive"
        ):
            prefix = f"{classification_fqn}."
            if any(t.get("tagFQN", "").startswith(prefix) for t in tags):
                raise EntityConflictError(
                    f"分类 {classification_fqn} 互斥，实体已挂载该分类标签"
                )

        new_payload = dict(entity.payload or {})
        new_payload["tags"] = [*tags, {"tagFQN": tag_fqn, "labelType": "Manual", "state": "Confirmed"}]
        updated = await repository.update_entity(session, entity.id, payload=new_payload)

        # 幂等兜底：payload 与 tagOf 边可能分叉（payload 无标签但边已存在，
        # 如历史写入丢 payload.tags），直接插边触发 uq_entity_relation_edge
        # UniqueViolation——先查边，已存在则补齐 payload 后按幂等成功返回
        to_id = tag.id if tag is not None else classification_row.id
        to_entity = "tag" if tag is not None else "classification"
        existing_edge = (
            await session.execute(
                select(EntityRelationEdge).where(
                    and_(
                        EntityRelationEdge.from_id == entity.id,
                        EntityRelationEdge.to_id == to_id,
                        EntityRelationEdge.relation == TAG_EDGE_RELATION,
                        EntityRelationEdge.tenant_id == TenantContext.get_tenant_id(),
                    )
                )
            )
        ).scalars().first()
        if existing_edge is not None:
            if not any(t.get("tagFQN") == tag_fqn for t in tags):
                new_payload = dict(entity.payload or {})
                new_payload["tags"] = [
                    *tags,
                    {"tagFQN": tag_fqn, "labelType": "Manual", "state": "Confirmed"},
                ]
                updated = await repository.update_entity(
                    session, entity.id, payload=new_payload
                )
            return updated

        edge = EntityRelationEdge(
            from_id=entity.id,
            to_id=to_id,
            from_entity=repository.spec.entity_type,
            to_entity=to_entity,
            relation=TAG_EDGE_RELATION,
            edge_json={"tagFQN": tag_fqn},
            tenant_id=TenantContext.get_tenant_id(),
        )
        session.add(edge)
        await session.flush([edge])
        return updated

    async def remove_tag(
        self,
        session: AsyncSession,
        collection_path: str,
        entity_fqn: str,
        tag_fqn: str,
    ):
        repository = self._entity_repository(collection_path)
        entity = await repository.get_by_fqn(session, entity_fqn)
        if entity is None:
            raise EntityNotFoundError(f"实体不存在: {entity_fqn}")

        tags = list((entity.payload or {}).get("tags") or [])
        if not any(t.get("tagFQN") == tag_fqn for t in tags):
            raise EntityNotFoundError(f"标签未挂载: {tag_fqn}")

        new_payload = dict(entity.payload or {})
        new_payload["tags"] = [t for t in tags if t.get("tagFQN") != tag_fqn]
        updated = await repository.update_entity(session, entity.id, payload=new_payload)

        tag = await self.tag_repository.get_by_fqn(session, tag_fqn)
        if tag is None:
            tag = await self.classification_repository.get_by_fqn(session, tag_fqn)
        if tag is not None:
            query = delete(EntityRelationEdge).where(
                and_(
                    EntityRelationEdge.relation == TAG_EDGE_RELATION,
                    EntityRelationEdge.from_id == entity.id,
                    EntityRelationEdge.to_id == tag.id,
                )
            )
            await session.execute(query)
        return updated


tag_application_service = TagApplicationService()
