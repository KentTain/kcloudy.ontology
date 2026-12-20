"""标签识别器反馈闭环服务（OM RecognizerFeedback 等价，design.md D4）

反馈记录落共享边表（relation=feedbackOf，from=反馈记录、to=tag，
edge_json 存反馈体与复核状态）。状态机 pending → accepted/rejected，
终态不可回退（服务层 fail-loud）。
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.ctx import get_user_id
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError, OntologyError
from ontology.common.jsonb_utils import jsonb_extract_text
from ontology.entities import TAG_SPEC
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.entity.entity_repository import EntityRepository

FEEDBACK_EDGE_RELATION = "feedbackOf"
FEEDBACK_PENDING = "pending"
FEEDBACK_TERMINAL_STATES = ("accepted", "rejected")


class FeedbackStateError(OntologyError):
    """非法反馈状态流转（终态回退/非法目标状态）"""


class TagFeedbackService:
    """标签反馈：提交、复核（受控状态机）、按标签列举、待复核清单"""

    def __init__(self) -> None:
        self.tag_repository = EntityRepository(TAG_SPEC)

    async def submit(self, session: AsyncSession, tag_fqn: str, body: dict) -> dict:
        tag = await self.tag_repository.get_by_fqn(session, tag_fqn)
        if tag is None:
            raise EntityNotFoundError(f"标签不存在: {tag_fqn}")
        user_id = body.get("updatedBy") or get_user_id()
        edge = EntityRelationEdge(
            # 反馈记录本身作为 from 侧（合成 id），同一用户可多次提交
            from_id=uuid.uuid4().hex,
            to_id=tag.id,
            from_entity="feedbackRecord",
            to_entity="tag",
            relation=FEEDBACK_EDGE_RELATION,
            edge_json={
                "description": body.get("description", ""),
                "status": FEEDBACK_PENDING,
                "updatedBy": str(user_id) if user_id else None,
                "reviewedBy": None,
            },
            tenant_id=TenantContext.get_tenant_id(),
        )
        session.add(edge)
        await session.flush([edge])
        return self._to_dict(edge)

    async def review(self, session: AsyncSession, feedback_id: str, body: dict) -> dict:
        target_status = body.get("status")
        if target_status not in FEEDBACK_TERMINAL_STATES:
            raise FeedbackStateError(
                f"非法复核状态: {target_status}（允许: {list(FEEDBACK_TERMINAL_STATES)}）"
            )
        edge = await self._get_feedback(session, feedback_id)
        state = edge.edge_json or {}
        if state.get("status") != FEEDBACK_PENDING:
            raise FeedbackStateError(
                f"反馈已终态({state.get('status')})，禁止回退或重复复核"
            )
        reviewer = body.get("reviewedBy") or get_user_id()
        edge.edge_json = {
            **state,
            "status": target_status,
            "reviewedBy": str(reviewer) if reviewer else None,
        }
        await session.flush([edge])
        return self._to_dict(edge)

    async def list_by_tag(self, session: AsyncSession, tag_fqn: str) -> list[dict]:
        tag = await self.tag_repository.get_by_fqn(session, tag_fqn)
        if tag is None:
            raise EntityNotFoundError(f"标签不存在: {tag_fqn}")
        query = (
            select(EntityRelationEdge)
            .where(
                EntityRelationEdge.relation == FEEDBACK_EDGE_RELATION,
                EntityRelationEdge.to_id == tag.id,
            )
            .order_by(EntityRelationEdge.created_at.desc())
        )
        result = await session.execute(query)
        return [self._to_dict(edge) for edge in result.scalars().all()]

    async def pending_list(self, session: AsyncSession) -> list[dict]:
        query = (
            select(EntityRelationEdge)
            .where(
                EntityRelationEdge.relation == FEEDBACK_EDGE_RELATION,
                jsonb_extract_text(EntityRelationEdge.edge_json, "status")
                == FEEDBACK_PENDING,
            )
            .order_by(EntityRelationEdge.created_at.desc())
        )
        result = await session.execute(query)
        return [self._to_dict(edge) for edge in result.scalars().all()]

    async def _get_feedback(
        self, session: AsyncSession, feedback_id: str
    ) -> EntityRelationEdge:
        query = select(EntityRelationEdge).where(
            EntityRelationEdge.id == feedback_id,
            EntityRelationEdge.relation == FEEDBACK_EDGE_RELATION,
        )
        result = await session.execute(query)
        edge = result.scalars().first()
        if edge is None:
            raise EntityNotFoundError(f"反馈不存在: {feedback_id}")
        return edge

    async def get_recognizers(self, session: AsyncSession, tag_fqn: str):
        tag = await self.tag_repository.get_by_fqn(session, tag_fqn)
        if tag is None:
            raise EntityNotFoundError(f"标签不存在: {tag_fqn}")
        return (tag.payload or {}).get("recognizers", [])

    async def set_recognizers(
        self, session: AsyncSession, tag_fqn: str, recognizers: list[dict]
    ):
        """识别器配置写入 payload 顶层（经 update_entity 版本随写递增）"""
        tag = await self.tag_repository.get_by_fqn(session, tag_fqn)
        if tag is None:
            raise EntityNotFoundError(f"标签不存在: {tag_fqn}")
        payload = {**(tag.payload or {}), "recognizers": recognizers}
        return await self.tag_repository.update_entity(session, tag.id, payload=payload)

    @staticmethod
    def _to_dict(edge: EntityRelationEdge) -> dict:
        state = edge.edge_json or {}
        return {
            "id": edge.id,
            "tagId": edge.to_id,
            "description": state.get("description", ""),
            "status": state.get("status", FEEDBACK_PENDING),
            "updatedBy": state.get("updatedBy"),
            "reviewedBy": state.get("reviewedBy"),
        }


tag_feedback_service = TagFeedbackService()
