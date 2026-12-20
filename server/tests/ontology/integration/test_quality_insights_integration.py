"""质量洞察与事件流集成测试（真库 + 真 SSE 过滤）

覆盖 specs/ontology-quality-insights：
定义态执行边界、空租户洞察全零、有数据洞察覆盖聚合、事件流租户隔离。
itest 专用租户用后清理。
"""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.services.entity import events_sse_service as sse
from ontology.services.asset.asset_service import asset_service
from ontology.services.insights.insights_service import insights_service
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-qi-a"
TENANT_B = "itest-qi-b"

_SQL_TABLES = (
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
    "entity_relation",
    "entity_embedding",
)


@pytest_asyncio.fixture()
async def qi_engine(postgres_engine):
    register_tenant_auto_filter()
    async with postgres_engine.begin() as conn:
        for table in _SQL_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE 'itest-qi%'")
            )
    yield postgres_engine
    async with postgres_engine.begin() as conn:
        for table in _SQL_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id LIKE 'itest-qi%'")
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


async def _create_table(engine, parent: str, name: str, extra: dict):
    async with _session(engine) as session:
        table = await asset_service.create_asset(
            "table", session, {"name": name, "parent": parent, **extra}
        )
        await session.commit()
        return table


@pytest.mark.integration
@pytest.mark.asyncio
class TestQualityInsightsIntegration:
    async def test_empty_tenant_insights_all_zero(self, qi_engine):
        """空租户：真库 JSONB 聚合表达式全零合法响应"""
        async with _session(qi_engine) as session:
            insights = await insights_service.overview(session)
        assert insights["totalAssets"] == 0
        assert insights["coverage"]["withDescription"] == {"count": 0, "ratio": 0.0}
        assert insights["glossaryTerms"] == 0

    async def test_insights_coverage_aggregation(self, qi_engine):
        """有数据：3 表（全属性/部分/裸）覆盖计数与占比真库正确"""
        schema_fqn = await _seed_schema(qi_engine)
        await _create_table(
            qi_engine, schema_fqn, "full",
            {
                "description": "全属性表",
                "owner": {"id": "u1", "type": "user"},
                "tags": [{"tagFQN": "PII.Sensitive"}],
            },
        )
        await _create_table(qi_engine, schema_fqn, "partial", {"description": "仅描述"})
        await _create_table(qi_engine, schema_fqn, "bare", {})

        async with _session(qi_engine) as session:
            insights = await insights_service.overview(session)

        # 洞察仅计资产族：库/Schema/3 表 = 5（服务不计入）
        assert insights["totalAssets"] == 5
        coverage = insights["coverage"]
        assert coverage["withDescription"]["count"] == 2  # full + partial
        assert coverage["withOwner"]["count"] == 1
        assert coverage["withTags"]["count"] == 1
        assert abs(coverage["withOwner"]["ratio"] - 1 / 5) < 1e-4

    async def test_execute_boundary_missing_case_404(self, qi_engine):
        """执行态边界（C4 起 execute 为真实现）：不存在的用例 404"""
        from fastapi import HTTPException

        from ontology.controllers.quality.quality_controller import execute_test_case

        async with _session(qi_engine) as session:
            with pytest.raises(HTTPException) as exc_info:
                await execute_test_case("case-x", session)
        assert exc_info.value.status_code == 404
        assert "测试用例不存在" in exc_info.value.detail

    async def test_sse_stream_tenant_isolation(self, qi_engine, monkeypatch):
        """事件流租户隔离：B 租户变更不进 A 的订阅帧"""
        events = [
            ("1-1", {"data": json.dumps({
                "tenant_id": TENANT_A, "entity_type": "table",
                "entity_id": "t-a", "change_type": "updated", "version": "0.2",
            })}),
            ("1-2", {"data": json.dumps({
                "tenant_id": TENANT_B, "entity_type": "table",
                "entity_id": "t-b", "change_type": "updated", "version": "0.2",
            })}),
            ("1-3", {"data": json.dumps({
                "tenant_id": TENANT_A, "entity_type": "glossaryTerm",
                "entity_id": "g-a", "change_type": "created", "version": "0.1",
            })}),
        ]

        async def fake_xread(streams, count=50):
            return [("ontology_entity_changed_events", events)]

        monkeypatch.setattr(sse.RedisUtil, "xread", fake_xread)

        async def fast_sleep(seconds):
            return None

        monkeypatch.setattr(sse.asyncio, "sleep", fast_sleep)

        frames = [
            frame
            async for frame in sse.stream_entity_events(
                tenant_id=TENANT_A, max_events=2
            )
        ]
        payload_frames = [f for f in frames if f.startswith("id:")]
        assert len(payload_frames) == 2
        assert all('"itest-qi-a"' in f or TENANT_A in f for f in payload_frames)
        assert not any("itest-qi-b" in f for f in payload_frames)
