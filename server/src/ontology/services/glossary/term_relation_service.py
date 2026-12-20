"""术语类型化关系服务（边表/用量统计/级联清理）"""

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    OntologyError,
)
from ontology.entities import GLOSSARY_TERM_SPEC
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.glossary.term_relation_type_service import term_relation_type_service

# C14：relationType 合法集改租户注册表驱动（term_relation_type_service），
# 旧硬编码 ALLOWED_RELATION_TYPES 移除——系统 12 类随种子/惰性物化入表，
# 未注册类型 400（spec：注册表租户隔离）

EDGE_RELATION = "termRelation"


class InvalidRelationError(OntologyError):
    """非法关系类型"""


class TermRelationService:
    """术语 typed 关系：建立、双向查询、删除、用量统计、级联清理"""

    def __init__(self) -> None:
        self.repository = EntityRepository(GLOSSARY_TERM_SPEC)

    async def add_relation(
        self,
        session: AsyncSession,
        from_term_id: str,
        to_term_id: str,
        relation_type: str,
    ) -> EntityRelationEdge:
        if not await term_relation_type_service.is_registered(session, relation_type):
            raise InvalidRelationError(
                f"非法关系类型: {relation_type}（未在租户关系类型注册表注册，"
                "可经 POST /glossaryTermRelationTypes 自定义）"
            )
        if from_term_id == to_term_id:
            raise EntityConflictError("禁止与自身建立关系")
        for term_id in (from_term_id, to_term_id):
            if await self.repository.get_by_id(session, term_id) is None:
                raise EntityNotFoundError(f"术语不存在: {term_id}")

        # 幂等：同对术语同类关系已存在则直接返回既有边（前端重复提交不再
        # 撞 uq_entity_relation_edge 500，监视轮 ㊼）
        existing = await self._find_existing(session, from_term_id, to_term_id, relation_type)
        if existing is not None:
            return existing

        edge = EntityRelationEdge(
            from_id=from_term_id,
            to_id=to_term_id,
            from_entity="glossaryTerm",
            to_entity="glossaryTerm",
            relation=EDGE_RELATION,
            edge_json={"relationType": relation_type},
            tenant_id=TenantContext.get_tenant_id(),
        )
        session.add(edge)
        try:
            await session.flush([edge])
        except IntegrityError:
            # 同对术语同类关系并发撞 uq_entity_relation_edge（前端重复提交/双击
            # 保存）——边界是幂等资源，冲突即返回既有边而非 500（监视轮 ㊼）
            await session.rollback()
            existing = await self._find_existing(session, from_term_id, to_term_id, relation_type)
            if existing is not None:
                return existing
            raise EntityConflictError("同类关系已存在") from None
        return edge

    async def _find_existing(
        self,
        session: AsyncSession,
        from_term_id: str,
        to_term_id: str,
        relation_type: str,
    ) -> EntityRelationEdge | None:
        """双向查找同对术语的同类关系边（remove 双向删，add 语义同为无向）"""
        query = select(EntityRelationEdge).where(
            EntityRelationEdge.relation == EDGE_RELATION,
            or_(
                (EntityRelationEdge.from_id == from_term_id)
                & (EntityRelationEdge.to_id == to_term_id),
                (EntityRelationEdge.from_id == to_term_id)
                & (EntityRelationEdge.to_id == from_term_id),
            ),
        )
        result = await session.execute(query)
        for edge in result.scalars().all():
            if (edge.edge_json or {}).get("relationType") == relation_type:
                return edge
        return None

    async def remove_relation(
        self,
        session: AsyncSession,
        from_term_id: str,
        to_term_id: str,
    ) -> None:
        query = delete(EntityRelationEdge).where(
            EntityRelationEdge.relation == EDGE_RELATION,
            or_(
                (EntityRelationEdge.from_id == from_term_id)
                & (EntityRelationEdge.to_id == to_term_id),
                (EntityRelationEdge.from_id == to_term_id)
                & (EntityRelationEdge.to_id == from_term_id),
            ),
        )
        await session.execute(query)

    async def list_relations(self, session: AsyncSession, term_id: str) -> list[dict]:
        """双向查询：返回对端术语与关系类型"""
        query = select(EntityRelationEdge).where(
            EntityRelationEdge.relation == EDGE_RELATION,
            or_(
                EntityRelationEdge.from_id == term_id,
                EntityRelationEdge.to_id == term_id,
            ),
        )
        result = await session.execute(query)
        relations = []
        for edge in result.scalars().all():
            other_id = edge.to_id if edge.from_id == term_id else edge.from_id
            relations.append(
                {"termId": other_id, "relationType": (edge.edge_json or {}).get("relationType")}
            )
        return relations

    async def enrich_related_terms(
        self,
        session: AsyncSession,
        entity,
        result: dict,
        fields: set[str] | None = None,
    ) -> None:
        """术语详情 relatedTerms 读面（detail_enricher 钩子）：边表展开为 OM TermRelation 形

        仅显式 fields 请求 relatedTerms 时展开（对齐 OM ?fields= 契约，
        列表端点由工厂约束不调用）；对端软删/缺失时引用退化为 id 占位。
        """
        if fields is not None and "relatedTerms" not in fields:
            return
        relations = await self.list_relations(session, entity.id)
        term_map = {}
        other_ids = [item["termId"] for item in relations]
        if other_ids:
            rows = await session.execute(
                select(self.repository.model).where(self.repository.model.id.in_(other_ids))
            )
            term_map = {row.id: row for row in rows.scalars().all()}
        result["relatedTerms"] = [
            {
                "relationType": item["relationType"],
                "term": {
                    "id": item["termId"],
                    "type": "glossaryTerm",
                    "name": getattr(term_map.get(item["termId"]), "name", None),
                    "fullyQualifiedName": getattr(
                        term_map.get(item["termId"]), "fully_qualified_name", None
                    ),
                    "displayName": (term_map.get(item["termId"]).payload or {}).get("displayName")
                    if term_map.get(item["termId"])
                    else None,
                },
            }
            for item in relations
        ]

    async def relation_type_usage(self, session: AsyncSession) -> list[dict]:
        """按 relationType 统计用量（对齐 OM /relationTypes/usage）"""
        query = (
            select(
                EntityRelationEdge.edge_json["relationType"].astext.label("relation_type"),
                func.count().label("count"),
            )
            .where(EntityRelationEdge.relation == EDGE_RELATION)
            .group_by("relation_type")
            .order_by(func.count().desc())
        )
        result = await session.execute(query)
        return [
            {"relationType": relation_type, "count": int(count)}
            for relation_type, count in result.all()
        ]

    async def delete_term(self, session: AsyncSession, term_id: str):
        """软删术语并级联清理其全部关系边（spec：禁止悬空边）"""
        entity = await self.repository.soft_delete(session, term_id)
        await self._cleanup_edges_for(session, term_id)
        return entity

    async def _cleanup_edges_for(self, session: AsyncSession, term_id: str) -> None:
        query = delete(EntityRelationEdge).where(
            EntityRelationEdge.relation == EDGE_RELATION,
            or_(EntityRelationEdge.from_id == term_id, EntityRelationEdge.to_id == term_id),
        )
        await session.execute(query)


term_relation_service = TermRelationService()
