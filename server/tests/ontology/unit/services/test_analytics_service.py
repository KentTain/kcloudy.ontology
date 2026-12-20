"""Web 使用分析服务单元测试（C7 任务 4.2/4.4）"""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.services.insights import analytics_service
from ontology.services.insights.analytics_service import (
    AnalyticsValidationError,
    UnknownReportTypeError,
)


def _scalars_result(first=None, all_=None, scalar=None):
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    result.scalars.return_value.all.return_value = all_ or []
    result.scalar_one.return_value = scalar if scalar is not None else 0
    return result


def _view_event(entity_fqn="svc-a", event_type="entityView", **kwargs):
    return {"eventType": event_type, "entityType": "databaseService",
            "entityFqn": entity_fqn, **kwargs}


@pytest.mark.unit
class TestCollectEvents:
    async def test_empty_batch_rejected(self):
        with pytest.raises(AnalyticsValidationError) as exc:
            await analytics_service.collect_events(
                AsyncMock(), tenant_id="t1", user_id="u1", events=[]
            )
        assert "events" in exc.value.errors[0]

    async def test_invalid_event_type_reported_per_item(self):
        session = AsyncMock()
        with pytest.raises(AnalyticsValidationError) as exc:
            await analytics_service.collect_events(
                session, tenant_id="t1", user_id="u1",
                events=[{"eventType": "click", "entityType": "x", "entityFqn": "y"}],
            )
        assert "第1条" in exc.value.errors[0]
        session.execute.assert_not_awaited()

    async def test_entity_view_missing_reference_rejected_whole_batch(self):
        session = AsyncMock()
        result = MagicMock()
        result.scalars.return_value.first.return_value = None
        session.execute = AsyncMock(return_value=result)
        with pytest.raises(AnalyticsValidationError) as exc:
            await analytics_service.collect_events(
                session, tenant_id="t1", user_id="u1",
                events=[_view_event("missing")],
            )
        assert "引用实体不存在" in exc.value.errors[0]
        # 整批拒绝：仅有引用存在性查询，无 INSERT
        assert session.execute.await_count == 1

    async def test_pageview_requires_page_entity_type(self):
        session = AsyncMock()
        with pytest.raises(AnalyticsValidationError) as exc:
            await analytics_service.collect_events(
                session, tenant_id="t1", user_id="u1",
                events=[{"eventType": "pageView", "entityType": "table", "entityFqn": "x"}],
            )
        assert "pageView" in exc.value.errors[0]

    async def test_valid_batch_inserts_with_minute_bucket(self):
        session = AsyncMock()
        result = MagicMock()
        result.scalars.return_value.first.return_value = SimpleNamespace(id="e1")
        session.execute = AsyncMock(return_value=result)
        out = await analytics_service.collect_events(
            session, tenant_id="t1", user_id="u1",
            events=[
                _view_event("svc-a", eventTs="2026-09-28T10:00:30+00:00"),
                {"eventType": "pageView", "entityType": "page", "entityFqn": "/insights"},
            ],
        )
        assert out == {"accepted": 2}
        stmt = session.execute.await_args_list[-1].args[0]
        compiled = str(stmt.compile())
        assert "ON CONFLICT" in compiled.upper()
        values = stmt.compile().params
        # 分钟桶截断：秒被抹掉
        ts_values = [v for v in values.values() if isinstance(v, datetime)]
        assert all(ts.second == 0 and ts.microsecond == 0 for ts in ts_values)


@pytest.mark.unit
class TestReportQueries:
    async def test_unknown_report_type_rejected(self):
        with pytest.raises(UnknownReportTypeError):
            analytics_service.require_report_type("nope")
        assert (
            analytics_service.require_report_type("webAnalyticsEntityView")
            == "webAnalyticsEntityView"
        )

    async def test_get_daily_report_missing_date_returns_null_data(self):
        session = AsyncMock()
        session.execute = AsyncMock(return_value=_scalars_result(first=None))
        out = await analytics_service.get_daily_report(
            session, "webAnalyticsEntityView", datetime(2026, 9, 28).date()
        )
        assert out["data"] is None
        assert out["date"] == "2026-09-28"

    async def test_list_reports_shape(self):
        session = AsyncMock()
        row = SimpleNamespace(
            data_date=datetime(2026, 9, 28).date(),
            data={"activeUsers": 3},
        )
        session.execute = AsyncMock(
            side_effect=[_scalars_result(scalar=1), _scalars_result(all_=[row])]
        )
        out = await analytics_service.list_reports(session, "webAnalyticsUserActivity")
        assert out["total"] == 1
        assert out["data"][0]["data"] == {"activeUsers": 3}
        assert out["paging"]["total"] == 1
