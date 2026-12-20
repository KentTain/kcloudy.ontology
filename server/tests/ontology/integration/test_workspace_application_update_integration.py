"""本体应用 update/update_config 真库回归（P3-A 真机冒烟发现修复钉回归）

冒烟定谳的预存缺陷：update_application / update_config 在 flush 后访问
审计时间戳触发同步延迟加载越 greenlet 边界（500 MissingGreenlet）——
修复为 flush 后显式 session.refresh。本文件以真库写入-读回路径钉住：
基础信息编辑、config 含图标两键读写写与清除不残留、响应回读两字段。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import delete

from framework.tenant.context import TenantContext
from ontology.models import Base
from ontology.models.ontology_application import OmOntologyApplication
from ontology.services.workspace.application_service import (
    ontology_application_service,
)

TENANT = "itest-app-tenant"


@pytest_asyncio.fixture()
async def app_engine(postgres_engine):
    from framework.database.interceptors.query import register_tenant_auto_filter

    register_tenant_auto_filter()
    tables = [OmOntologyApplication.__table__]
    async with postgres_engine.begin() as conn:
        await conn.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    yield postgres_engine
    async with postgres_engine.begin() as conn:
        await conn.execute(delete(OmOntologyApplication).where(OmOntologyApplication.tenant_id == TENANT))


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()


@pytest.fixture()
def session(app_engine):
    """轻会话替身：refresh 为显式 await 语义（AsyncMock 默认可 await）"""
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    maker = async_sessionmaker(app_engine, expire_on_commit=False)
    return maker()


@pytest.fixture()
def no_fuseki(monkeypatch):
    """隔离删除级联的 Fuseki 副作用（本文件不触图域，仅防万一）"""
    monkeypatch.setattr(
        "ontology.services.workspace.application_service.get_fuseki_client",
        lambda: MagicMock(delete_graph=AsyncMock()),
    )


@pytest.mark.integration
@pytest.mark.asyncio
class TestApplicationUpdateRealDb:
    async def _create(self, session, name="it_app"):
        return await ontology_application_service.create_application(
            session,
            {"name": name, "displayName": "集成应用", "description": None, "config": {}},
            "tester",
        )

    async def test_update_application_roundtrip(self, session, no_fuseki):
        await self._create(session)
        updated = await ontology_application_service.update_application(
            session, "it_app", {"displayName": "改名后", "description": "新说明"}, "tester"
        )
        await session.commit()
        assert updated["displayName"] == "改名后"
        assert updated["description"] == "新说明"
        assert updated["createdAt"] is not None
        assert updated["updatedAt"] is not None

    async def test_update_config_icon_keys_roundtrip(self, session, no_fuseki):
        """config 图标两键真库读写写：写入→覆盖→清除（不残留）"""
        await self._create(session)
        written = await ontology_application_service.update_config(
            session,
            "it_app",
            {"productDomains": ["域"], "iconKey": "Boxes", "iconFileId": "doc-1"},
            "tester",
        )
        await session.commit()
        assert written["config"]["iconKey"] == "Boxes"
        assert written["config"]["iconFileId"] == "doc-1"

        cleared = await ontology_application_service.update_config(
            session,
            "it_app",
            {"productDomains": ["域"], "iconKey": None, "iconFileId": None},
            "tester",
        )
        await session.commit()
        assert cleared["config"]["iconKey"] is None
        assert cleared["config"]["iconFileId"] is None

    async def test_created_row_config_defaults(self, session, no_fuseki):
        """存量语义：不带图标键创建，响应两字段缺省 None"""
        created = await self._create(session)
        await session.commit()
        assert created["config"]["iconKey"] is None
        assert created["config"]["iconFileId"] is None
