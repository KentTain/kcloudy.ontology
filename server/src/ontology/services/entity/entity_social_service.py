"""实体社交服务（design.md D3：followers/vote 复用共享边表）

- followers：entity_relation(relation='followerOf', from=user, to=entity)，
  幂等加/删边，不 bump 实体版本（OM followers 变更不产生新版本）；
  列表端点 GET /{id}/followers（C9，OM List<UserId> 形态）供前端关注态判定，
  消费亦走 myData 关注过滤。
- vote：个体票存 voteOf 边（edge_json.direction = up/down），unVoted 删边；
  实体 payload.votes = {upVotes, downVotes, voters[]} 冗余聚合，写入时
  同事务重算冗余计数并 bump 版本，聚合漂移由集成测试盯防。
"""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.entity.entity_repository import EntityRepository

USER_ENTITY_TYPE = "user"
RELATION_FOLLOWER = "followerOf"
RELATION_VOTE = "voteOf"


class EntitySocialService:
    """followers/vote 通用业务（spec 无关，按 repository 驱动）"""

    async def add_follower(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str, user_id: str
    ):
        entity = await repository.require_by_id(session, entity_id)
        existing = await self._find_edge(
            session, RELATION_FOLLOWER, user_id, entity.id
        )
        if existing is None:
            session.add(
                self._edge(
                    RELATION_FOLLOWER,
                    user_id,
                    entity.id,
                    repository.spec.entity_type,
                    {},
                )
            )
            await session.flush()
        return entity

    async def remove_follower(
        self, session: AsyncSession, repository: EntityRepository, entity_id: str, user_id: str
    ):
        """取消关注：删 followerOf 边（幂等——边不存在时静默返回），不 bump 版本"""
        entity = await repository.require_by_id(session, entity_id)
        await session.execute(
            delete(EntityRelationEdge).where(
                EntityRelationEdge.relation == RELATION_FOLLOWER,
                EntityRelationEdge.from_id == user_id,
                EntityRelationEdge.to_id == entity.id,
            )
        )
        await session.flush()
        return entity

    async def vote(
        self,
        session: AsyncSession,
        repository: EntityRepository,
        entity_id: str,
        user_id: str,
        direction: str,
    ):
        """direction: up / down / unVoted（OM VoteRequest 语义）"""
        if direction not in ("up", "down", "unVoted"):
            from ontology.common.exceptions import OntologyError

            raise OntologyError(f"非法投票方向: {direction}")
        entity = await repository.require_by_id(session, entity_id)
        if direction == "unVoted":
            await session.execute(
                delete(EntityRelationEdge).where(
                    EntityRelationEdge.relation == RELATION_VOTE,
                    EntityRelationEdge.from_id == user_id,
                    EntityRelationEdge.to_id == entity.id,
                )
            )
        else:
            edge = await self._find_edge(session, RELATION_VOTE, user_id, entity.id)
            if edge is None:
                session.add(
                    self._edge(
                        RELATION_VOTE,
                        user_id,
                        entity.id,
                        repository.spec.entity_type,
                        {"direction": direction},
                    )
                )
            else:
                edge.edge_json = {"direction": direction}
            await session.flush()
        # 同事务重算冗余聚合（update_entity 内 bump 版本 + 落历史快照）
        votes = await self._aggregate_votes(session, entity.id)
        payload = {**(entity.payload or {}), "votes": votes}
        return await repository.update_entity(session, entity.id, payload=payload)

    async def follower_ids(self, session: AsyncSession, entity_id: str) -> list[str]:
        result = await session.execute(
            select(EntityRelationEdge.from_id).where(
                EntityRelationEdge.relation == RELATION_FOLLOWER,
                EntityRelationEdge.to_id == entity_id,
            )
        )
        return [row for row in result.scalars().all()]

    def _edge(
        self, relation: str, from_id: str, to_id: str, to_entity_type: str, edge_json: dict
    ):
        return EntityRelationEdge(
            from_id=from_id,
            to_id=to_id,
            from_entity=USER_ENTITY_TYPE,
            to_entity=to_entity_type,
            relation=relation,
            edge_json=edge_json,
            tenant_id=TenantContext.get_tenant_id(),
        )

    async def _find_edge(
        self, session: AsyncSession, relation: str, user_id: str, entity_id: str
    ) -> EntityRelationEdge | None:
        result = await session.execute(
            select(EntityRelationEdge).where(
                EntityRelationEdge.relation == relation,
                EntityRelationEdge.from_id == user_id,
                EntityRelationEdge.to_id == entity_id,
            )
        )
        return result.scalars().first()

    async def _aggregate_votes(self, session: AsyncSession, entity_id: str) -> dict:
        result = await session.execute(
            select(EntityRelationEdge).where(
                EntityRelationEdge.relation == RELATION_VOTE,
                EntityRelationEdge.to_id == entity_id,
            )
        )
        edges = list(result.scalars().all())
        up_voters = [
            {"id": e.from_id, "type": USER_ENTITY_TYPE, "direction": "up"}
            for e in edges
            if e.edge_json.get("direction") == "up"
        ]
        down_voters = [
            {"id": e.from_id, "type": USER_ENTITY_TYPE, "direction": "down"}
            for e in edges
            if e.edge_json.get("direction") == "down"
        ]
        return {
            "upVotes": len(up_voters),
            "downVotes": len(down_voters),
            "voters": up_voters + down_voters,
        }


entity_social_service = EntitySocialService()
