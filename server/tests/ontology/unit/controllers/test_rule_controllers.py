"""规则推理控制器单元测试（C13 add-ontology-rule-inference）

直接调用 handler（协作域同法，不起 TestClient）：
- GET /rules 裸数组（含 enabled）
- POST /rules/{code}/apply → {rule, input, result}
- 错误映射：FeatureDisabledError→403 / RuleNotFoundError→404 / EntityValidationError→400
- 开关门禁 require_flag 透传
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

import ontology.controllers.rule.rule_inference_controller as ric
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.services.entity.feature_flags import FeatureDisabledError
from ontology.services.rule.rule_inference_service import RuleNotFoundError


def _session() -> AsyncMock:
    session = AsyncMock()
    session.info = {}
    return session


@pytest.mark.unit
@pytest.mark.asyncio
class TestRulesControllerContract:
    async def test_list_rules_bare_array_with_enabled(self, monkeypatch):
        monkeypatch.setattr(
            ric.rule_inference_service,
            "list_rules",
            AsyncMock(
                return_value=[
                    {
                        "code": "tag-subtree-expansion",
                        "name": "标签子树展开",
                        "description": "…",
                        "category": "数据治理",
                        "inputHint": "{tagFqn}",
                        "enabled": True,
                    }
                ]
            ),
        )
        body = await ric.list_rules(session=_session(), _user="u1")
        assert isinstance(body, list)
        assert body[0]["code"] == "tag-subtree-expansion"
        assert body[0]["enabled"] is True

    async def test_apply_rule_envelope_shape(self, monkeypatch):
        monkeypatch.setattr(
            ric.rule_inference_service,
            "apply",
            AsyncMock(
                return_value={
                    "rule": "tag-subtree-expansion",
                    "input": {"tagFqn": "DS.High"},
                    "result": {"rootTagFqn": "DS.High", "tags": [], "total": 0},
                }
            ),
        )
        body = await ric.apply_rule(
            "tag-subtree-expansion",
            {"tagFqn": "DS.High"},
            session=_session(),
            _user="u1",
        )
        assert body["rule"] == "tag-subtree-expansion"
        assert body["input"] == {"tagFqn": "DS.High"}
        assert "result" in body


@pytest.mark.unit
@pytest.mark.asyncio
class TestRulesControllerErrorMapping:
    async def test_flag_disabled_403(self, monkeypatch):
        async def raise_disabled(*args, **kwargs):
            raise FeatureDisabledError("功能未启用: rule_inference_enabled")

        monkeypatch.setattr(ric, "require_flag", raise_disabled)
        with pytest.raises(HTTPException) as exc:
            await ric.apply_rule(
                "tag-subtree-expansion", {}, session=_session(), _user="u1"
            )
        assert exc.value.status_code == 403

    async def test_unknown_rule_404(self, monkeypatch):
        async def raise_not_found(session, code, payload):
            raise RuleNotFoundError(f"规则未注册: {code}")

        monkeypatch.setattr(
            ric.rule_inference_service, "apply", raise_not_found
        )
        with pytest.raises(HTTPException) as exc:
            await ric.apply_rule("no-such", {}, session=_session(), _user="u1")
        assert exc.value.status_code == 404

    async def test_entity_not_found_404(self, monkeypatch):
        async def raise_entity_not_found(session, code, payload):
            raise EntityNotFoundError("标签不存在")

        monkeypatch.setattr(
            ric.rule_inference_service, "apply", raise_entity_not_found
        )
        with pytest.raises(HTTPException) as exc:
            await ric.apply_rule(
                "tag-subtree-expansion", {}, session=_session(), _user="u1"
            )
        assert exc.value.status_code == 404

    async def test_validation_400(self, monkeypatch):
        async def raise_validation(session, code, payload):
            raise EntityValidationError("输入缺少必填项: tagFqn")

        monkeypatch.setattr(
            ric.rule_inference_service, "apply", raise_validation
        )
        with pytest.raises(HTTPException) as exc:
            await ric.apply_rule(
                "tag-subtree-expansion", {}, session=_session(), _user="u1"
            )
        assert exc.value.status_code == 400
