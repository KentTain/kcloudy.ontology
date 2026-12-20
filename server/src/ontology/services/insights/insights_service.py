"""数据洞察聚合服务（覆盖占比/类型分布/术语覆盖，近实时 SQL 聚合）"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.jsonb_utils import jsonb_extract, jsonb_extract_text
from ontology.entities import ASSET_SPECS
from ontology.models.glossary import GlossaryTermEntity


class InsightsService:
    """资产治理覆盖洞察（对齐 OM DataInsight 口径子集）"""

    async def overview(self, session: AsyncSession, *, tenant_id: str | None = None) -> dict:
        """资产治理总览聚合；tenant_id 显式传入时按租户过滤（调度器上下文无租户自动过滤）"""
        total = 0
        with_description = 0
        with_owner = 0
        with_tags = 0
        by_type: list[dict] = []

        for entity_type, spec in ASSET_SPECS.items():
            model = spec.model
            base = model.deleted.is_(False)
            if tenant_id:
                base = base & (model.tenant_id == tenant_id)
            # 计数走实体列形态（func.count(model.id)）：纯聚合 select_from 形态
            # 不进 column_descriptions，租户自动过滤（with_loader_criteria）不生效
            count = int(
                (
                    await session.execute(select(func.count(model.id)).where(base))
                ).scalar_one()
            )
            if count:
                by_type.append({"name": entity_type, "count": count})
            total += count

            description_expr = jsonb_extract_text(model.payload, "description")
            owner_expr = jsonb_extract_text(model.payload, "owner", "id")
            tags_expr = jsonb_extract(model.payload, "tags")

            with_description += int(
                (
                    await session.execute(
                        select(func.count(model.id)).where(
                            base, description_expr.isnot(None), description_expr != ""
                        )
                    )
                ).scalar_one()
            )
            with_owner += int(
                (
                    await session.execute(
                        select(func.count(model.id)).where(base, owner_expr.isnot(None))
                    )
                ).scalar_one()
            )
            with_tags += int(
                (
                    await session.execute(
                        select(func.count(model.id)).where(
                            base,
                            func.jsonb_typeof(tags_expr) == "array",
                            func.jsonb_array_length(tags_expr) > 0,
                        )
                    )
                ).scalar_one()
            )

        term_base = GlossaryTermEntity.deleted.is_(False)
        if tenant_id:
            term_base = term_base & (GlossaryTermEntity.tenant_id == tenant_id)
        term_count = int(
            (
                await session.execute(
                    select(func.count(GlossaryTermEntity.id)).where(term_base)
                )
            ).scalar_one()
        )

        def ratio(numerator: int) -> float:
            return round(numerator / total, 4) if total else 0.0

        return {
            "totalAssets": total,
            "assetsByType": sorted(by_type, key=lambda item: -item["count"]),
            "coverage": {
                "withDescription": {"count": with_description, "ratio": ratio(with_description)},
                "withOwner": {"count": with_owner, "ratio": ratio(with_owner)},
                "withTags": {"count": with_tags, "ratio": ratio(with_tags)},
            },
            "glossaryTerms": term_count,
        }


insights_service = InsightsService()
