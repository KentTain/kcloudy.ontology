"""glossary 治理域服务（术语层级/状态流转/循环父子校验）"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityConflictError, EntityNotFoundError, OntologyError
from ontology.entities import GLOSSARY_SPEC, GLOSSARY_TERM_SPEC
from ontology.models.glossary import GlossaryTermEntity
from ontology.schemas.glossary.glossary import GlossaryTermCreate
from ontology.services.entity.entity_repository import EntityRepository

# 合法状态迁移（OM Draft/Approved/Deprecated/Rejected）
ALLOWED_STATUS_TRANSITIONS = {
    ("Draft", "Approved"),
    ("Draft", "Rejected"),
    ("Approved", "Deprecated"),
    ("Rejected", "Draft"),
    ("Deprecated", "Draft"),
}

# 祖先链安全上限（FQN 层级天然有界，此为防御性上限）
_MAX_ANCESTOR_WALK = 64


class TermStatusError(OntologyError):
    """非法术语状态迁移"""


class GlossaryTermService:
    """术语业务：FQN 由 glossary+父链派生；父变更防环；状态机受控流转"""

    def __init__(self) -> None:
        self.repository: EntityRepository[GlossaryTermEntity] = EntityRepository(GLOSSARY_TERM_SPEC)
        self.glossary_repository = EntityRepository(GLOSSARY_SPEC)

    async def create_term(self, session: AsyncSession, body: dict) -> GlossaryTermEntity:
        """创建术语：校验 glossary/parent 存在性，FQN = glossary.parentChain.name"""
        schema = GlossaryTermCreate(**body)
        # EntityReference dict 形态归一为 FQN（调用方可能整对象透传，监视轮㊼同族反向）
        glossary_ref = schema.glossary
        if isinstance(glossary_ref, dict):
            glossary_ref = (
                glossary_ref.get("fullyQualifiedName") or glossary_ref.get("name") or ""
            )
            if not glossary_ref:
                raise EntityNotFoundError("glossary 引用缺少 fullyQualifiedName/name")
        glossary = await self.glossary_repository.get_by_fqn(session, glossary_ref)
        if glossary is None:
            raise EntityNotFoundError(f"术语表不存在: {schema.glossary}")

        base_fqn = glossary.fully_qualified_name
        parent_fqn = (schema.parent or {}).get("fullyQualifiedName")
        if parent_fqn:
            parent = await self.repository.get_by_fqn(session, parent_fqn)
            if parent is None:
                raise EntityNotFoundError(f"父术语不存在: {parent_fqn}")
            base_fqn = parent.fully_qualified_name

        payload = {k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName")}
        payload.setdefault("status", "Draft")
        payload["glossary"] = {
            "id": glossary.id,
            "type": "glossary",
            "fullyQualifiedName": glossary.fully_qualified_name,
        }
        return await self.repository.create(
            session,
            name=schema.name,
            payload=payload,
            fully_qualified_name=f"{base_fqn}.{schema.name}",
        )

    async def create_many(
        self, session: AsyncSession, bodies: list[dict]
    ) -> list[GlossaryTermEntity]:
        """批量创建术语：逐条走 create_term 语义，任一条失败即抛出由
        调用方整批回滚（服务层不 commit，事务原子性由会话边界保证）"""
        created: list[GlossaryTermEntity] = []
        for body in bodies:
            created.append(await self.create_term(session, body))
        return created

    async def get_by_ids(
        self, session: AsyncSession, ids: list[str]
    ) -> list[GlossaryTermEntity]:
        """按 id 批量取术语：不存在/跨租户 id 静默跳过（OM 行为），
        结果按入参 id 顺序返回"""
        unique_ids = list(dict.fromkeys(ids))
        if not unique_ids:
            return []
        query = select(GlossaryTermEntity).where(
            GlossaryTermEntity.deleted.is_(False),
            GlossaryTermEntity.id.in_(unique_ids),
        )
        result = await session.execute(query)
        found = {entity.id: entity for entity in result.scalars().all()}
        return [found[entity_id] for entity_id in unique_ids if entity_id in found]

    async def set_parent(
        self, session: AsyncSession, term_id: str, new_parent_fqn: str
    ) -> GlossaryTermEntity:
        """变更父术语引用；新父为自身或其后代时拒绝（防环）"""
        entity = await self.repository.require_by_id(session, term_id)

        new_parent = await self.repository.get_by_fqn(session, new_parent_fqn)
        if new_parent is None:
            raise EntityNotFoundError(f"父术语不存在: {new_parent_fqn}")

        # 沿新父祖先链上行，遇自身即成环
        ancestor = new_parent
        for _ in range(_MAX_ANCESTOR_WALK):
            if ancestor.id == entity.id:
                raise EntityConflictError(
                    f"禁止将术语设为自身或其后代的子术语: {new_parent_fqn}"
                )
            next_fqn = (ancestor.payload or {}).get("parent", {}).get("fullyQualifiedName")
            if not next_fqn:
                break
            ancestor = await self.repository.get_by_fqn(session, next_fqn)
            if ancestor is None:
                break

        new_payload = dict(entity.payload or {})
        new_payload["parent"] = {"fullyQualifiedName": new_parent_fqn}
        return await self.repository.update_entity(session, term_id, payload=new_payload)

    async def change_status(
        self, session: AsyncSession, term_id: str, new_status: str
    ) -> GlossaryTermEntity:
        """受控状态流转；非法迁移抛 TermStatusError（400 语义）"""
        entity = await self.repository.require_by_id(session, term_id)
        current = (entity.payload or {}).get("status", "Draft")
        if new_status == current:
            return entity
        if (current, new_status) not in ALLOWED_STATUS_TRANSITIONS:
            raise TermStatusError(f"非法状态迁移: {current} -> {new_status}")
        new_payload = {**entity.payload, "status": new_status}
        return await self.repository.update_entity(session, term_id, payload=new_payload)


glossary_term_service = GlossaryTermService()
