"""enrich_term_count 单元测试：分类/术语库侧栏 termCount 回填"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.entities import TAG_SPEC
from ontology.services.entity.entity_serializer import enrich_term_count


@pytest.mark.unit
@pytest.mark.asyncio
class TestEnrichTermCount:
    def _session(self, child_fqns: list[str]) -> AsyncMock:
        session = AsyncMock()
        children = [SimpleNamespace(fully_qualified_name=fqn) for fqn in child_fqns]
        result = MagicMock()
        result.scalars.return_value.all.return_value = children
        session.execute = AsyncMock(return_value=result)
        return session

    async def test_counts_prefix_children(self):
        # Tier 分类下 5 个标签 + Certification 3 个 + PII 3 个（模拟混库单表形态）
        children = (
            [f"Tier.Tier{i}" for i in range(1, 6)]
            + ["Certification.Gold", "Certification.Silver", "Certification.Bronze"]
            + ["PII.None", "PII.NonSensitive", "PII.Sensitive"]
        )
        entities = [None, None, None]
        results = [
            {"fullyQualifiedName": "Tier"},
            {"fullyQualifiedName": "Certification"},
            {"fullyQualifiedName": "PII"},
        ]
        session = self._session(children)
        await enrich_term_count(session, entities, results, {"termCount"}, TAG_SPEC.model)
        assert [r["termCount"] for r in results] == [5, 3, 3]

    async def test_skips_when_field_not_requested(self):
        session = self._session(["Tier.Tier1"])
        results = [{"fullyQualifiedName": "Tier"}]
        await enrich_term_count(session, [], results, {"owners"}, TAG_SPEC.model)
        assert "termCount" not in results[0]

    async def test_fields_none_counts_all(self):
        session = self._session(["术语库A.订单", "术语库A.订单.子术语"])
        results = [{"fullyQualifiedName": "术语库A"}]
        await enrich_term_count(session, [None], results, None, TAG_SPEC.model)
        # 前缀统计含孙辈（术语库 termCount = 全量术语）
        assert results[0]["termCount"] == 2

    async def test_no_children_zero(self):
        session = self._session([])
        results = [{"fullyQualifiedName": "Tier"}]
        await enrich_term_count(session, [None], results, {"termCount"}, TAG_SPEC.model)
        assert results[0]["termCount"] == 0
