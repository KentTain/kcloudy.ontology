"""AGE 图谱投影单元测试（P3 任务 4.5）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
import ontology.entities  # noqa: F401
from ontology.models.glossary import GlossaryTermEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.graph import age_graph_service as ags
from ontology.services.graph.age_graph_service import (
    age_graph_service,
    escape_cypher,
    graph_name_for_tenant,
)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("tenant-1")
    yield
    TenantContext.clear()


def _session(scalar_values=None, edge_rows=None):
    session = AsyncMock()
    session.info = {}
    scalar_values = list(scalar_values or [])
    session.executed_sql: list[str] = []

    async def fake_execute(query, params=None):
        session.executed_sql.append(str(query))
        if scalar_values:
            value = scalar_values.pop(0)
            result = MagicMock()
            result.scalar.return_value = value
            result.scalar_one.return_value = value
            if edge_rows is not None and query is not None and "entity_relation" in str(query):
                result.scalars.return_value.all.return_value = edge_rows
            else:
                result.scalars.return_value.all.return_value = []
            return result
        result = MagicMock()
        result.scalars.return_value.all.return_value = edge_rows or []
        return result

    session.execute = fake_execute
    return session


@pytest.mark.unit
class TestGraphBasics:
    def test_graph_name_derivation(self):
        assert graph_name_for_tenant("tenant-1") == "ontology_tenant_1"
        assert graph_name_for_tenant() == "ontology_tenant_1"  # 取上下文

    async def test_invalid_graph_name_rejected(self):
        from ontology.services.graph.age_graph_service import AgeGraphService

        with pytest.raises(ValueError):
            await AgeGraphService().ensure_graph(_session(), tenant_id="Bad Name!")

    def test_escape_cypher(self):
        assert escape_cypher("a'b\\c") == "a\\'b\\\\c"
        assert escape_cypher(None) == ""

    async def test_ensure_graph_creates_once(self):
        # 建图竞态加固：首次 count=0 -> advisory 锁（桩按序出队，占一个标量位）-> 锁内二次 count=0 -> 创建
        session = _session(scalar_values=[0, 0, 0])
        name = await age_graph_service.ensure_graph(session)
        assert name == "ontology_tenant_1"
        assert sum(1 for sql in session.executed_sql if "create_graph" in sql) == 1

        session2 = _session(scalar_values=[1])  # 已存在 -> 不再创建
        await age_graph_service.ensure_graph(session2)
        assert sum(1 for sql in session2.executed_sql if "create_graph" in sql) == 0


@pytest.mark.unit
class TestProjectEntity:
    def _term(self, deleted=False) -> GlossaryTermEntity:
        entity = GlossaryTermEntity(
            name="customer", fully_qualified_name="crm.customer", tenant_id="tenant-1", payload={}
        )
        entity.id = "term-1"
        entity.version = Decimal("0.1")
        entity.deleted = deleted
        return entity

    async def test_project_upserts_node_and_edges(self, monkeypatch):
        edge = EntityRelationEdge(
            from_id="term-1", to_id="tag-1",
            from_entity="glossaryTerm", to_entity="tag",
            relation="tagOf", edge_json={}, tenant_id="tenant-1",
        )
        monkeypatch.setattr(ags.EntityRepository, "get_by_id", AsyncMock(return_value=self._term()))
        session = _session(scalar_values=[1], edge_rows=[edge])

        graph_name = await age_graph_service.project_entity(
            session, entity_type="glossaryTerm", entity_id="term-1"
        )
        executed = session.executed_sql
        assert any("MERGE (n:glossaryTerm" in sql for sql in executed)
        assert any("MERGE (a)-[r:TAGGED]->(b)" in sql for sql in executed)
        assert graph_name == "ontology_tenant_1"

    async def test_deleted_entity_detaches_node(self, monkeypatch):
        monkeypatch.setattr(
            ags.EntityRepository, "get_by_id", AsyncMock(return_value=self._term(deleted=True))
        )
        session = _session(scalar_values=[1])
        await age_graph_service.project_entity(
            session, entity_type="glossaryTerm", entity_id="term-1"
        )
        assert any("DETACH DELETE" in sql for sql in session.executed_sql)

    async def test_missing_entity_detaches_node(self, monkeypatch):
        monkeypatch.setattr(ags.EntityRepository, "get_by_id", AsyncMock(return_value=None))
        session = _session(scalar_values=[1])
        await age_graph_service.project_entity(
            session, entity_type="glossaryTerm", entity_id="ghost"
        )
        assert any("DETACH DELETE" in sql for sql in session.executed_sql)


@pytest.mark.unit
class TestWriteObserverNotification:
    """写路径观察者通知契约（图谱投影/嵌入投递由观察者适配器承接）"""

    async def test_emit_change_notifies_all_observers(self, monkeypatch):
        notified: list[str] = []

        async def fake_observer_a(session, *, change_type, **kwargs):
            notified.append(("a", change_type))

        async def fake_observer_b(session, *, change_type, **kwargs):
            notified.append(("b", change_type))

        from framework.entity import observers as entity_observers

        monkeypatch.setattr(entity_observers, "ENTITY_WRITE_OBSERVERS", [fake_observer_a, fake_observer_b])

        stub = MagicMock()
        stub.publish = AsyncMock()
        monkeypatch.setattr(ags, "event_publisher", stub, raising=False)
        from framework.entity import repository as er

        monkeypatch.setattr(er, "event_publisher", stub)

        from ontology.entities import GLOSSARY_TERM_SPEC
        from framework.entity.repository import EntityRepository

        repository = EntityRepository(GLOSSARY_TERM_SPEC)
        session = _session()
        session.add = MagicMock()
        result_mock = MagicMock()
        result_mock.scalars.return_value.first.return_value = None
        session.execute = AsyncMock(return_value=result_mock)
        await repository.create(session, name="x", payload={})

        kinds = [kind for kind, _ in notified]
        assert "a" in kinds
        assert "b" in kinds
