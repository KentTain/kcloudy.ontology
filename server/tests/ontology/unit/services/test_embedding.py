"""实体嵌入服务/消费者单元测试"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.models.glossary import GlossaryTermEntity
from ontology.services.search import embedding_service as es
from framework.entity import repository as er
from ontology.services.search.embedding_provider import set_embedding_provider
from ontology.services.search.embedding_service import (
    build_embedding_text,
    submit_embedding_task,
    upsert_embedding,
)


def _term() -> GlossaryTermEntity:
    entity = GlossaryTermEntity(
        name="customer",
        fully_qualified_name="crm.customer",
        tenant_id="t1",
        payload={
            "displayName": "客户",
            "description": "客户主数据",
            "tags": [{"tagFQN": "PII.Sensitive"}, {"tagFQN": "TIER.Gold"}],
        },
    )
    entity.id = "term-1"
    entity.version = Decimal("0.1")
    return entity


def _session(first_row=None):
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = first_row
    session.execute.return_value = result
    return session


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()
    set_embedding_provider(None)


@pytest.mark.unit
class TestEmbeddingService:
    def test_build_embedding_text(self):
        text = build_embedding_text(_term())
        assert "customer" in text
        assert "客户" in text
        assert "客户主数据" in text
        assert "PII.Sensitive" in text
        assert "TIER.Gold" in text

    async def test_upsert_inserts_new_row(self):
        session = _session(first_row=None)
        row = await upsert_embedding(
            session,
            entity_type="glossaryTerm",
            entity_id="term-1",
            content_text="x",
            embedding=[0.1] * 1024,
            tenant_id="t1",
        )
        session.add.assert_called_once()
        assert row.entity_type == "glossaryTerm"

    async def test_upsert_updates_existing_row(self):
        existing = MagicMock()
        session = _session(first_row=existing)
        row = await upsert_embedding(
            session,
            entity_type="glossaryTerm",
            entity_id="term-1",
            content_text="new",
            embedding=[0.2] * 1024,
            tenant_id="t1",
        )
        session.add.assert_not_called()
        assert row is existing
        assert existing.content_text == "new"

    async def test_submit_embedding_task_calls_task_service(self, monkeypatch):
        captured = {}

        async def fake_submit(session, **kwargs):
            captured.update(kwargs)

        task_service_mock = MagicMock()
        task_service_mock.submit = fake_submit
        import framework.tasks.service as fts

        monkeypatch.setattr(fts, "task_service", task_service_mock)
        session = _session()
        await submit_embedding_task(session, "glossaryTerm", "term-1")
        assert captured["task_type"] == "ontology_entity_embedding"
        assert captured["queue"] == "ontology_embedding_tasks"
        assert captured["config_snapshot"] == {"entityType": "glossaryTerm", "entityId": "term-1"}


@pytest.mark.unit
class TestRepositoryNotifiesWriteObservers:
    """仓储写路径通知观察者契约（嵌入投递等模块副作用由观察者适配器承接）"""

    async def test_create_notifies_observers(self, monkeypatch):
        notified = []

        async def fake_observer(
            session, *, entity_type, entity_id, entity_fqn, change_type, before, after
        ):
            notified.append((change_type, entity_type, entity_id))

        from framework.entity import observers as entity_observers

        monkeypatch.setattr(entity_observers, "ENTITY_WRITE_OBSERVERS", [fake_observer])

        from ontology.entities import GLOSSARY_TERM_SPEC
        from framework.entity.repository import EntityRepository

        repository = EntityRepository(GLOSSARY_TERM_SPEC)
        session = _session(first_row=None)
        entity = await repository.create(session, name="x", payload={})
        assert notified == [("created", "glossaryTerm", entity.id)]

    async def test_soft_delete_notifies_observers(self, monkeypatch):
        notified = []

        async def fake_observer(session, **kwargs):
            notified.append(kwargs["change_type"])

        from framework.entity import observers as entity_observers

        monkeypatch.setattr(entity_observers, "ENTITY_WRITE_OBSERVERS", [fake_observer])

        from ontology.entities import GLOSSARY_TERM_SPEC
        from framework.entity.repository import EntityRepository

        repository = EntityRepository(GLOSSARY_TERM_SPEC)
        term = _term()
        session = _session(first_row=term)
        await repository.soft_delete(session, "term-1")
        assert notified == ["deleted"]


@pytest.mark.unit
class TestEmbeddingConsumer:
    @staticmethod
    def _stub_task_session(monkeypatch, session):
        from contextlib import asynccontextmanager

        import ontology.listeners.services.queue.embedding_consumer as ec

        @asynccontextmanager
        async def fake_session():
            yield session

        monkeypatch.setattr(ec, "get_task_session", fake_session)

    async def test_execute_upserts_vector(self, monkeypatch):
        term = _term()
        loaded = {"entity": None}

        async def fake_load_entity(session, entity_type, entity_id):
            loaded["entity"] = entity_type
            return term

        monkeypatch.setattr(es, "load_entity", fake_load_entity)
        # 消费者经模块属性引用，直接替换
        import ontology.listeners.services.queue.embedding_consumer as ec

        monkeypatch.setattr(ec, "load_entity", fake_load_entity)

        class FakeProvider:
            async def embed(self, texts):
                return [[0.5] * 1024]

        monkeypatch.setattr(ec, "get_embedding_provider", lambda: FakeProvider())
        upserted = {}

        async def fake_upsert(session, **kwargs):
            upserted.update(kwargs)

        monkeypatch.setattr(ec, "upsert_embedding", fake_upsert)

        session = _session()
        session.commit = AsyncMock()
        self._stub_task_session(monkeypatch, session)

        class _Ctx:
            user_id = None

            async def finish_success(self, result=None, current_step=None):
                self.finished = result

        task = MagicMock()
        task.config_snapshot = {"entityType": "glossaryTerm", "entityId": "term-1"}
        await ec.entity_embedding_task_consumer.execute(task, _Ctx())

        assert upserted["entity_type"] == "glossaryTerm"
        assert upserted["embedding"] == [0.5] * 1024

    async def test_execute_provider_failure_raises_for_retry(self, monkeypatch):
        import ontology.listeners.services.queue.embedding_consumer as ec

        async def fake_load_entity(session, entity_type, entity_id):
            return _term()

        monkeypatch.setattr(ec, "load_entity", fake_load_entity)

        class FailingProvider:
            async def embed(self, texts):
                raise RuntimeError("ai 嵌入服务不可用")

        monkeypatch.setattr(ec, "get_embedding_provider", lambda: FailingProvider())
        self._stub_task_session(monkeypatch, _session())

        class _Ctx:
            user_id = None

            async def finish_success(self, result=None, current_step=None):
                self.finished = result

        task = MagicMock()
        task.config_snapshot = {"entityType": "glossaryTerm", "entityId": "term-1"}
        with pytest.raises(RuntimeError, match="不可用"):
            await ec.entity_embedding_task_consumer.execute(task, _Ctx())

    async def test_http_502_backoff_recovers(self, monkeypatch):
        """瞬时 5xx 在退避档内恢复：不抛异常，退避档位按序消耗。"""
        import httpx

        import ontology.listeners.services.queue.embedding_consumer as ec

        async def fake_load_entity(session, entity_type, entity_id):
            return _term()

        monkeypatch.setattr(ec, "load_entity", fake_load_entity)

        calls = {"n": 0}

        class FlakyProvider:
            async def embed(self, texts):
                calls["n"] += 1
                if calls["n"] <= 2:
                    raise httpx.HTTPStatusError(
                        "502",
                        request=httpx.Request("POST", "http://127.0.0.1:8080/x"),
                        response=httpx.Response(502),
                    )
                return [[0.5] * 1024]

        monkeypatch.setattr(ec, "get_embedding_provider", lambda: FlakyProvider())
        upserted = {}

        async def fake_upsert(session, **kwargs):
            upserted.update(kwargs)

        monkeypatch.setattr(ec, "upsert_embedding", fake_upsert)

        slept = []

        async def fake_sleep(seconds):
            slept.append(seconds)

        monkeypatch.setattr(ec.asyncio, "sleep", fake_sleep)
        self._stub_task_session(monkeypatch, _session())

        class _Ctx:
            user_id = None

            async def finish_success(self, result=None, current_step=None):
                self.finished = result

        task = MagicMock()
        task.config_snapshot = {"entityType": "glossaryTerm", "entityId": "term-1"}
        await ec.entity_embedding_task_consumer.execute(task, _Ctx())

        assert calls["n"] == 3
        assert slept == [5, 15]
        assert upserted["embedding"] == [0.5] * 1024

    async def test_http_502_backoff_exhausted_raises(self, monkeypatch):
        """持续 5xx 退避档耗尽后放行 FAILED→relay 重投兜底。"""
        import httpx

        import ontology.listeners.services.queue.embedding_consumer as ec

        async def fake_load_entity(session, entity_type, entity_id):
            return _term()

        monkeypatch.setattr(ec, "load_entity", fake_load_entity)

        calls = {"n": 0}

        class DeadProvider:
            async def embed(self, texts):
                calls["n"] += 1
                raise httpx.HTTPStatusError(
                    "502",
                    request=httpx.Request("POST", "http://127.0.0.1:8080/x"),
                    response=httpx.Response(502),
                )

        monkeypatch.setattr(ec, "get_embedding_provider", lambda: DeadProvider())

        async def fake_sleep(seconds):
            pass

        monkeypatch.setattr(ec.asyncio, "sleep", fake_sleep)
        self._stub_task_session(monkeypatch, _session())

        class _Ctx:
            user_id = None

            async def finish_success(self, result=None, current_step=None):
                self.finished = result

        task = MagicMock()
        task.config_snapshot = {"entityType": "glossaryTerm", "entityId": "term-1"}
        with pytest.raises(httpx.HTTPStatusError):
            await ec.entity_embedding_task_consumer.execute(task, _Ctx())

        assert calls["n"] == 4  # 首调 + 3 次退避重试
