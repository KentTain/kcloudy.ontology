"""classification 治理域服务（标签 FQN 派生与分类校验）"""

from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import CLASSIFICATION_SPEC, TAG_SPEC
from ontology.models.classification import TagEntity
from ontology.schemas.classification.classification import TagCreate
from ontology.services.entity.entity_repository import EntityRepository


class TagService:
    """标签业务：FQN = classification.fqn.name；分类必须存在"""

    def __init__(self) -> None:
        self.repository: EntityRepository[TagEntity] = EntityRepository(TAG_SPEC)
        self.classification_repository = EntityRepository(CLASSIFICATION_SPEC)

    async def create_tag(self, session: AsyncSession, body: dict) -> TagEntity:
        schema = TagCreate(**body)
        classification = await self.classification_repository.get_by_fqn(
            session, schema.classification
        )
        if classification is None:
            raise EntityNotFoundError(f"分类不存在: {schema.classification}")

        payload = {k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName")}
        payload["classification"] = {
            "id": classification.id,
            "type": "classification",
            "fullyQualifiedName": classification.fully_qualified_name,
        }
        return await self.repository.create(
            session,
            name=schema.name,
            payload=payload,
            fully_qualified_name=f"{classification.fully_qualified_name}.{schema.name}",
        )


tag_service = TagService()
