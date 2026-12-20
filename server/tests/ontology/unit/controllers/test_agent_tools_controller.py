"""agent 工具面控制器单元测试（E2.1：LLM 消费专属 inner 面）

面契约（全 GET 只读 + query 参数语义化 + tag=agent-tools）与领域异常
→HTTP 映射（404 不存在/集合未注册、400 参数非法）。直接调用 handler
（协作域契约测试同法），mock service 层。
"""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
)
from ontology.controllers.inner import agent_tools_controller


def _session() -> AsyncMock:
    session = AsyncMock()
    session.info = {}
    return session


def test_all_routes_are_get_readonly():
    """全 GET 只读：工具桥 read_only 按 method 分级自动免审"""
    methods = {
        tuple(sorted(route.methods))
        for route in agent_tools_controller.router.routes
    }
    assert methods == {("GET",)}
    # OpenAPI 统一 tag，接口库按 tag 过滤导入（E2 ①注册）
    for route in agent_tools_controller.router.routes:
        assert "agent-tools" in (route.tags or [])


async def test_search_metadata_forwards_params():
    """检索参数透传（q/entityType/limit）"""
    with patch.object(
        agent_tools_controller.agent_tool_service,
        "search_metadata",
        new=AsyncMock(return_value={"total": 0, "hits": []}),
    ) as forward:
        result = await agent_tools_controller.search_metadata(
            q="订单", entity_type="table", limit=5, session=_session()
        )
    assert result == {"total": 0, "hits": []}
    kwargs = forward.call_args.kwargs
    assert kwargs["q"] == "订单"
    assert kwargs["entity_type"] == "table"
    assert kwargs["limit"] == 5


async def test_entity_detail_maps_not_found_to_404():
    """实体不存在 → 404（message 面向模型自纠）"""
    with patch.object(
        agent_tools_controller.agent_tool_service,
        "get_entity_detail",
        new=AsyncMock(side_effect=EntityNotFoundError("表不存在: a.b.c")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await agent_tools_controller.entity_detail(
                collection="tables", fqn="a.b.c", session=_session()
            )
    assert exc_info.value.status_code == 404
    assert "表不存在" in exc_info.value.detail


async def test_entity_detail_maps_unknown_collection_to_404():
    """集合未注册 → 404（坏 collection 属可自纠输入，不走 500）"""
    with patch.object(
        agent_tools_controller.agent_tool_service,
        "get_entity_detail",
        new=AsyncMock(side_effect=EntitySpecNotFoundError("集合路径未注册: foo")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await agent_tools_controller.entity_detail(
                collection="foo", fqn="a.b", session=_session()
            )
    assert exc_info.value.status_code == 404


async def test_lineage_maps_validation_error_to_400():
    """非法参数（如未知方向）→ 400"""
    with patch.object(
        agent_tools_controller.agent_tool_service,
        "get_lineage_graph",
        new=AsyncMock(side_effect=EntityValidationError("未知方向: sideways")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await agent_tools_controller.lineage(
                collection="tables", ref="a.b", direction="both", depth=3,
                session=_session(),
            )
    assert exc_info.value.status_code == 400


async def test_term_detail_and_quality_forward_params():
    """术语/质量端点参数透传"""
    with patch.object(
        agent_tools_controller.agent_tool_service,
        "get_term_detail",
        new=AsyncMock(return_value={"name": "客户主数据"}),
    ) as term_forward:
        result = await agent_tools_controller.term_detail(
            fqn="biz.客户主数据", session=_session()
        )
    assert result["name"] == "客户主数据"
    assert term_forward.call_args.kwargs["fqn"] == "biz.客户主数据"

    with patch.object(
        agent_tools_controller.agent_tool_service,
        "get_entity_quality",
        new=AsyncMock(return_value={"testCaseCount": 0}),
    ) as quality_forward:
        result = await agent_tools_controller.entity_quality(
            entity_type="table", fqn="a.b.c", session=_session()
        )
    assert result["testCaseCount"] == 0
    assert quality_forward.call_args.kwargs == {
        "entity_type": "table", "fqn": "a.b.c"}
