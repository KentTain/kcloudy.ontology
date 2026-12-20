"""实体变更事件发布单元测试"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from framework.entity import repository as entity_repository_module
from ontology.events import ENTITY_CHANGED_STREAM, EntityChangedEvent
from ontology.models import Base
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase
from ontology.registry import EntitySpec
from framework.entity.repository import EntityRepository


class _EvtEntity(OntologyEntityBase):
    __tablename__ = "unit_evt_entity"


class _EvtEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "unit_evt_entity_version"


def teardown_module(module):
    for table_name in ("unit_evt_entity", "unit_evt_entity_version"):
        table = Base.metadata.tables.get(f"ontology.{table_name}")
        if table is not None:
            Base.metadata.remove(table)


def _make_repository() -> EntityRepository:
    spec = EntitySpec(
        entity_type="unitEvtEntity",
        collection_path="unitEvtEntities",
        model=_EvtEntity,
        version_model=_EvtEntityVersion,
        permission_resource="unit-evt-entity",
    )
    return EntityRepository(spec)


def _mock_session(first_row=None):
    session = AsyncMock()
    session.add = MagicMock()
    result = MagicMock()
    result.scalars.return_value.first.return_value = first_row
    session.execute.return_value = result
    return session


def _existing_entity() -> _EvtEntity:
    entity = _EvtEntity(
        name="crm", fully_qualified_name="crm", tenant_id="tenant-1", payload={}
    )
    entity.id = "entity-1"
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant_context():
    TenantContext.set_tenant_id("tenant-1")
    yield
    TenantContext.clear()


@pytest.fixture()
def event_capture(monkeypatch):
    """捕获仓库发布的事件（替换全局发布器）"""
    published: list[EntityChangedEvent] = []
    stub = MagicMock()
    stub.publish = AsyncMock(side_effect=lambda event, session=None: published.append(event))
    monkeypatch.setattr(entity_repository_module, "event_publisher", stub)
    return published


@pytest.mark.unit
class TestEntityChangedEvent:
    """事件定义"""

    def test_stream_name(self):
        assert EntityChangedEvent.get_stream_name() == ENTITY_CHANGED_STREAM

    def test_to_dict_contains_payload(self):
        event = EntityChangedEvent(
            tenant_id="t1", entity_type="glossary", change_type="created", version="0.1"
        )
        data = event.to_dict()
        assert data["change_type"] == "created"
        assert data["entity_type"] == "glossary"
        assert data["event_type"] == "EntityChangedEvent"


@pytest.mark.unit
class TestEventEmission:
    """写路径事件发布"""

    async def test_create_emits_created(self, event_capture):
        repository = _make_repository()
        session = _mock_session(first_row=None)
        await repository.create(session, name="crm", payload={})
        assert len(event_capture) == 1
        event = event_capture[0]
        assert event.change_type == "created"
        assert event.entity_type == "unitEvtEntity"
        assert event.tenant_id == "tenant-1"
        assert event.fully_qualified_name == "crm"
        assert event.version == "0.1"

    async def test_update_emits_updated(self, event_capture):
        repository = _make_repository()
        entity = _existing_entity()
        session = _mock_session(first_row=entity)
        await repository.update_entity(session, "entity-1", payload={"a": 1})
        assert event_capture[-1].change_type == "updated"
        assert event_capture[-1].version == "0.2"

    async def test_patch_emits_patched(self, event_capture):
        repository = _make_repository()
        entity = _existing_entity()
        session = _mock_session(first_row=entity)
        await repository.patch_entity(
            session, "entity-1", [{"op": "add", "path": "/a", "value": 1}]
        )
        assert event_capture[-1].change_type == "patched"

    async def test_soft_delete_and_restore_emit(self, event_capture):
        repository = _make_repository()
        entity = _existing_entity()
        session = _mock_session(first_row=entity)
        await repository.soft_delete(session, "entity-1")
        await repository.restore(session, "entity-1")
        assert [e.change_type for e in event_capture] == ["deleted", "restored"]

    async def test_failed_create_emits_nothing(self, event_capture):
        repository = _make_repository()
        existing = _existing_entity()
        session = _mock_session(first_row=existing)
        with pytest.raises(Exception):
            await repository.create(session, name="crm", payload={})
        assert event_capture == []
