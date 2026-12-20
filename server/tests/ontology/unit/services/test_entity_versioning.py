"""实体版本化单元测试"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.models import Base
from ontology.models.entity_base import OntologyEntityBase, OntologyEntityVersionBase
from ontology.registry import EntitySpec
from framework.entity.repository import EntityRepository


class _VerEntity(OntologyEntityBase):
    __tablename__ = "unit_ver_entity"


class _VerEntityVersion(OntologyEntityVersionBase):
    __tablename__ = "unit_ver_entity_version"


def teardown_module(module):
    for table_name in ("unit_ver_entity", "unit_ver_entity_version"):
        table = Base.metadata.tables.get(f"ontology.{table_name}")
        if table is not None:
            Base.metadata.remove(table)


def _make_repository() -> tuple[EntityRepository, EntitySpec]:
    spec = EntitySpec(
        entity_type="unitVerEntity",
        collection_path="unitVerEntities",
        model=_VerEntity,
        version_model=_VerEntityVersion,
        permission_resource="unit-ver-entity",
    )
    return EntityRepository(spec), spec


def _mock_session(first_row=None, scalars_all=None):
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = first_row
    result.scalars.return_value.all.return_value = scalars_all or []
    session.execute.return_value = result
    return session


def _existing_entity() -> _VerEntity:
    entity = _VerEntity(
        name="crm",
        fully_qualified_name="crm",
        tenant_id="tenant-1",
        payload={"displayName": "CRM"},
    )
    entity.id = "entity-1"
    entity.version = Decimal("0.1")
    return entity


@pytest.mark.unit
class TestEntityVersioning:
    """更新递增版本 + 历史表 + 版本查询"""

    def setup_method(self):
        TenantContext.set_tenant_id("tenant-1")

    def teardown_method(self):
        TenantContext.clear()

    async def test_update_bumps_version_and_records_history(self):
        repository, spec = _make_repository()
        entity = _existing_entity()
        session = _mock_session(first_row=entity)

        updated = await repository.update_entity(
            session, "entity-1", payload={"displayName": "CRM v2"}
        )

        assert updated.version == Decimal("0.2")
        version_rows = [call.args[0] for call in session.add.call_args_list]
        version_rows = [row for row in version_rows if isinstance(row, spec.version_model)]
        assert len(version_rows) == 1
        assert version_rows[0].version == Decimal("0.2")
        # C7 D3：payload 快照含写路径物化的拼音（随业务写同事务，不额外递增）
        assert version_rows[0].payload == {
            "displayName": "CRM v2",
            "pinyin": {"abbr": "c c v", "full": "crm crm v2"},
        }

    async def test_update_missing_entity_raises(self):
        repository, _ = _make_repository()
        session = _mock_session(first_row=None)
        with pytest.raises(EntityNotFoundError):
            await repository.update_entity(session, "missing", payload={})

    async def test_create_records_initial_version(self):
        repository, spec = _make_repository()
        session = _mock_session(first_row=None)

        entity = await repository.create(session, name="crm", payload={"displayName": "CRM"})

        version_rows = [call.args[0] for call in session.add.call_args_list]
        version_rows = [row for row in version_rows if isinstance(row, spec.version_model)]
        assert len(version_rows) == 1
        assert version_rows[0].entity_id == entity.id
        assert version_rows[0].version == Decimal("0.1")

    async def test_list_versions_requires_entity(self):
        repository, _ = _make_repository()
        session = _mock_session(first_row=None)
        with pytest.raises(EntityNotFoundError):
            await repository.list_versions(session, "missing")

    async def test_list_versions_returns_rows(self):
        repository, _ = _make_repository()
        entity = _existing_entity()
        version_row = _VerEntityVersion(
            entity_id="entity-1",
            name="crm",
            fully_qualified_name="crm",
            version=Decimal("0.1"),
            payload={},
            tenant_id="tenant-1",
        )
        session = _mock_session(first_row=entity, scalars_all=[version_row])
        versions = await repository.list_versions(session, "entity-1")
        assert versions == [version_row]

    async def test_get_version_returns_matching_row(self):
        repository, _ = _make_repository()
        entity = _existing_entity()
        version_row = _VerEntityVersion(
            entity_id="entity-1",
            name="crm",
            fully_qualified_name="crm",
            version=Decimal("0.1"),
            payload={},
            tenant_id="tenant-1",
        )
        session = _mock_session(first_row=entity)
        session.execute.return_value.scalars.return_value.first.return_value = version_row

        found = await repository.get_version(session, "entity-1", Decimal("0.1"))
        assert found is version_row
