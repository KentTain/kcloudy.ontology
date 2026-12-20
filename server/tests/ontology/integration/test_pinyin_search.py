"""拼音检索召回集成测试（C7 任务 2.5）

真库：中文资产 create 物化 payload.pinyin -> search_service 以中文原词/
全拼/缩写/带空格全拼召回；物化缺失（存量未回填形态）不阻塞原词通道。
检索面覆盖资产/服务族（_SEARCHABLE_SPECS），用 databaseService 承载。
itest 专用租户（itest-py）用后清理。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from metadata_ingestion.entities import SERVICE_SPECS
from ontology.services.search import embedding_service as embedding_module
from framework.entity import repository as repository_module
from framework.entity.repository import EntityRepository
from ontology.services.search.search_service import search_service

TENANT = "itest-py"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "glossary_entity_version",
    "glossary_entity",
    "service_entity_version",
    "service_entity",
)


@pytest_asyncio.fixture()
async def py_engine(postgres_engine):
    register_tenant_auto_filter()
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

    async def _cleanup():
        async with postgres_engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT}'")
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
    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(repository_module, "event_publisher", stub)
    from ontology.listeners.services.queue import (
        graph_projection_consumer as projection_module,
    )

    monkeypatch.setattr(embedding_module, "submit_embedding_task", AsyncMock())
    monkeypatch.setattr(projection_module, "submit_graph_projection_task", AsyncMock())


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


@pytest.mark.integration
class TestPinyinSearch:
    async def test_chinese_asset_recalled_by_pinyin_variants(self, py_engine):
        async with _session(py_engine) as session:
            await EntityRepository(SERVICE_SPECS["databaseService"]).create(
                session,
                name="销售用户数据源",
                payload={"displayName": "sales database", "description": "销售域"},
            )
            await session.commit()

        async with _session(py_engine) as session:
            for q in ("销售用户数据源", "用户", "xiaoshou", "xiao shou", "sy"):
                out = await search_service.search(
                    session, q, {"entityType": "databaseService"}
                )
                names = [item["name"] for item in out["data"]]
                assert "销售用户数据源" in names, f"q={q!r} 未召回中文资产"

    async def test_missing_pinyin_keeps_original_channel(self, py_engine):
        async with _session(py_engine) as session:
            await EntityRepository(SERVICE_SPECS["databaseService"]).create(
                session, name="库存数据源", payload={"displayName": "inventory"}
            )
            await session.commit()

        # 模拟存量未回填形态：抹掉 payload.pinyin
        async with _session(py_engine) as session:
            entity = await EntityRepository(SERVICE_SPECS["databaseService"]).get_by_fqn(
                session, "库存数据源"
            )
            payload = dict(entity.payload)
            payload.pop("pinyin", None)
            entity.payload = payload
            await session.commit()

        async with _session(py_engine) as session:
            out = await search_service.search(
                session, "库存", {"entityType": "databaseService"}
            )
            assert "库存数据源" in [item["name"] for item in out["data"]]
            # 拼音通道缺失仅丢拼音召回，原词不受影响
            out2 = await search_service.search(
                session, "kucun", {"entityType": "databaseService"}
            )
            assert out2["data"] == []
