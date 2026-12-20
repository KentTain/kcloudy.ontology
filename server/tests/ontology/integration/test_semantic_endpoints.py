"""语义三端点真库集成测试（C7 任务 3.3）

真库验证：字面无关语义召回（向量通道）、类型过滤收敛、similar 邻域
排除自身/无向量信号、跨租户 404 与召回隔离、recommendations 邻域+
排除已浏览+热门回退+用户 404。向量直接落 entity_embedding（1024 维
确定性向量），嵌入提供方经 monkeypatch 桩注入。itest 专用租户用后清理。
"""

import math
import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from iam.models.user import User
from metadata_ingestion.entities import SERVICE_SPECS
from ontology.models.insights import OmWebAnalyticEvent
from ontology.models.embedding import EntityEmbedding
from ontology.models.insights import OmReportData
from framework.entity import repository as repository_module
from ontology.services.search import search_service as search_module
from framework.entity.repository import EntityRepository
from ontology.services.search.semantic_search_service import semantic_search_service

TENANT = "itest-ss"
TENANT2 = "itest-ss2"
USER_ID = "itest-ss-user"
USERNAME = "itest-ss-user"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "service_entity_version",
    "service_entity",
    "entity_embedding",
    "om_web_analytic_event",
    "om_report_data",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
)


@pytest_asyncio.fixture()
async def ss_engine(postgres_engine):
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
            await conn.execute(
                text(f"DELETE FROM iam.users WHERE tenant_id IN ('{TENANT}', '{TENANT2}')")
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

    monkeypatch.setattr(projection_module, "submit_graph_projection_task", AsyncMock())


@pytest.fixture
def stub_vector(monkeypatch):
    def _install(vector: list[float]):
        provider = MagicMock()
        provider.embed = AsyncMock(return_value=[vector])
        monkeypatch.setattr(
            search_module, "get_embedding_provider", lambda: provider
        )

    return _install


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


def _vec(base: float) -> list[float]:
    """确定性 1024 维向量；base 相近则向量近似（cosine 距离极小）"""
    return [math.sin(base + i * 0.001) for i in range(1024)]


async def _create_entity(engine, spec_key: str, name: str) -> str:
    async with _session(engine) as session:
        entity = await EntityRepository(SERVICE_SPECS[spec_key]).create(
            session, name=name, payload={"displayName": name}
        )
        await session.commit()
        return entity.id


async def _put_embedding(
    engine, entity_type: str, entity_id: str, base: float, *, tenant: str = TENANT
):
    async with _session(engine) as session:
        session.add(
            EntityEmbedding(
                tenant_id=tenant,
                entity_type=entity_type,
                entity_id=entity_id,
                content_text="itest",
                embedding=_vec(base),
            )
        )
        await session.commit()


async def _create_user(engine) -> None:
    async with _session(engine) as session:
        session.add(
            User(
                id=USER_ID,
                username=USERNAME,
                tenant_id=TENANT,
            )
        )
        await session.commit()


async def _add_view_event(engine, fqn: str) -> None:
    async with _session(engine) as session:
        session.add(
            OmWebAnalyticEvent(
                tenant_id=TENANT,
                user_id=USER_ID,
                event_type="entityView",
                entity_type="databaseService",
                entity_fqn=fqn,
                event_ts=datetime.now(timezone.utc),
            )
        )
        await session.commit()


@pytest.mark.integration
class TestSemanticEndpoints:
    async def test_semantic_recalls_literal_unrelated(self, ss_engine, stub_vector):
        id_b = await _create_entity(ss_engine, "databaseService", "库存系统服务")
        await _put_embedding(ss_engine, "databaseService", id_b, 1.0)
        stub_vector(_vec(1.0))

        async with _session(ss_engine) as session:
            out = await semantic_search_service.semantic_search(session, "完全不相关检索词")
        ids = [item["id"] for item in out["data"]]
        assert id_b in ids

    async def test_semantic_type_filter_converges(self, ss_engine, stub_vector):
        id_db = await _create_entity(ss_engine, "databaseService", "orders-db")
        id_st = await _create_entity(ss_engine, "storageService", "orders-bucket")
        await _put_embedding(ss_engine, "databaseService", id_db, 2.0)
        await _put_embedding(ss_engine, "storageService", id_st, 2.0)
        stub_vector(_vec(2.0))

        async with _session(ss_engine) as session:
            out_db = await semantic_search_service.semantic_search(
                session, "orders", "databaseService"
            )
            out_st = await semantic_search_service.semantic_search(
                session, "orders", "storageService"
            )
        assert {item["id"] for item in out_db["data"]} == {id_db}
        assert {item["id"] for item in out_st["data"]} == {id_st}

    async def test_similar_excludes_self_and_signals_missing_vector(
        self, ss_engine, stub_vector
    ):
        id_a = await _create_entity(ss_engine, "databaseService", "similar-a")
        id_b = await _create_entity(ss_engine, "databaseService", "similar-b")
        id_c = await _create_entity(ss_engine, "databaseService", "similar-c")
        await _put_embedding(ss_engine, "databaseService", id_a, 3.0)
        await _put_embedding(ss_engine, "databaseService", id_b, 3.0001)

        async with _session(ss_engine) as session:
            out = await semantic_search_service.similar_entities(
                session, "databaseService", id_a
            )
        ids = [item["id"] for item in out["data"]]
        assert id_b in ids
        assert id_a not in ids
        assert out["vectorReady"] is True

        async with _session(ss_engine) as session:
            out_c = await semantic_search_service.similar_entities(
                session, "databaseService", id_c
            )
        assert out_c == {"data": [], "total": 0, "vectorReady": False}

        async with _session(ss_engine) as session:
            with pytest.raises(HTTPException) as exc:
                await semantic_search_service.similar_entities(
                    session, "databaseService", str(uuid.uuid4())
                )
        assert exc.value.status_code == 404

    async def test_cross_tenant_isolation(self, ss_engine, stub_vector):
        id_a = await _create_entity(ss_engine, "databaseService", "tenant-a")
        await _put_embedding(ss_engine, "databaseService", id_a, 4.0)

        TenantContext.set_tenant_id(TENANT2)
        try:
            stub_vector(_vec(4.0))
            async with _session(ss_engine) as session:
                with pytest.raises(HTTPException) as exc:
                    await semantic_search_service.similar_entities(
                        session, "databaseService", id_a
                    )
            assert exc.value.status_code == 404

            async with _session(ss_engine) as session:
                out = await semantic_search_service.semantic_search(session, "tenant-a")
            assert id_a not in [item["id"] for item in out["data"]]
        finally:
            TenantContext.set_tenant_id(TENANT)

    async def test_recommendations_neighborhood_excludes_browsed(
        self, ss_engine, stub_vector
    ):
        id_a = await _create_entity(ss_engine, "databaseService", "rec-a")
        id_b = await _create_entity(ss_engine, "databaseService", "rec-b")
        id_c = await _create_entity(ss_engine, "databaseService", "rec-c")
        await _put_embedding(ss_engine, "databaseService", id_a, 5.0)
        await _put_embedding(ss_engine, "databaseService", id_b, 5.0001)
        await _put_embedding(ss_engine, "databaseService", id_c, 500.0)
        await _create_user(ss_engine)
        await _add_view_event(ss_engine, "rec-a")

        async with _session(ss_engine) as session:
            out = await semantic_search_service.recommendations(
                session, USER_ID, limit=1
            )
        assert [item["id"] for item in out["data"]] == [id_b]

        async with _session(ss_engine) as session:
            out_all = await semantic_search_service.recommendations(session, USER_ID)
        ids = [item["id"] for item in out_all["data"]]
        assert id_a not in ids
        assert id_b in ids

    async def test_recommendations_hot_fallback(self, ss_engine, stub_vector):
        id_b = await _create_entity(ss_engine, "databaseService", "hot-b")
        await _create_user(ss_engine)
        async with _session(ss_engine) as session:
            session.add(
                OmReportData(
                    tenant_id=TENANT,
                    report_data_type="webAnalyticsEntityView",
                    data_date=date.today(),
                    data={
                        "items": [
                            {
                                "entityType": "databaseService",
                                "entityFqn": "hot-b",
                                "viewCount": 3,
                            }
                        ]
                    },
                )
            )
            await session.commit()

        async with _session(ss_engine) as session:
            out = await semantic_search_service.recommendations(session, USER_ID)
        assert [item["id"] for item in out["data"]] == [id_b]

    async def test_recommendations_missing_user_404(self, ss_engine):
        async with _session(ss_engine) as session:
            with pytest.raises(HTTPException) as exc:
                await semantic_search_service.recommendations(
                    session, str(uuid.uuid4())
                )
        assert exc.value.status_code == 404


@pytest.mark.integration
class TestTermSuggestionsEndpoints:
    """C14 D1 资产术语建议真库：排序/排除已绑/双侧向量降级/跨租户 404"""

    async def _create_term(self, engine, glossary: str, name: str, base: float) -> str:
        from ontology.services.glossary.glossary_service import glossary_term_service

        async with _session(engine) as session:
            term = await glossary_term_service.create_term(
                session, {"name": name, "glossary": glossary}
            )
            await session.commit()
        await _put_embedding(engine, "glossaryTerm", term.id, base)
        return term.id

    async def test_suggests_terms_excludes_bound_and_shape(self, ss_engine):
        async with _session(ss_engine) as session:
            from framework.entity.repository import EntityRepository
            from ontology.entities import GLOSSARY_SPEC

            await EntityRepository(GLOSSARY_SPEC).create(
                session, name="gls-sug", payload={"displayName": "建议术语表"}
            )
            await session.commit()

        close_id = await self._create_term(ss_engine, "gls-sug", "close-term", 7.0)
        far_id = await self._create_term(ss_engine, "gls-sug", "far-term", 7.5)
        bound_id = await self._create_term(ss_engine, "gls-sug", "bound-term", 7.0)

        async with _session(ss_engine) as session:
            source = await EntityRepository(SERVICE_SPECS["databaseService"]).create(
                session,
                name="sug-src",
                payload={
                    "displayName": "建议源",
                    "tags": [
                        {
                            "tagFQN": "gls-sug.bound-term",
                            "labelType": "Manual",
                            "state": "Confirmed",
                        }
                    ],
                },
            )
            await session.commit()
        await _put_embedding(ss_engine, "databaseService", source.id, 7.0)

        async with _session(ss_engine) as session:
            out = await semantic_search_service.term_suggestions(
                session, "databaseService", source.id
            )
        assert out["vectorReady"] is True
        ids = [item["id"] for item in out["data"]]
        # bound-term 与源同向量（最近邻）但已绑被排除；close 先于 far
        assert bound_id not in ids
        assert ids.index(close_id) < ids.index(far_id)
        assert out["total"] == 2
        item = out["data"][0]
        assert set(item) >= {
            "id",
            "name",
            "fullyQualifiedName",
            "displayName",
            "description",
            "score",
            "reasons",
        }
        assert item["reasons"] == ["语义相似"]

    async def test_degrades_without_source_vector(self, ss_engine):
        id_src = await _create_entity(ss_engine, "databaseService", "sug-novec")
        async with _session(ss_engine) as session:
            out = await semantic_search_service.term_suggestions(
                session, "databaseService", id_src
            )
        assert out == {"data": [], "total": 0, "vectorReady": False}

    async def test_degrades_without_term_vectors(self, ss_engine):
        """独立租户：源有向量但术语域无任何向量 → vectorReady=false"""
        TenantContext.set_tenant_id(TENANT2)
        try:
            id_src = await _create_entity(ss_engine, "databaseService", "sug-noterm")
            await _put_embedding(
                ss_engine, "databaseService", id_src, 8.0, tenant=TENANT2
            )
            async with _session(ss_engine) as session:
                out = await semantic_search_service.term_suggestions(
                    session, "databaseService", id_src
                )
            assert out == {"data": [], "total": 0, "vectorReady": False}
        finally:
            TenantContext.set_tenant_id(TENANT)

    async def test_cross_tenant_404(self, ss_engine):
        id_src = await _create_entity(ss_engine, "databaseService", "sug-iso")
        TenantContext.set_tenant_id(TENANT2)
        try:
            async with _session(ss_engine) as session:
                with pytest.raises(HTTPException) as exc:
                    await semantic_search_service.term_suggestions(
                        session, "databaseService", id_src
                    )
            assert exc.value.status_code == 404
        finally:
            TenantContext.set_tenant_id(TENANT)

    async def test_unknown_type_404(self, ss_engine):
        async with _session(ss_engine) as session:
            with pytest.raises(HTTPException) as exc:
                await semantic_search_service.term_suggestions(
                    session, "noSuchType", str(uuid.uuid4())
                )
        assert exc.value.status_code == 404
