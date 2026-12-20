"""规则推理服务单元测试（C13 add-ontology-rule-inference）

覆盖：注册表清单/开关合并、_ancestor_fqns 纯函数、apply 分派与输入校验
（400/404）、子树展开与继承推理的响应形态（mock 会话，真库行为由集成测试盯防）。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.services.rule import rule_inference_service as ris
from ontology.services.rule.rule_inference_service import (
    RULES,
    RuleNotFoundError,
    _ancestor_fqns,
    list_rule_definitions,
    rule_inference_service,
)


def _session(rows=None) -> AsyncMock:
    session = AsyncMock()
    session.execute = AsyncMock(return_value=_result(all_=rows or []))
    session.info = {}
    return session


def _result(first=None, all_=None) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    result.scalars.return_value.all.return_value = all_ or []
    return result


def _tag(fqn: str, display_name: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"tag-{fqn}",
        name=fqn.rsplit(".", 1)[-1],
        fully_qualified_name=fqn,
        payload={"displayName": display_name} if display_name else {},
        deleted=False,
    )


@pytest.mark.unit
class TestRuleRegistry:
    def test_registry_contains_four_rules(self):
        assert set(RULES) == {
            "tag-subtree-expansion",
            "tag-inheritance",
            "term-hierarchy-closure",
            "lineage-impact-closure",
        }

    def test_definitions_shape(self):
        definitions = list_rule_definitions()
        assert len(definitions) == 4
        for item in definitions:
            assert {"code", "name", "description", "category", "inputHint"} <= set(item)

    async def test_list_rules_merges_flag(self, monkeypatch):
        async def fake_flags(session):
            return {"rule_inference_enabled": False}

        monkeypatch.setattr(ris, "get_feature_flags", fake_flags)
        rules = await rule_inference_service.list_rules(_session())
        assert len(rules) == 4
        assert all(item["enabled"] is False for item in rules)


@pytest.mark.unit
class TestAncestorFqns:
    def test_multi_segment(self):
        assert _ancestor_fqns("DS.High.Income") == ["DS.High", "DS"]

    def test_single_segment_has_no_ancestor(self):
        assert _ancestor_fqns("DS") == []

    def test_invalid_fqn_raises(self):
        from ontology.common.exceptions import InvalidFqnError

        with pytest.raises(InvalidFqnError):
            _ancestor_fqns("DS..Bad")


@pytest.mark.unit
@pytest.mark.asyncio
class TestApplyDispatch:
    async def test_unknown_rule_404(self):
        with pytest.raises(RuleNotFoundError):
            await rule_inference_service.apply(_session(), "no-such-rule", {})

    async def test_missing_input_400(self):
        with pytest.raises(EntityValidationError):
            await rule_inference_service.apply(_session(), "tag-subtree-expansion", {})

    async def test_invalid_direction_400(self):
        session = _session()
        with pytest.raises(EntityValidationError):
            await rule_inference_service.apply(
                session,
                "term-hierarchy-closure",
                {"termFqn": "G.T", "direction": "sideways"},
            )


@pytest.mark.unit
@pytest.mark.asyncio
class TestExpandTagSubtree:
    async def test_subtree_shape_and_levels(self):
        # mock 返回即 SQL 结果集（fqn == DS.High OR LIKE 'DS.High.%'——DS 本身不命中）
        rows = [
            _tag("DS.High", "高敏"),
            _tag("DS.High.Income", "收入"),
        ]
        result = await rule_inference_service.expand_tag_subtree(_session(rows), "DS.High")
        assert result["rootTagFqn"] == "DS.High"
        assert result["total"] == 2
        assert [tag["tagFqn"] for tag in result["tags"]] == ["DS.High", "DS.High.Income"]
        assert [tag["level"] for tag in result["tags"]] == [0, 1]

    async def test_root_not_found_404(self):
        with pytest.raises(EntityNotFoundError):
            await rule_inference_service.expand_tag_subtree(_session([]), "DS.Missing")


@pytest.mark.unit
@pytest.mark.asyncio
class TestEffectiveTags:
    async def _seed_entity(self, monkeypatch, payload_tags):
        entity = SimpleNamespace(
            id="e1",
            fully_qualified_name="pg.crm.orders",
            payload={"tags": payload_tags},
        )

        async def fake_get_by_fqn(self, session, fqn, **kwargs):
            return entity

        monkeypatch.setattr(ris.EntityRepository, "get_by_fqn", fake_get_by_fqn)

    async def test_inferred_and_skipped(self, monkeypatch):
        await self._seed_entity(
            monkeypatch,
            [{"tagFQN": "DS.High.Income", "labelType": "Manual", "state": "Confirmed"}],
        )

        async def fake_get_by_fqns(self, session, fqns, **kwargs):
            # 仅 DS.High 存在；DS（分类级 FQN 不在 tag 表）视为缺失 → skipped
            return [_tag("DS.High")]

        monkeypatch.setattr(ris.EntityRepository, "get_by_fqns", fake_get_by_fqns)

        result = await rule_inference_service.effective_tags(
            _session(), "table", "pg.crm.orders"
        )
        assert result["direct"][0]["tagFqn"] == "DS.High.Income"
        assert [item["tagFqn"] for item in result["inferred"]] == ["DS.High"]
        assert result["inferred"][0]["via"] == "ancestor-of DS.High.Income"
        assert result["skipped"] == ["DS"]

    async def test_entity_not_found_404(self, monkeypatch):
        async def fake_get_by_fqn(self, session, fqn, **kwargs):
            return None

        monkeypatch.setattr(ris.EntityRepository, "get_by_fqn", fake_get_by_fqn)
        with pytest.raises(EntityNotFoundError):
            await rule_inference_service.effective_tags(
                _session(), "table", "pg.crm.missing"
            )
