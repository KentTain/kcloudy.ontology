"""dataContract 契约服务单元测试（创建派生/实体解析/引用校验）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.models.contract import DataContractEntity
from ontology.models.domain import DomainEntity
from ontology.services.contract import contract_service as cs_module
from ontology.services.contract.contract_service import contract_service


def _target(fqn="svc.db.schema.orders", entity_id="tbl-1", name="orders") -> DomainEntity:
    entity = DomainEntity(name=name, fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = entity_id
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def repo_index(monkeypatch):
    index: dict[str, object] = {}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        for entity in index.values():
            if getattr(entity, "id", None) == entity_id:
                return entity
        return None

    monkeypatch.setattr(cs_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(cs_module.EntityRepository, "get_by_id", fake_get_by_id)
    return index


def _session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    return session


@pytest.mark.unit
class TestContractRegistration:
    def test_data_contract_registered(self):
        import ontology.entities  # noqa: F401

        from ontology.registry import get_entity_spec, get_spec_by_collection

        spec = get_entity_spec("dataContract")
        assert spec.collection_path == "dataContracts"
        assert get_spec_by_collection("dataContracts") is spec
        assert "csv" not in spec.capabilities
        assert "social" not in spec.capabilities
        assert "restore" in spec.capabilities
        assert "fqn_ops" in spec.capabilities


@pytest.mark.unit
class TestCreateContract:
    async def test_create_derives_fqn_from_entity(self, repo_index):
        repo_index["svc.db.schema.orders"] = _target()
        contract = await contract_service.create_contract(
            _session(),
            {
                "name": "orders-contract",
                "entity": {"type": "table", "fullyQualifiedName": "svc.db.schema.orders"},
                "sla": {"freshness": 24},
            },
        )
        assert contract.fully_qualified_name == "svc.db.schema.orders.orders-contract"
        assert contract.name == "orders-contract"
        assert contract.payload["entity"]["id"] == "tbl-1"
        assert contract.payload["entity"]["type"] == "table"
        assert contract.payload["entity"]["fullyQualifiedName"] == "svc.db.schema.orders"
        assert contract.payload["sla"] == {"freshness": 24}

    async def test_create_by_entity_id_resolves_fqn(self, repo_index):
        repo_index["svc.db.schema.orders"] = _target()
        contract = await contract_service.create_contract(
            _session(),
            {"name": "c2", "entity": {"type": "table", "id": "tbl-1"}},
        )
        assert contract.fully_qualified_name == "svc.db.schema.orders.c2"
        assert contract.payload["entity"]["fullyQualifiedName"] == "svc.db.schema.orders"

    async def test_create_requires_entity(self, repo_index):
        with pytest.raises(EntityValidationError):
            await contract_service.create_contract(_session(), {"name": "c3"})

    async def test_create_rejects_missing_type(self, repo_index):
        with pytest.raises(EntityValidationError):
            await contract_service.create_contract(
                _session(), {"name": "c3", "entity": {"fullyQualifiedName": "x"}}
            )

    async def test_create_rejects_unknown_entity_type(self, repo_index):
        with pytest.raises(EntityValidationError):
            await contract_service.create_contract(
                _session(), {"name": "c3", "entity": {"type": "ghostType", "id": "x"}}
            )

    async def test_create_rejects_missing_target(self, repo_index):
        with pytest.raises(EntityNotFoundError):
            await contract_service.create_contract(
                _session(), {"name": "c4", "entity": {"type": "table", "id": "ghost"}}
            )


@pytest.mark.unit
class TestContractCreateSchema:
    def test_requires_name_and_entity(self):
        from ontology.schemas.contract.contract import DataContractCreate

        from pydantic import ValidationError as PydanticValidationError

        with pytest.raises(PydanticValidationError):
            DataContractCreate(name="only-name")

    def test_unknown_blocks_passthrough(self):
        from ontology.schemas.contract.contract import DataContractCreate

        ok = DataContractCreate.model_validate(
            {"name": "c", "entity": {"type": "table"}, "sla": {"freshness": 24}}
        )
        assert ok.sla == {"freshness": 24}
