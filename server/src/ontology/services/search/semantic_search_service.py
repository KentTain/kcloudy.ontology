"""语义检索服务（C7 D1/D2）：semantic / similar / recommendations 三引擎

pgvector 承接 OM RdfResource 语义三端点（路径含 rdf 前缀但无 RDF 依赖）：
- semantic：q 向量化 -> 跨可检索实体族向量召回，score = 1 - distance；
- similar：目标实体向量邻域，排除自身；无向量空列表 + vectorReady 信号；
- recommendations：用户近期 entityView 事件实体向量邻域（LEAST 多 seed
  距离），tag/domain 共现加权，排除已浏览；无历史回退热门 TopN
  （om_report_data webAnalyticsEntityView 聚合）。
嵌入提供方异常统一 HTTPException 503（对齐 OM RDF 未启用语义）。
"""

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import and_, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from ontology.common.paging import build_paging
from ontology.entities import GLOSSARY_TERM_SPEC, EntitySpec
from ontology.models.insights import OmWebAnalyticEvent
from ontology.models.embedding import EntityEmbedding
from ontology.models.insights import OmReportData
from ontology.services.search import search_service as search_module
from ontology.services.entity.entity_repository import EntityRepository

_SEARCHABLE_SPECS = search_module._SEARCHABLE_SPECS
_TOP_K = search_module._TOP_K
_TABLE_CONDITIONS = search_module._table_conditions
_SERIALIZE = search_module.SearchService._serialize

WEB_ANALYTICS_ENTITY_VIEW = "webAnalyticsEntityView"
RECENT_WINDOW_DAYS = 30
TAG_COOCUR_WEIGHT = 0.1
DOMAIN_COOCUR_WEIGHT = 0.1


def _spec_or_404(entity_type: str) -> EntitySpec:
    spec = _SEARCHABLE_SPECS.get(entity_type)
    if spec is None:
        raise HTTPException(status_code=404, detail=f"实体类型不存在: {entity_type}")
    return spec


async def _embed_query(q: str) -> list[float]:
    try:
        vectors = await search_module.get_embedding_provider().embed([q])
        return vectors[0]
    except Exception as error:  # noqa: BLE001
        raise HTTPException(
            status_code=503, detail=f"嵌入提供方不可用: {error}"
        ) from error


def _neighborhood_query(spec: EntitySpec, q_embedding: list[float], *, exclude_ids=None):
    """单实体族向量邻域：复用 _vector_query 同形态（score = 1 - distance）

    距离右值直接传 list：pgvector 绑定处理器自行序列化，预格式化字符串
    会被二次转换抛 ValueError（_vector_query 同修）。
    """
    model = spec.model
    distance = EntityEmbedding.embedding.cosine_distance(q_embedding).label("distance")
    query = (
        select(
            model.id.label("id"),
            model.name.label("name"),
            model.fully_qualified_name.label("fqn"),
            model.payload.label("payload"),
            literal(spec.entity_type).label("entity_type"),
            distance,
        )
        .join(
            EntityEmbedding,
            and_(
                EntityEmbedding.entity_id == model.id,
                EntityEmbedding.entity_type == spec.entity_type,
            ),
        )
        .where(*_TABLE_CONDITIONS(spec, search_module.SearchFilters()))
        .order_by(distance.asc())
        .limit(_TOP_K)
    )
    if exclude_ids:
        query = query.where(model.id.notin_(list(exclude_ids)))
    return query


def _payload_tags(payload: dict | None) -> set[str]:
    tags = (payload or {}).get("tags") or []
    return {
        item.get("tagFQN")
        for item in tags
        if isinstance(item, dict) and item.get("tagFQN")
    }


def _payload_domain(payload: dict | None) -> str | None:
    domain = (payload or {}).get("domain") or {}
    if isinstance(domain, dict):
        return domain.get("fullyQualifiedName")
    return None


class SemanticSearchService:
    """OM 形态语义三引擎（pgvector 承接）"""

    async def semantic_search(
        self,
        session: AsyncSession,
        q: str,
        entity_type: str | None = None,
        *,
        limit: int = 10,
        offset: int = 0,
    ) -> dict:
        """跨实体族向量召回；entityType 过滤收敛 spec 集"""
        if not q or not q.strip():
            raise HTTPException(status_code=400, detail="检索词不能为空")
        specs = (
            [_spec_or_404(entity_type)] if entity_type else list(_SEARCHABLE_SPECS.values())
        )
        q_embedding = await _embed_query(q)

        candidates: list[tuple[float, dict]] = []
        for spec in specs:
            result = await session.execute(
                _neighborhood_query(spec, q_embedding)
            )
            for row in result.mappings().all():
                candidates.append((1.0 - row["distance"], dict(row)))

        candidates.sort(key=lambda pair: pair[0], reverse=True)
        deduped: dict[tuple, dict] = {}
        for _, row in candidates:
            key = (row["entity_type"], row["id"])
            deduped.setdefault(key, row)

        total = len(deduped)
        page = list(deduped.values())[offset : offset + limit]
        return {
            "data": [_SERIALIZE(row) for row in page],
            "total": total,
            "paging": build_paging(offset=offset, limit=limit, total=total),
        }

    async def similar_entities(
        self,
        session: AsyncSession,
        entity_type: str,
        entity_id: str,
        *,
        limit: int = 10,
    ) -> dict:
        """实体向量邻域，排除自身；无向量空列表 + vectorReady 缺失信号"""
        spec = _spec_or_404(entity_type)
        source = await EntityRepository(spec).get_by_id(session, entity_id)
        if source is None:
            raise HTTPException(status_code=404, detail="实体不存在")

        embedding_row = (
            await session.execute(
                select(EntityEmbedding).where(
                    EntityEmbedding.entity_type == entity_type,
                    EntityEmbedding.entity_id == entity_id,
                )
            )
        ).scalars().first()
        if embedding_row is None:
            return {"data": [], "total": 0, "vectorReady": False}

        result = await session.execute(
            _neighborhood_query(
                spec,
                list(embedding_row.embedding),
                exclude_ids={entity_id},
            )
        )
        rows = [
            dict(row) for row in result.mappings().all()[:limit]
        ]
        rows.sort(key=lambda row: row["distance"])
        return {
            "data": [_SERIALIZE(row) for row in rows],
            "total": len(rows),
            "vectorReady": True,
        }

    async def term_suggestions(
        self,
        session: AsyncSession,
        entity_type: str,
        entity_id: str,
        *,
        limit: int = 10,
    ) -> dict:
        """资产术语建议（C14 D1）：实体向量 seed → glossaryTerm 近邻 + 共现加分

        排除实体 payload.tags 已绑术语 FQN（glossary-as-tags 通道）；
        实体侧缺向量 vectorReady=false；术语侧全量缺向量同样 false
        （EXISTS 探测仅在零候选时发生）。reasons 按命中加分项生成。
        """
        spec = _spec_or_404(entity_type)
        source = await EntityRepository(spec).get_by_id(session, entity_id)
        if source is None:
            raise HTTPException(status_code=404, detail="实体不存在")

        embedding_row = (
            await session.execute(
                select(EntityEmbedding).where(
                    EntityEmbedding.entity_type == entity_type,
                    EntityEmbedding.entity_id == entity_id,
                )
            )
        ).scalars().first()
        if embedding_row is None:
            return {"data": [], "total": 0, "vectorReady": False}

        source_tags = _payload_tags(source.payload)
        source_domains = {_payload_domain(source.payload)} - {None}
        result = await session.execute(
            self._multi_seed_query(
                GLOSSARY_TERM_SPEC,
                [entity_id],
                exclude_ids=set(),
                seed_entity_type=entity_type,
                exclude_fqns=source_tags,
            )
        )
        rows = [dict(row) for row in result.mappings().all()]
        if not rows:
            has_term_vectors = (
                await session.execute(
                    select(EntityEmbedding.entity_id)
                    .where(EntityEmbedding.entity_type == GLOSSARY_TERM_SPEC.entity_type)
                    .limit(1)
                )
            ).scalars().first()
            return {
                "data": [],
                "total": 0,
                "vectorReady": has_term_vectors is not None,
            }

        candidates: list[tuple[float, dict]] = []
        for row in rows:
            payload = row["payload"] or {}
            tag_common = len(_payload_tags(payload) & source_tags)
            domain_hit = _payload_domain(payload) in source_domains
            score = (
                1.0
                - row["distance"]
                + TAG_COOCUR_WEIGHT * tag_common
                + DOMAIN_COOCUR_WEIGHT * (1 if domain_hit else 0)
            )
            reasons = ["语义相似"]
            if tag_common:
                reasons.append(f"共享标签 ×{tag_common}")
            if domain_hit:
                reasons.append("同域")
            item = _SERIALIZE(row)
            item["score"] = score
            item["reasons"] = reasons
            candidates.append((score, item))

        candidates.sort(key=lambda pair: pair[0], reverse=True)
        page = [item for _, item in candidates[:limit]]
        return {"data": page, "total": len(candidates), "vectorReady": True}

    async def recommendations(
        self,
        session: AsyncSession,
        user_id: str,
        *,
        limit: int = 10,
    ) -> dict:
        """浏览事件实体向量邻域 + tag/domain 共现加权；无历史回退热门 TopN"""
        from iam.models.user import User

        user = (
            await session.execute(select(User).where(User.id == user_id))
        ).scalars().first()
        if user is None:
            raise HTTPException(status_code=404, detail="用户不存在")

        viewed = await self._recent_viewed_events(session, user_id)
        if not viewed:
            return await self._hot_fallback(session, limit)

        browsed_by_type, viewed_rows = await self._resolve_browsed(session, viewed)
        seed_ids_by_type = await self._seed_ids(session, browsed_by_type)
        if not any(seed_ids_by_type.values()):
            return await self._hot_fallback(session, limit)

        viewed_tags: set[str] = set()
        viewed_domains: set[str] = set()
        for row in viewed_rows:
            viewed_tags |= _payload_tags(row.payload)
            domain = _payload_domain(row.payload)
            if domain:
                viewed_domains.add(domain)

        candidates: list[tuple[float, dict]] = []
        for entity_type, seed_ids in seed_ids_by_type.items():
            if not seed_ids:
                continue
            spec = _SEARCHABLE_SPECS[entity_type]
            browsed_ids = {row.id for row in browsed_by_type.get(entity_type, [])}
            result = await session.execute(
                self._multi_seed_query(spec, seed_ids, exclude_ids=browsed_ids)
            )
            for mapping in result.mappings().all():
                row = dict(mapping)
                payload = row["payload"] or {}
                tag_common = len(_payload_tags(payload) & viewed_tags)
                domain_common = 1 if _payload_domain(payload) in viewed_domains else 0
                score = (
                    1.0
                    - row["distance"]
                    + TAG_COOCUR_WEIGHT * tag_common
                    + DOMAIN_COOCUR_WEIGHT * domain_common
                )
                candidates.append((score, row))

        candidates.sort(key=lambda pair: pair[0], reverse=True)
        deduped: dict[tuple, dict] = {}
        for _, row in candidates:
            deduped.setdefault((row["entity_type"], row["id"]), row)
        page = list(deduped.values())[:limit]
        return {"data": [_SERIALIZE(row) for row in page], "total": len(deduped)}

    async def _recent_viewed_events(
        self, session: AsyncSession, user_id: str
    ) -> list[OmWebAnalyticEvent]:
        since = datetime.now(timezone.utc) - timedelta(days=RECENT_WINDOW_DAYS)
        result = await session.execute(
            select(OmWebAnalyticEvent)
            .where(
                OmWebAnalyticEvent.user_id == user_id,
                OmWebAnalyticEvent.event_type == "entityView",
                OmWebAnalyticEvent.event_ts >= since,
            )
            .order_by(OmWebAnalyticEvent.event_ts.desc())
        )
        return list(result.scalars().all())

    async def _resolve_browsed(
        self, session: AsyncSession, events: list[OmWebAnalyticEvent]
    ) -> tuple[dict[str, list], list]:
        """事件 FQN 按 spec 批量解析实体行（排除已删除/不存在引用）"""
        fqns_by_type: dict[str, list[str]] = {}
        for event in events:
            bucket = fqns_by_type.setdefault(event.entity_type, [])
            if event.entity_fqn not in bucket:
                bucket.append(event.entity_fqn)

        browsed_by_type: dict[str, list] = {}
        ordered_rows: list = []
        for entity_type, fqns in fqns_by_type.items():
            spec = _SEARCHABLE_SPECS.get(entity_type)
            if spec is None:
                continue
            rows = await EntityRepository(spec).get_by_fqns(session, fqns)
            browsed_by_type[entity_type] = rows
            ordered_rows.extend(rows)
        return browsed_by_type, ordered_rows

    async def _seed_ids(
        self, session: AsyncSession, browsed_by_type: dict[str, list]
    ) -> dict[str, list[str]]:
        seed_ids_by_type: dict[str, list[str]] = {}
        for entity_type, rows in browsed_by_type.items():
            ids = [row.id for row in rows]
            if not ids:
                seed_ids_by_type[entity_type] = []
                continue
            result = await session.execute(
                select(EntityEmbedding.entity_id).where(
                    EntityEmbedding.entity_type == entity_type,
                    EntityEmbedding.entity_id.in_(ids),
                )
            )
            seed_ids_by_type[entity_type] = [
                entity_id for entity_id in result.scalars().all()
            ]
        return seed_ids_by_type

    def _multi_seed_query(
        self,
        spec: EntitySpec,
        seed_ids: list[str],
        *,
        exclude_ids: set[str],
        seed_entity_type: str | None = None,
        exclude_fqns: set[str] | None = None,
    ):
        """多 seed 邻域：LEAST 语义 = JOIN seed 后按候选取 min 距离

        seed_entity_type 缺省同候选族（recommendations 场景）；
        术语建议场景跨族 seed（资产向量 → glossaryTerm 候选）显式传入。
        """
        model = spec.model
        seed_alias = aliased(EntityEmbedding)
        distance = func.min(
            EntityEmbedding.embedding.cosine_distance(seed_alias.embedding)
        ).label("distance")
        query = (
            select(
                model.id.label("id"),
                model.name.label("name"),
                model.fully_qualified_name.label("fqn"),
                model.payload.label("payload"),
                literal(spec.entity_type).label("entity_type"),
                distance,
            )
            .join(
                EntityEmbedding,
                and_(
                    EntityEmbedding.entity_id == model.id,
                    EntityEmbedding.entity_type == spec.entity_type,
                ),
            )
            .join(
                seed_alias,
                and_(
                    seed_alias.entity_type == (seed_entity_type or spec.entity_type),
                    seed_alias.entity_id.in_(seed_ids),
                ),
            )
            .where(model.id.notin_(list(exclude_ids)),
                   *_TABLE_CONDITIONS(spec, search_module.SearchFilters()))
            .group_by(model.id, model.name, model.fully_qualified_name, model.payload)
            .order_by(distance.asc())
            .limit(_TOP_K)
        )
        if exclude_fqns:
            query = query.where(model.fully_qualified_name.notin_(list(exclude_fqns)))
        return query

    async def _hot_fallback(self, session: AsyncSession, limit: int) -> dict:
        """无历史回退：webAnalyticsEntityView 聚合 TopN（保持聚合序）；无聚合则空"""
        report_row = (
            await session.execute(
                select(OmReportData)
                .where(OmReportData.report_data_type == WEB_ANALYTICS_ENTITY_VIEW)
                .order_by(OmReportData.data_date.desc())
                .limit(1)
            )
        ).scalars().first()
        if report_row is None:
            return {"data": [], "total": 0}

        items = (report_row.data or {}).get("items") or []
        fqns_by_type: dict[str, list[str]] = {}
        for item in items:
            entity_type = item.get("entityType")
            fqn = item.get("entityFqn")
            if not entity_type or not fqn or entity_type not in _SEARCHABLE_SPECS:
                continue
            bucket = fqns_by_type.setdefault(entity_type, [])
            if fqn not in bucket:
                bucket.append(fqn)

        rows_by_fqn: dict[tuple[str, str], object] = {}
        for entity_type, fqns in fqns_by_type.items():
            spec = _SEARCHABLE_SPECS[entity_type]
            for row in await EntityRepository(spec).get_by_fqns(session, fqns):
                rows_by_fqn[(entity_type, row.fully_qualified_name)] = (spec, row)

        ordered: list[dict] = []
        seen: set[tuple[str, str]] = set()
        for item in items:
            key = (item.get("entityType"), item.get("entityFqn"))
            if key in seen or key not in rows_by_fqn:
                continue
            seen.add(key)
            spec, row = rows_by_fqn[key]
            ordered.append(_entity_card(spec, row))
        page = ordered[:limit]
        return {"data": page, "total": len(ordered)}


def _entity_card(spec: EntitySpec, row) -> dict:
    payload = dict(row.payload or {})
    payload.pop("tags", None)
    return {
        "entityType": spec.entity_type,
        "id": row.id,
        "name": row.name,
        "fullyQualifiedName": row.fully_qualified_name,
        "displayName": payload.get("displayName"),
        "description": payload.get("description"),
    }


semantic_search_service = SemanticSearchService()
