"""洞察聚合与 SSE 事件流单元测试（P4 任务 5.3/5.4）"""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
import ontology.entities  # noqa: F401
from ontology.controllers.insights.insights_events_controller import router as insights_router
from ontology.services.entity import events_sse_service as sse
from ontology.services.entity.events_sse_service import stream_entity_events
from ontology.services.insights.insights_service import insights_service


def _session(scalar=0):
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one.return_value = scalar
    session.execute = AsyncMock(return_value=result)
    return session


@pytest.mark.unit
class TestInsights:
    async def test_empty_tenant_returns_zero_response(self):
        insights = await insights_service.overview(_session(scalar=0))
        assert insights["totalAssets"] == 0
        assert insights["coverage"]["withOwner"] == {"count": 0, "ratio": 0.0}
        assert insights["assetsByType"] == []

    async def test_counts_and_ratios(self):
        # 6 资产表 × (count + 描述 + owner + tags) + 术语 count = 25 次标量查询
        session = _session()
        session.execute = AsyncMock(
            side_effect=[_make_scalar(v) for v in [3, 3, 2, 1, 3, 3, 2, 1, 3, 3, 2, 1, 3, 3, 2, 1, 3, 3, 2, 1, 3, 3, 2, 1, 5]]
        )
        insights = await insights_service.overview(session)
        assert insights["totalAssets"] == 18
        assert insights["coverage"]["withOwner"]["count"] == 12
        assert abs(insights["coverage"]["withOwner"]["ratio"] - 12 / 18) < 1e-4  # round(., 4)
        assert insights["glossaryTerms"] == 5


def _make_scalar(value):
    result = MagicMock()
    result.scalar_one.return_value = value
    return result


@pytest.mark.unit
class TestSseStream:
    @staticmethod
    def _stub_stream(monkeypatch, batches, calls=None):
        async def fake_xread(streams, count=50):
            if calls is not None:
                calls.append(streams)
            if batches:
                return batches.pop(0)
            return []

        monkeypatch.setattr(sse.RedisUtil, "xread", fake_xread)

        async def fast_sleep(seconds):
            return None

        monkeypatch.setattr(sse.asyncio, "sleep", fast_sleep)

    async def test_stream_emits_filtered_events(self, monkeypatch):
        events = [
            ("1-1", {"data": json.dumps({"entity_type": "table", "change_type": "updated", "version": "0.2"})}),
            ("1-2", {"data": json.dumps({"entity_type": "glossaryTerm", "change_type": "created", "version": "0.1"})}),
        ]
        self._stub_stream(monkeypatch, batches=[[("stream", events)]])

        frames = [
            frame
            async for frame in stream_entity_events(
                entity_type_filter="table", change_type_filter="updated", max_events=1
            )
        ]
        payload_frames = [f for f in frames if f.startswith("id:")]
        assert len(payload_frames) == 1
        assert "entity_type" in payload_frames[0]
        assert 'change_type": "updated"' in payload_frames[0]

    async def test_resume_from_last_event_id(self, monkeypatch):
        calls = []
        self._stub_stream(monkeypatch, batches=[], calls=calls)
        generator = stream_entity_events(last_id="42-0", max_events=1)
        # 只取心跳帧即验证起始游标
        await generator.__anext__()
        await generator.aclose()
        assert calls and calls[0] == {"ontology_entity_changed_events": "42-0"}


@pytest.mark.unit
class TestEndpoints:
    def test_insights_endpoint_shape(self):
        app = FastAPI()
        app.include_router(insights_router, prefix="/ontology/api/v1")

        session = AsyncMock()
        result = MagicMock()
        result.scalar_one.return_value = 0
        session.execute = AsyncMock(return_value=result)
        app.dependency_overrides[get_db_session] = lambda: session

        client = TestClient(app)
        response = client.get("/ontology/api/v1/insights/overview")
        assert response.status_code == 200
        assert response.json()["totalAssets"] == 0

    def test_sse_endpoint_headers(self, monkeypatch):
        app = FastAPI()
        app.include_router(insights_router, prefix="/ontology/api/v1")

        async def finite_stream(**kwargs):
            yield ": closed\n\n"

        monkeypatch.setattr(
            "ontology.controllers.insights.insights_events_controller.stream_entity_events",
            lambda **kwargs: finite_stream(),
        )
        client = TestClient(app)
        response = client.get("/ontology/api/v1/events/sse")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
