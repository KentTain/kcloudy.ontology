"""租户计数隔离回归测试

背景：`select(func.count()).select_from(model)` 纯聚合形态不进
`stmt.column_descriptions`，租户自动过滤（with_loader_criteria，见
`framework/database/interceptors/query.py`）不生效——分页 total、洞察总览、
检索分面等计数路径会混入他租户行。回归：计数统一走实体列形态
`func.count(model.id)`。本测试在 A 租户造数、切 B 租户断言计数为 0（自证式，
不依赖开发库是否恰好存在他租户种子数据）。
"""

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext

TENANT_A = "itest-count-iso-a"
TENANT_B = "itest-count-iso-b"
_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = ("glossary_entity", "glossary_term_entity")


@pytest_asyncio.fixture()
async def _env(postgres_engine, integration_settings):
    register_tenant_auto_filter()
    register_tenant_events()
    async with postgres_engine.begin() as conn:
        for tenant in (TENANT_A, TENANT_B):
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{tenant}'")
                )
    yield
    async with postgres_engine.begin() as conn:
        for tenant in (TENANT_A, TENANT_B):
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{tenant}'")
                )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_count_paths_are_tenant_scoped(_env, postgres_engine):
    """仓储分页计数与洞察总览计数不得跨租户泄漏"""
    from ontology.entities import GLOSSARY_SPEC, GLOSSARY_TERM_SPEC
    from framework.entity.repository import EntityRepository
    from ontology.services.insights.insights_service import insights_service

    engine = postgres_engine

    # A 租户：1 术语表 + 2 术语
    TenantContext.set_tenant_id(TENANT_A)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        glossary_repo = EntityRepository(GLOSSARY_SPEC)
        term_repo = EntityRepository(GLOSSARY_TERM_SPEC)
        await glossary_repo.create(session, name="iso-glossary", payload={"displayName": "隔离用"})
        await term_repo.create(session, name="iso-term-a", payload={"displayName": "术语 A"})
        await term_repo.create(session, name="iso-term-b", payload={"displayName": "术语 B"})
        await session.commit()
        assert await term_repo.count_entities(session) == 2

    # B 租户：零数据，计数与总览必须为 0（不得看见 A 的行）
    TenantContext.set_tenant_id(TENANT_B)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        term_repo = EntityRepository(GLOSSARY_TERM_SPEC)
        assert await term_repo.count_entities(session) == 0
        overview = await insights_service.overview(session)
        assert overview["glossaryTerms"] == 0

    TenantContext.clear()
