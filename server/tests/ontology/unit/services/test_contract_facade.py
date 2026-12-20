"""dataContract 契约面单元测试（读取/search/挂接/结果/草稿校验）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.models.contract import DataContractEntity
from ontology.models.domain import DomainEntity
from ontology.services.contract import contract_service as cs_module
from ontology.services.quality import test_result_service as trs_module
from ontology.services.contract.contract_service import contract_service
from ontology.services.entity.entity_serializer import entity_to_om_dict


def _target(fqn="svc.db.schema.orders", entity_id="tbl-1", name="orders") -> DomainEntity:
    entity = DomainEntity(
        name=name,
        fully_qualified_name=fqn,
        tenant_id="t1",
        payload={"columns": [{"name": "order_id"}, {"name": "amount"}]},
    )
    entity.id = entity_id
    entity.version = Decimal("0.1")
    return entity


def _contract(payload: dict, fqn="svc.db.schema.orders.orders-contract", name="orders-contract"):
    entity = DataContractEntity(
        name=name, fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = "dc-1"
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


def _rows_result(rows):
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    result.scalars.return_value.first.return_value = rows[0] if rows else None
    return result


def _scalar_result(value):
    result = MagicMock()
    result.scalar_one.return_value = value
    return result


class _ExecuteStub:
    def __init__(self, results):
        self._results = list(results)

    async def __call__(self, *_args, **_kwargs):
        return self._results.pop(0)


def _session(results) -> AsyncMock:
    session = AsyncMock()
    session.execute = _ExecuteStub(results)
    session.add = MagicMock()
    session.info = {}
    return session


@pytest.mark.unit
class TestListByEntity:
    async def test_returns_rows_and_total(self):
        contract = _contract({"entity": {"type": "table", "fullyQualifiedName": "svc.db.schema.orders"}})
        session = _session([_scalar_result(1), _rows_result([contract])])
        entities, total = await contract_service.list_by_entity(
            session, "svc.db.schema.orders"
        )
        assert total == 1
        assert entities == [contract]

    async def test_empty_when_no_contract(self):
        session = _session([_scalar_result(0), _rows_result([])])
        entities, total = await contract_service.list_by_entity(session, "svc.db.schema.other")
        assert entities == []
        assert total == 0


@pytest.mark.unit
class TestSearch:
    async def test_search_returns_rows_and_total(self):
        contract = _contract({"displayName": "订单契约"})
        session = _session([_scalar_result(1), _rows_result([contract])])
        entities, total = await contract_service.search(session, "订单")
        assert total == 1
        assert entities == [contract]

    async def test_empty_q_lists_all(self):
        session = _session([_scalar_result(0), _rows_result([])])
        entities, total = await contract_service.search(session, "")
        assert total == 0
        assert entities == []


@pytest.mark.unit
class TestProductContract:
    async def test_returns_contract_of_product(self, repo_index):
        repo_index["dp-1"] = _target(fqn="dp.core", entity_id="dp-1", name="core")
        contract = _contract({"entity": {"type": "dataProduct", "id": "dp-1"}})
        session = _session([_rows_result([contract])])
        resolved = await contract_service.contract_for_data_product(session, "dp-1")
        assert resolved is contract

    async def test_product_missing_404(self, repo_index):
        session = _session([])
        with pytest.raises(EntityNotFoundError):
            await contract_service.contract_for_data_product(session, "ghost")

    async def test_no_contract_404(self, repo_index):
        repo_index["dp-2"] = _target(fqn="dp.core", entity_id="dp-2", name="core")
        session = _session([_rows_result([])])
        with pytest.raises(EntityNotFoundError):
            await contract_service.contract_for_data_product(session, "dp-2")


@pytest.mark.unit
class TestPutResult:
    async def test_writes_latest_result_and_keeps_payload(self, monkeypatch):
        contract = _contract({"entity": {"type": "table"}, "sla": {"freshness": 24}})
        captured: dict = {}

        async def fake_require(self, session, entity_id, *, include_deleted=False):
            return contract

        async def fake_update(self, session, entity_id, *, payload=None):
            captured["payload"] = payload
            contract.payload = payload
            contract.version = Decimal("0.2")
            return contract

        monkeypatch.setattr(cs_module.EntityRepository, "require_by_id", fake_require)
        monkeypatch.setattr(cs_module.EntityRepository, "update_entity", fake_update)
        session = _session([])
        await contract_service.put_result(
            session,
            "dc-1",
            {
                "id": "res-1",
                "dataContractFQN": contract.fully_qualified_name,
                "timestamp": 1727600000000,
                "contractExecutionStatus": "Failed",
                "result": "2/5 checks failed",
            },
        )
        assert captured["payload"]["latestResult"]["status"] == "Failed"
        assert captured["payload"]["latestResult"]["timestamp"] == 1727600000000
        assert captured["payload"]["latestResult"]["message"] == "2/5 checks failed"
        assert captured["payload"]["sla"] == {"freshness": 24}

    async def test_rejects_unknown_status(self, monkeypatch):
        contract = _contract({})
        monkeypatch.setattr(
            cs_module.EntityRepository,
            "require_by_id",
            AsyncMock(return_value=contract),
        )
        session = _session([])
        with pytest.raises(EntityValidationError):
            await contract_service.put_result(
                session, "dc-1", {"contractExecutionStatus": "Bogus"}
            )


@pytest.mark.unit
class TestAggregateResults:
    async def test_no_suite_returns_none(self, repo_index):
        contract = _contract({"entity": {"type": "table"}})
        summary = await contract_service.aggregate_results(_session([]), contract)
        assert summary is None

    async def test_failed_suite_reflects_failure(self, repo_index, monkeypatch):
        suite = _target(fqn="svc.db.schema.orders.testSuite", entity_id="suite-1", name="testSuite")
        repo_index["suite-1"] = suite
        contract = _contract(
            {"entity": {"type": "table"}, "testSuite": {"id": "suite-1", "type": "testSuite"}}
        )

        async def fake_summary(session, suite_row):
            return {"success": 3, "failed": 2, "aborted": 0, "queued": 0, "total": 5}

        monkeypatch.setattr(trs_module, "execution_summary", fake_summary)
        summary = await contract_service.aggregate_results(_session([]), contract)
        assert summary["contractExecutionStatus"] == "Failed"
        assert summary["latestDataContractResult"]["percent"] == 60.0
        assert summary["latestResult"]["status"] == "Failed"

    async def test_all_success(self, repo_index, monkeypatch):
        suite = _target(fqn="svc.db.schema.orders.testSuite", entity_id="suite-1", name="testSuite")
        repo_index["suite-1"] = suite
        contract = _contract(
            {"entity": {"type": "table"}, "testSuite": {"id": "suite-1", "type": "testSuite"}}
        )

        async def fake_summary(session, suite_row):
            return {"success": 4, "failed": 0, "aborted": 0, "queued": 0, "total": 4}

        monkeypatch.setattr(trs_module, "execution_summary", fake_summary)
        summary = await contract_service.aggregate_results(_session([]), contract)
        assert summary["contractExecutionStatus"] == "Success"
        assert summary["latestDataContractResult"]["percent"] == 100.0

    async def test_no_results_queued(self, repo_index, monkeypatch):
        suite = _target(fqn="svc.db.schema.orders.testSuite", entity_id="suite-1", name="testSuite")
        repo_index["suite-1"] = suite
        contract = _contract(
            {"entity": {"type": "table"}, "testSuite": {"id": "suite-1", "type": "testSuite"}}
        )

        async def fake_summary(session, suite_row):
            return {"success": 0, "failed": 0, "aborted": 0, "queued": 2, "total": 2}

        monkeypatch.setattr(trs_module, "execution_summary", fake_summary)
        summary = await contract_service.aggregate_results(_session([]), contract)
        assert summary["contractExecutionStatus"] == "Queued"


# OM dataContract.json 顶层属性集（additionalProperties=false ≡ vendored
# pydantic extra_forbidden；payload 平铺键越界即 ometa 直连读崩）——C8 D5 出站核对
OM_DATA_CONTRACT_TOP_LEVEL_KEYS = frozenset(
    {
        "changeDescription", "contractUpdates", "createdAt", "createdBy", "deleted",
        "description", "displayName", "effectiveFrom", "effectiveUntil", "entity",
        "entityStatus", "extension", "fullyQualifiedName", "href", "id",
        "impersonatedBy", "incrementalChangeDescription", "inherited", "latestResult",
        "name", "odcsElementExtensions", "odcsQualityRules", "owners",
        "qualityExpectations", "reviewers", "schema", "security", "semantics", "sla",
        "sourceUrl", "termsOfUse", "testSuite", "updatedAt", "updatedBy", "version",
    }
)


@pytest.mark.unit
class TestOutboundShape:
    def test_serialized_keys_subset_of_om_schema(self):
        contract = _contract(
            {
                "entity": {"type": "table", "fullyQualifiedName": "svc.db.schema.orders"},
                "sla": {"freshness": 24},
                "latestResult": {"status": "Failed", "timestamp": 1727600000000},
                "pinyin": "ding-dan-qi-yue",
            }
        )
        out = entity_to_om_dict(contract)
        assert "pinyin" not in out
        assert set(out) <= OM_DATA_CONTRACT_TOP_LEVEL_KEYS
        assert out["latestResult"]["status"] == "Failed"
        assert out["sla"] == {"freshness": 24}


@pytest.mark.unit
class TestValidateDraft:
    async def test_missing_entity(self, repo_index):
        errors = await contract_service.validate_draft(_session([]), {"name": "c"})
        assert any("entity" in error for error in errors)

    async def test_unknown_suite(self, repo_index):
        errors = await contract_service.validate_draft(
            _session([]),
            {
                "entity": {"type": "table", "fullyQualifiedName": "svc.db.schema.orders"},
                "testSuite": {"id": "ghost-suite", "type": "testSuite"},
            },
        )
        assert any("testSuite" in error for error in errors)

    async def test_schema_columns_mismatch(self, repo_index):
        repo_index["svc.db.schema.orders"] = _target()
        errors = await contract_service.validate_draft(
            _session([]),
            {
                "entity": {"type": "table", "fullyQualifiedName": "svc.db.schema.orders"},
                "schema": [{"name": "ghost_column"}, {"name": "order_id"}],
            },
        )
        assert any("ghost_column" in error for error in errors)

    async def test_valid_draft_passes(self, repo_index):
        repo_index["svc.db.schema.orders"] = _target()
        errors = await contract_service.validate_draft(
            _session([]),
            {
                "entity": {"type": "table", "fullyQualifiedName": "svc.db.schema.orders"},
                "schema": [{"name": "order_id"}, {"name": "amount"}],
            },
        )
        assert errors == []
