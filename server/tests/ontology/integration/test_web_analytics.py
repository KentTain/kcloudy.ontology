"""Web 使用分析全链集成测试（C7 任务 4.5）

真库跑通：采集 → 聚合 → 查询全链；同日重跑幂等覆盖；租户隔离
（跨租户事件/查询不可见）；非法整批拒绝不落库。
itest 专用租户（itest-ss / itest-ss2）用后清理。
"""

from datetime import date, datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from metadata_ingestion.entities import SERVICE_SPECS
from ontology.models.insights import OmWebAnalyticEvent
from ontology.models.insights import OmReportData
from ontology.services.insights import analytics_service
from framework.entity import repository as repository_module
from ontology.services.insights.analytics_service import (
    AnalyticsValidationError,
    UnknownReportTypeError,
)
from framework.entity.repository import EntityRepository

TENANT = "itest-ss"
TENANT2 = "itest-ss2"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "service_entity_version",
    "service_entity",
    "om_web_analytic_event",
    "om_report_data",
)


@pytest_asyncio.fixture()
async def wa_engine(postgres_engine):
    register_tenant_auto_filter()
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

    async def _cleanup():
        async with postgres_engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(
                        f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} "
                        f"WHERE tenant_id IN ('{TENANT}', '{TENANT2}')"
                    )
                )

    await _cleanup()
    yield postgres_engine
    await _cleanup()


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_side_channel(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(repository_module, "event_publisher", stub)
    from ontology.listeners.services.queue import (
        graph_projection_consumer as projection_module,
    )

    monkeypatch.setattr(projection_module, "submit_graph_projection_task", AsyncMock())


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _create_entity(engine, name: str) -> str:
    async with _session(engine) as session:
        entity = await EntityRepository(SERVICE_SPECS["databaseService"]).create(
            session, name=name, payload={"displayName": name}
        )
        await session.commit()
        return entity.id


def _today_utc() -> date:
    """聚合窗口按 UTC 日界，事件分钟桶也是 UTC：日期必须同源取 UTC，
    否则本地时区（conftest TZ=Asia/Shanghai）00:00-08:00 期间事件全部
    落在「今天」窗口外，聚合恒空。"""
    return datetime.now(timezone.utc).date()


def _today_at_utc(hour: int, minute: int = 0) -> str:
    """事件时间钉到当日固定钟点：跨 UTC 午夜附近运行时 now-10min
    会落到上一 UTC 日，窗口外不可召回。"""
    return (
        datetime.now(timezone.utc)
        .replace(hour=hour, minute=minute, second=0, microsecond=0)
        .isoformat()
    )


@pytest.mark.integration
class TestWebAnalyticsFullChain:
    async def test_collect_aggregate_query_full_chain(self, wa_engine):
        await _create_entity(wa_engine, "wa-entity-a")
        await _create_entity(wa_engine, "wa-entity-b")

        async with _session(wa_engine) as session:
            out = await analytics_service.collect_events(
                session,
                tenant_id=TENANT,
                user_id="user-1",
                events=[
                    {
                        "eventType": "entityView",
                        "entityType": "databaseService",
                        "entityFqn": "wa-entity-a",
                        "eventTs": _today_at_utc(12),
                    },
                    {
                        "eventType": "pageView",
                        "entityType": "page",
                        "entityFqn": "/ontology/insights",
                        "eventTs": _today_at_utc(12),
                    },
                ],
            )
            await session.commit()
        assert out == {"accepted": 2}

        async with _session(wa_engine) as session:
            await analytics_service.collect_events(
                session,
                tenant_id=TENANT,
                user_id="user-2",
                events=[
                    {
                        "eventType": "entityView",
                        "entityType": "databaseService",
                        "entityFqn": "wa-entity-a",
                        "eventTs": _today_at_utc(12, 5),
                    }
                ],
            )
            await session.commit()

        today = _today_utc()
        async with _session(wa_engine) as session:
            result = await analytics_service.aggregate_daily_events(session, today)
            await session.commit()
        assert result["tenants"] >= 1

        async with _session(wa_engine) as session:
            entity_report = await analytics_service.get_daily_report(
                session, "webAnalyticsEntityView", today
            )
            activity_report = await analytics_service.get_daily_report(
                session, "webAnalyticsUserActivity", today
            )
        assert entity_report["data"]["totalEvents"] == 2
        top = entity_report["data"]["items"][0]
        assert top["entityFqn"] == "wa-entity-a"
        assert top["viewCount"] == 2
        assert activity_report["data"]["activeUsers"] == 2
        assert activity_report["data"]["pageViews"] == 1

    async def test_same_day_rerun_overwrites_idempotent(self, wa_engine):
        await _create_entity(wa_engine, "wa-idem-a")
        today = _today_utc()
        for hour, minute in ((12, 0), (12, 5)):
            async with _session(wa_engine) as session:
                await analytics_service.collect_events(
                    session,
                    tenant_id=TENANT,
                    user_id="user-1",
                    events=[
                        {
                            "eventType": "entityView",
                            "entityType": "databaseService",
                            "entityFqn": "wa-idem-a",
                            "eventTs": _today_at_utc(hour, minute),
                        }
                    ],
                )
                await session.commit()
            async with _session(wa_engine) as session:
                await analytics_service.aggregate_daily_events(session, today)
                await session.commit()

        async with _session(wa_engine) as session:
            rows = (
                await session.execute(
                    # 实体列形态计数：纯聚合 select_from 不触发租户自动过滤，
                    # 会数进他租户报表行（dev 库共享）
                    select(func.count(OmReportData.id)).where(
                        OmReportData.report_data_type == "webAnalyticsEntityView"
                    )
                )
            ).scalar_one()
            report = await analytics_service.get_daily_report(
                session, "webAnalyticsEntityView", today
            )
        assert rows == 1
        assert report["data"]["items"][0]["viewCount"] == 2

    async def test_tenant_isolation(self, wa_engine):
        await _create_entity(wa_engine, "wa-t1-a")
        async with _session(wa_engine) as session:
            await analytics_service.collect_events(
                session,
                tenant_id=TENANT,
                user_id="user-1",
                events=[
                    {
                        "eventType": "entityView",
                        "entityType": "databaseService",
                        "entityFqn": "wa-t1-a",
                        "eventTs": _today_at_utc(12),
                    }
                ],
            )
            await analytics_service.collect_events(
                session,
                tenant_id=TENANT2,
                user_id="user-2",
                events=[
                    {
                        "eventType": "entityView",
                        "entityType": "databaseService",
                        "entityFqn": "wa-t1-a",
                        "eventTs": _today_at_utc(12),
                    }
                ],
            )
            await session.commit()

        async with _session(wa_engine) as session:
            await analytics_service.aggregate_daily_events(session, _today_utc())
            await session.commit()

        async with _session(wa_engine) as session:
            own = await analytics_service.get_daily_report(
                session, "webAnalyticsEntityView", _today_utc()
            )
        TenantContext.set_tenant_id(TENANT2)
        try:
            async with _session(wa_engine) as session:
                other = await analytics_service.get_daily_report(
                    session, "webAnalyticsEntityView", _today_utc()
                )
        finally:
            TenantContext.set_tenant_id(TENANT)
        # 各租户独立聚合行：同一实体各自计数 1
        assert own["data"]["items"][0]["viewCount"] == 1
        assert other["data"]["items"][0]["viewCount"] == 1

    async def test_invalid_batch_rejected_without_insert(self, wa_engine):
        async with _session(wa_engine) as session:
            with pytest.raises(AnalyticsValidationError) as exc:
                await analytics_service.collect_events(
                    session,
                    tenant_id=TENANT,
                    user_id="user-1",
                    events=[
                        {"eventType": "entityView", "entityType": "databaseService",
                         "entityFqn": "no-such-entity"},
                        {"eventType": "click", "entityType": "x", "entityFqn": "y"},
                    ],
                )
        assert len(exc.value.errors) == 2
        async with _session(wa_engine) as session:
            # 实体列形态计数：裸纯聚合计数不触发租户自动过滤，
            # dev 库他租户浏览事件会误伤 count == 0 断言
            count = (
                await session.execute(
                    select(func.count(OmWebAnalyticEvent.id))
                )
            ).scalar_one()
        assert count == 0

    async def test_unknown_report_type_rejected(self, wa_engine):
        async with _session(wa_engine) as session:
            with pytest.raises(UnknownReportTypeError):
                analytics_service.require_report_type("bogus")
