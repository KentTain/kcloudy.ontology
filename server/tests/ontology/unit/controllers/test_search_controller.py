"""探索检索控制器单元测试（C10 余项 B2，组 6）

结构化 queryFilter 校验失败（未知 field/operator）映射 400（fail-loud），
平面形态未知键继续静默忽略（既有语义）。
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from ontology.controllers.search import search_controller


@pytest.mark.unit
@pytest.mark.asyncio
class TestSearchQueryFilterMapping:
    async def test_structured_invalid_filter_maps_400(self):
        body = {
            "q": "x",
            "queryFilter": {"must": [{"field": "hax", "operator": "eq", "value": 1}]},
        }
        with pytest.raises(HTTPException) as exc_info:
            await search_controller.search_query(body, session=AsyncMock())
        assert exc_info.value.status_code == 400
        assert "hax" in str(exc_info.value.detail)

    async def test_structured_unknown_operator_maps_400(self):
        body = {
            "q": "x",
            "queryFilter": {"must": [{"field": "name", "operator": "regex", "value": "x"}]},
        }
        with pytest.raises(HTTPException) as exc_info:
            await search_controller.search_query(body, session=AsyncMock())
        assert exc_info.value.status_code == 400

    async def test_flat_filter_passes_through(self, monkeypatch):
        captured: dict = {}

        async def _fake_search(_session, q, query_filter, *, limit, offset):
            captured["filter"] = query_filter
            return {"data": [], "total": 0, "paging": {}}

        async def _fake_facets(_session, query_filter, *, q=""):
            # E2E 2026-09-30：控制器把 q 透传分面，与命中共口径
            captured.setdefault("facets_q", []).append(q)
            return {}

        monkeypatch.setattr(search_controller.search_service, "search", _fake_search)
        monkeypatch.setattr(search_controller.search_service, "facets", _fake_facets)
        body = {"q": "x", "queryFilter": {"entityType": "table", "surprise": 1}}
        result = await search_controller.search_query(body, session=AsyncMock())
        assert result["data"] == []
        assert captured["filter"] == {"entityType": "table", "surprise": 1}
        assert captured["facets_q"] == ["x"]
