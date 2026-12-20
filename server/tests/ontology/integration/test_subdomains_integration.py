"""三期子域集成测试（真库，三期 7.2）

覆盖：事件→匹配→投递→观测全链路（失败重试/死信/成功/禁用跳过/租户隔离）、
快照幂等覆盖、KPI 评估落库、TestCaseResult FQN+timestamp upsert 唯一、
incident 状态机真库流转。
itest 专用租户（itest-sd-*）用后清理。
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.models.alerts import OmAlertDelivery, OmEventSubscriptionEntity
from ontology.models.insights import OmKpiEntity, OmKpiResult, OmReportData
from ontology.models.quality import TestCaseEntity as CaseEntityModel
from ontology.services.insights import insights_kpi_service as iks
from ontology.services.quality import test_result_service as trs
from ontology.services.alerts.alerts_service import (
    MAX_DELIVERY_ATTEMPTS,
    match_and_submit,
    delivery_summary,
    execute_delivery,
)
from ontology.services.asset.asset_service import asset_service
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-sd-a"
TENANT_B = "itest-sd-b"

UNREACHABLE_URL = "http://127.0.0.1:1/hook"

_SQL_TABLES = (
    "om_event_subscription_version",
    "om_event_subscription",
    "om_notification_template_version",
    "om_notification_template",
    "om_alert_delivery",
    "om_kpi_version",
    "om_kpi",
    "om_kpi_result",
    "om_insight_chart_version",
    "om_insight_chart",
    "om_report_data",
    "om_test_definition_version",
    "om_test_definition",
    "om_test_case_result",
    "om_incident_status",
    "om_dimension_result",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)


@pytest_asyncio.fixture()
async def sd_engine(postgres_engine):
    register_tenant_auto_filter()
    # 生产由 engine_pool 注册；测试引擎直建需补注册 before_insert 租户自动填充
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()
    async with postgres_engine.begin() as conn:
        for table in _SQL_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE 'itest-sd%'")
            )
    yield postgres_engine
    async with postgres_engine.begin() as conn:
        for table in _SQL_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE 'itest-sd%'")
            )


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(er, "event_publisher", stub)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _commit(session):
    await session.commit()


async def _seed_schema(engine):
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService", session, {"name": "pg", "serviceType": "Postgres"}
        )
        await session.commit()
    async with _session(engine) as session:
        database = await asset_service.create_asset("database", session, {"name": "crm", "parent": "pg"})
        await session.commit()
    async with _session(engine) as session:
        schema = await asset_service.create_asset(
            "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
        )
        await session.commit()
        return schema.fully_qualified_name


async def _create_table(engine, parent: str, name: str):
    async with _session(engine) as session:
        table = await asset_service.create_asset("table", session, {"name": name, "parent": parent})
        await session.commit()
        return table


async def _create_subscription(engine, payload: dict, name: str = "hook") -> OmEventSubscriptionEntity:
    async with _session(engine) as session:
        sub = OmEventSubscriptionEntity(
            name=name,
            fully_qualified_name=name,
            tenant_id=TENANT_A,
            version=Decimal("0.1"),
            payload=payload,
        )
        session.add(sub)
        await session.commit()
        return sub


async def _delivery_rows(engine, subscription_id: str) -> list[OmAlertDelivery]:
    async with _session(engine) as session:
        rows = (
            await session.execute(
                select(OmAlertDelivery)
                .where(OmAlertDelivery.subscription_id == subscription_id)
                .order_by(OmAlertDelivery.created_at.asc())
            )
        ).scalars().all()
        return list(rows)


# ========== 事件→匹配→投递→观测全链路 ==========


@pytest.mark.integration
@pytest.mark.asyncio
class TestAlertDeliveryChain:
    EVENT = {
        "id": "evt-1",
        "entity_type": "table",
        "change_type": "updated",
        "fully_qualified_name": "pg.crm.public.orders",
    }

    @pytest.fixture(autouse=True)
    def _stub_task_submit(self, monkeypatch):
        """拦下 task_service.submit 捕获配置（避免依赖 Redis 与活消费者干扰重试计数）"""
        self.configs: list[dict] = []

        async def fake_submit(session, **kwargs):
            self.configs.append(kwargs["config_snapshot"])

        monkeypatch.setattr("framework.tasks.service.task_service.submit", fake_submit)

    async def test_failed_delivery_and_retry_to_dead(self, sd_engine):
        """失败重试累计到上限后写 dead 死信观测记录"""
        subscription = await _create_subscription(
            sd_engine,
            {
                "enabled": True,
                "filter": {"entityType": "table"},
                "destinations": [{"type": "webhook", "url": UNREACHABLE_URL}],
            },
        )
        submitted = await match_and_submit(_session(sd_engine), self.EVENT)
        await _commit(_session(sd_engine))
        assert submitted == 1
        assert len(self.configs) == 1
        config = self.configs[0]
        assert config["subscriptionId"] == str(subscription.id)
        assert config["destination"]["url"] == UNREACHABLE_URL

        session = _session(sd_engine)
        for _ in range(MAX_DELIVERY_ATTEMPTS):
            with pytest.raises(Exception):  # noqa: B017 投递失败由骨架重试
                await execute_delivery(session, config)
            await session.commit()
        result = await execute_delivery(session, config)
        await session.commit()
        assert result == "dead"

        rows = await _delivery_rows(sd_engine, str(subscription.id))
        assert len(rows) == MAX_DELIVERY_ATTEMPTS + 1
        assert [row.status for row in rows] == ["failed"] * MAX_DELIVERY_ATTEMPTS + ["dead"]
        assert rows[-1].last_error
        summary = await delivery_summary(_session(sd_engine), str(subscription.id))
        assert summary["processedCount"] == 0
        assert summary["failedCount"] == MAX_DELIVERY_ATTEMPTS + 1
        assert summary["deadCount"] == 1

    async def test_success_delivery_records_observation(self, sd_engine, monkeypatch):
        """webhook 投递成功写 success 观测记录（含 delivered_at）"""

        async def fake_deliver(destination, event):
            return None

        monkeypatch.setattr(
            "ontology.services.alerts.alerts_service.deliver_webhook", fake_deliver
        )
        subscription = await _create_subscription(
            sd_engine,
            {
                "enabled": True,
                "destinations": [{"type": "webhook", "url": "https://example.com/hook"}],
            },
        )
        await match_and_submit(_session(sd_engine), self.EVENT)
        session = _session(sd_engine)
        result = await execute_delivery(session, self.configs[0])
        await session.commit()
        assert result == "success"
        rows = await _delivery_rows(sd_engine, str(subscription.id))
        assert len(rows) == 1
        assert rows[0].status == "success"
        assert rows[0].delivered_at is not None
        assert rows[0].attempts == 1

    async def test_disabled_subscription_delivery_skipped(self, sd_engine):
        """订阅禁用后投递静默跳过（不产生观测记录）"""
        subscription = await _create_subscription(
            sd_engine,
            {
                "enabled": False,
                "destinations": [{"type": "webhook", "url": UNREACHABLE_URL}],
            },
        )
        session = _session(sd_engine)
        result = await execute_delivery(
            session,
            {
                "subscriptionId": str(subscription.id),
                "destination": {"type": "webhook", "url": UNREACHABLE_URL},
                "event": self.EVENT,
            },
        )
        await session.commit()
        assert result == "skipped"
        assert await _delivery_rows(sd_engine, str(subscription.id)) == []

    async def test_matcher_tenant_isolation(self, sd_engine):
        """跨租户：B 租户上下文看不到 A 租户订阅，不入队"""
        await _create_subscription(
            sd_engine,
            {
                "enabled": True,
                "destinations": [{"type": "webhook", "url": UNREACHABLE_URL}],
            },
        )
        TenantContext.set_tenant_id(TENANT_B)
        try:
            submitted = await match_and_submit(_session(sd_engine), self.EVENT)
        finally:
            TenantContext.set_tenant_id(TENANT_A)
        assert submitted == 0
        assert self.configs == []


# ========== 快照幂等 + KPI 评估 ==========


@pytest.mark.integration
@pytest.mark.asyncio
class TestSnapshotIdempotent:
    async def test_snapshot_twice_same_date_single_row(self, sd_engine):
        """同日两次快照：om_report_data 幂等覆盖为一行，数据随资产更新"""
        schema_fqn = await _seed_schema(sd_engine)
        await _create_table(sd_engine, schema_fqn, "orders")

        session = _session(sd_engine)
        first = await iks.run_daily_snapshot(session, date(2026, 9, 25))
        await session.commit()
        assert first["totalAssets"] == 3  # 库/Schema/表（服务不计入资产族）

        await _create_table(sd_engine, schema_fqn, "customers")
        second = await iks.run_daily_snapshot(session, date(2026, 9, 25))
        await session.commit()
        assert second["totalAssets"] == 4

        rows = (
            await session.execute(
                select(OmReportData).where(
                    OmReportData.report_data_type == iks.ASSET_OVERVIEW_REPORT_TYPE,
                    OmReportData.data_date == date(2026, 9, 25),
                )
            )
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].data["totalAssets"] == 4

    async def test_kpi_evaluation_writes_result(self, sd_engine):
        """KPI 评估读最新快照落 om_kpi_result，latest 可查"""
        schema_fqn = await _seed_schema(sd_engine)
        await _create_table(sd_engine, schema_fqn, "orders")

        session = _session(sd_engine)
        snapshot = await iks.run_daily_snapshot(session, date(2026, 9, 25))
        kpi = OmKpiEntity(
            name="asset_growth",
            fully_qualified_name="asset_growth",
            tenant_id=TENANT_A,
            version=Decimal("0.1"),
            payload={"metric": "totalAssets", "targetValue": 3, "direction": "atLeast"},
        )
        session.add(kpi)
        await session.commit()

        results = await iks.evaluate_kpis(session)
        await session.commit()
        assert len(results) == 1
        assert results[0]["value"] == snapshot["totalAssets"]
        assert results[0]["metTarget"] is True

        latest = await iks.latest_kpi_result(session, str(kpi.id))
        assert latest is not None
        assert latest["metTarget"] is True
        assert latest["targetValue"] == 3
        stored = (await session.execute(select(OmKpiResult))).scalars().all()
        assert len(stored) == 1


# ========== TestCaseResult 结果唯一约束 ==========


@pytest.mark.integration
@pytest.mark.asyncio
class TestTestCaseResultUniqueness:
    async def _create_case(self, engine) -> CaseEntityModel:
        async with _session(engine) as session:
            case = CaseEntityModel(
                name="case_not_null",
                fully_qualified_name="svc.db.schema.case_not_null",
                tenant_id=TENANT_A,
                version=Decimal("0.1"),
                payload={},
            )
            session.add(case)
            await session.commit()
            return case

    async def test_same_fqn_timestamp_upsert_overwrites(self, sd_engine):
        """同 FQN+timestamp upsert：单行覆盖，不产生重复"""
        await self._create_case(sd_engine)
        timestamp = datetime(2026, 9, 25, 10, 0, tzinfo=UTC)

        session = _session(sd_engine)
        first = await trs.put_result(
            session,
            "svc.db.schema.case_not_null",
            {"timestamp": timestamp, "status": "Success", "resultData": {"rows": 100}},
        )
        second = await trs.put_result(
            session,
            "svc.db.schema.case_not_null",
            {"timestamp": timestamp.isoformat(), "status": "Failed", "resultData": {"rows": 100}},
        )
        await session.commit()
        assert first["id"] == second["id"]
        assert second["status"] == "Failed"

        from ontology.models.quality import OmTestCaseResult

        results = (await session.execute(select(OmTestCaseResult))).scalars().all()
        assert len(results) == 1
        assert results[0].status == "Failed"

    async def test_different_timestamp_appends_new_row(self, sd_engine):
        """不同 timestamp 各自成行"""
        await self._create_case(sd_engine)
        session = _session(sd_engine)
        await trs.put_result(
            session,
            "svc.db.schema.case_not_null",
            {"timestamp": datetime(2026, 9, 25, 10, 0, tzinfo=UTC), "status": "Success"},
        )
        await trs.put_result(
            session,
            "svc.db.schema.case_not_null",
            {"timestamp": datetime(2026, 9, 25, 11, 0, tzinfo=UTC), "status": "Failed"},
        )
        await session.commit()
        from ontology.models.quality import OmTestCaseResult

        results = (await session.execute(select(OmTestCaseResult))).scalars().all()
        assert len(results) == 2

    async def test_unknown_case_rejected(self, sd_engine):
        session = _session(sd_engine)
        with pytest.raises(Exception):  # noqa: B017 EntityNotFoundError
            await trs.put_result(
                session,
                "svc.db.ghost.case",
                {"timestamp": datetime(2026, 9, 25, 10, 0, tzinfo=UTC), "status": "Success"},
            )


# ========== incident 状态机真库流转 ==========


@pytest.mark.integration
@pytest.mark.asyncio
class TestIncidentFlow:
    async def _create_case(self, engine) -> CaseEntityModel:
        async with _session(engine) as session:
            case = CaseEntityModel(
                name="case_freshness",
                fully_qualified_name="svc.db.schema.case_freshness",
                tenant_id=TENANT_A,
                version=Decimal("0.1"),
                payload={},
            )
            session.add(case)
            await session.commit()
            return case

    async def test_full_lifecycle_and_terminal_rejection(self, sd_engine):
        """New→Acknowledged→Assigned→Resolved 全程落库；Resolved 后拒绝流转"""
        await self._create_case(sd_engine)
        session = _session(sd_engine)
        incident = await trs.create_incident(
            session, {"caseFQN": "svc.db.schema.case_freshness", "message": "发现空值"}
        )
        await session.commit()

        ack = await trs.transition_incident(
            session, incident["stateId"], "Acknowledged", {"updatedBy": "admin"}
        )
        await session.commit()
        assign = await trs.transition_incident(
            session,
            incident["stateId"],
            "Assigned",
            {"assignee": "admin", "updatedBy": "admin"},
        )
        await session.commit()
        resolve = await trs.transition_incident(
            session, incident["stateId"], "Resolved", {"updatedBy": "admin"}
        )
        await session.commit()
        assert [step["state"] for step in (ack, assign, resolve)] == [
            "Acknowledged",
            "Assigned",
            "Resolved",
        ]

        with pytest.raises(ValueError, match="终态"):
            await trs.transition_incident(session, incident["stateId"], "Resolved", {})

        timeline = await trs.get_incident(session, incident["stateId"])
        assert [step["state"] for step in timeline] == [
            "New",
            "Acknowledged",
            "Assigned",
            "Resolved",
        ]
        listed = await trs.list_incidents(session)
        assert len(listed) == 1
        assert listed[0]["state"] == "Resolved"

    async def test_skip_transition_rejected_on_real_db(self, sd_engine):
        """真库上跳序流转被拒（不落新状态行）"""
        await self._create_case(sd_engine)
        session = _session(sd_engine)
        incident = await trs.create_incident(
            session, {"caseFQN": "svc.db.schema.case_freshness"}
        )
        await session.commit()
        with pytest.raises(ValueError, match="非法状态流转"):
            await trs.transition_incident(session, incident["stateId"], "Assigned", {})
        timeline = await trs.get_incident(session, incident["stateId"])
        assert len(timeline) == 1
