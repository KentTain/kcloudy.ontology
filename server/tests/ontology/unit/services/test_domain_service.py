"""domain/dataProduct 服务单元测试（层级/派生/资产挂载计数）"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.models.domain import DataProductEntity, DomainEntity
from ontology.models.glossary import GlossaryTermEntity
from ontology.models.entity_relation import EntityRelationEdge
from ontology.services.domain import domain_service as ds_module
from ontology.services.domain.domain_service import domain_service


def _domain(fqn: str, domain_id: str | None = None, parent_fqn: str | None = None) -> DomainEntity:
    payload = {"parent": {"fullyQualifiedName": parent_fqn}} if parent_fqn else {}
    entity = DomainEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = domain_id or f"dom-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _dp(fqn: str) -> DataProductEntity:
    entity = DataProductEntity(name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = f"dp-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _asset(fqn="crm.customer") -> GlossaryTermEntity:
    entity = GlossaryTermEntity(name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={})
    entity.id = "asset-1"
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture()
def fqn_index(monkeypatch):
    index: dict[str, object] = {}

    async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
        return index.get(fqn)

    async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
        for entity in index.values():
            if getattr(entity, "id", None) == entity_id:
                return entity
        return None

    monkeypatch.setattr(ds_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(ds_module.EntityRepository, "get_by_id", fake_get_by_id)
    return index


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestDomainHierarchy:
    async def test_create_root_domain(self, fqn_index):
        session = _session()
        domain = await domain_service.create_domain(session, {"name": "sales", "domainType": "Aggregate"})
        assert domain.fully_qualified_name == "sales"

    async def test_create_child_domain_derives_fqn(self, fqn_index):
        fqn_index["sales"] = _domain("sales")
        session = _session()
        domain = await domain_service.create_domain(
            session, {"name": "crm", "parent": "sales"}
        )
        assert domain.fully_qualified_name == "sales.crm"

    async def test_create_child_missing_parent_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await domain_service.create_domain(session, {"name": "crm", "parent": "ghost"})

    async def test_hierarchy_builds_tree(self, fqn_index, monkeypatch):
        fqn_index["sales"] = _domain("sales", "dom-sales")
        fqn_index["sales.crm"] = _domain("sales.crm", "dom-crm", parent_fqn="sales")
        rows = [fqn_index["sales"], fqn_index["sales.crm"]]

        async def fake_list(session):
            return rows

        monkeypatch.setattr(domain_service, "_list_domains", fake_list)
        tree = await domain_service.hierarchy(_session())
        assert tree[0]["name"] == "sales"
        assert [c["name"] for c in tree[0]["children"]] == ["crm"]


@pytest.mark.unit
class TestDataProduct:
    async def test_create_data_product_derives_fqn(self, fqn_index):
        fqn_index["sales"] = _domain("sales")
        session = _session()
        dp = await domain_service.create_data_product(
            session, {"name": "revenue", "domain": "sales"}
        )
        assert dp.fully_qualified_name == "sales.revenue"

    async def test_create_data_product_missing_domain(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await domain_service.create_data_product(
                session, {"name": "revenue", "domain": "ghost"}
            )


@pytest.mark.unit
class TestDomainAssets:
    async def test_add_asset_writes_edge(self, fqn_index):
        fqn_index["sales"] = _domain("sales", "dom-sales")
        fqn_index["crm.customer"] = _asset()
        session = _session()

        await domain_service.add_asset(session, "glossaryTerms", "crm.customer", "domain", "sales")
        edges = [c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], EntityRelationEdge)]
        assert len(edges) == 1
        assert edges[0].relation == "assetOf"
        assert edges[0].to_id == "dom-sales"

    async def test_add_asset_missing_target_rejected(self, fqn_index):
        fqn_index["crm.customer"] = _asset()
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await domain_service.add_asset(session, "glossaryTerms", "crm.customer", "domain", "ghost")

    async def test_asset_counts(self, fqn_index, monkeypatch):
        fqn_index["sales"] = _domain("sales", "dom-sales")
        result_mock = MagicMock()
        result_mock.all.return_value = [("table", 2), ("topic", 1)]
        session = _session()
        session.execute.return_value = result_mock

        counts = await domain_service.asset_counts(session, "domain", "sales")
        assert counts == {"count": 3, "counts": {"table": 2, "topic": 1}}


def _table(fqn: str, asset_id: str):
    entity = GlossaryTermEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={}
    )
    entity.id = asset_id
    entity.version = Decimal("0.1")
    return entity


class _SequenceExecute:
    """按调用序返回预置结果的 session.execute 桩"""

    def __init__(self, results):
        self._results = list(results)

    async def __call__(self, *_args, **_kwargs):
        return self._results.pop(0)


def _count_result(value):
    result = MagicMock()
    result.scalar_one.return_value = value
    return result


def _all_result(rows):
    result = MagicMock()
    result.all.return_value = rows
    result.scalars.return_value.all.return_value = rows
    return result


@pytest.mark.unit
class TestDomainListAssets:
    async def test_missing_domain_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await domain_service.list_assets(session, "domain", "ghost")

    async def test_paginated_rows_serialized(self, fqn_index, monkeypatch):
        fqn_index["sales"] = _domain("sales", "dom-sales")
        monkeypatch.setattr(
            ds_module,
            "get_entity_spec",
            lambda _t: type("S", (), {"model": GlossaryTermEntity, "entity_type": "table"})(),
        )
        asset_rows = [_table("crm.orders", "asset-1"), _table("crm.customer", "asset-2")]
        session = AsyncMock()
        session.info = {}
        session.execute = _SequenceExecute(
            [
                _count_result(2),
                _all_result([("table", "asset-1"), ("table", "asset-2")]),
                _all_result(asset_rows),
            ]
        )
        items, total = await domain_service.list_assets(session, "domain", "sales")
        assert total == 2
        assert [item["fullyQualifiedName"] for item in items] == ["crm.orders", "crm.customer"]

    async def test_deleted_edges_dropped_from_rows(self, fqn_index, monkeypatch):
        fqn_index["sales"] = _domain("sales", "dom-sales")
        monkeypatch.setattr(
            ds_module,
            "get_entity_spec",
            lambda _t: type("S", (), {"model": GlossaryTermEntity, "entity_type": "table"})(),
        )
        session = AsyncMock()
        session.info = {}
        session.execute = _SequenceExecute(
            [
                _count_result(1),
                _all_result([("table", "asset-gone")]),
                _all_result([]),
            ]
        )
        items, total = await domain_service.list_assets(session, "domain", "sales")
        assert total == 1
        assert items == []


@pytest.mark.unit
class TestBulkAssets:
    async def test_bulk_add_writes_edges_idempotent(self, fqn_index):
        fqn_index["sales"] = _domain("sales", "dom-sales")
        fqn_index["crm.orders"] = _table("crm.orders", "asset-1")
        session = _session()
        # 第一轮：边不存在（count=0）；第二轮：已存在（count=1）
        session.execute = _SequenceExecute([_count_result(0), _count_result(1)])

        await domain_service.bulk_add_assets(
            session, "domain", "sales", [{"type": "table", "fullyQualifiedName": "crm.orders"}]
        )
        await domain_service.bulk_add_assets(
            session, "domain", "sales", [{"type": "table", "fullyQualifiedName": "crm.orders"}]
        )
        edges = [
            c.args[0] for c in session.add.call_args_list if isinstance(c.args[0], EntityRelationEdge)
        ]
        assert len(edges) == 1

    async def test_bulk_add_rejects_atomically_on_invalid_ref(self, fqn_index):
        fqn_index["sales"] = _domain("sales", "dom-sales")
        fqn_index["crm.orders"] = _table("crm.orders", "asset-1")
        session = _session()
        session.execute = _SequenceExecute([])
        with pytest.raises(EntityNotFoundError) as error:
            await domain_service.bulk_add_assets(
                session,
                "domain",
                "sales",
                [
                    {"type": "table", "fullyQualifiedName": "crm.orders"},
                    {"type": "table", "fullyQualifiedName": "crm.ghost"},
                ],
            )
        assert "crm.ghost" in str(error.value)
        assert not any(
            isinstance(c.args[0], EntityRelationEdge) for c in session.add.call_args_list
        )

    async def test_bulk_remove_requires_existing_refs(self, fqn_index):
        fqn_index["sales"] = _domain("sales", "dom-sales")
        session = _session()
        session.execute = _SequenceExecute([])
        with pytest.raises(EntityNotFoundError):
            await domain_service.bulk_remove_assets(
                session, "domain", "sales", [{"type": "table", "fullyQualifiedName": "crm.ghost"}]
            )


@pytest.mark.unit
class TestHierarchyDetails:
    async def test_node_detail_fields(self, fqn_index, monkeypatch):
        parent = _domain("sales", "dom-sales")
        parent.payload["displayName"] = "销售域"
        parent.payload["domainType"] = "Aggregate"
        child_a = _domain("sales.crm", "dom-crm", parent_fqn="sales")
        child_b = _domain("sales.ads", "dom-ads", parent_fqn="sales")
        monkeypatch.setattr(domain_service, "_list_domains", AsyncMock(return_value=[parent, child_a, child_b]))
        tree = await domain_service.hierarchy(_session())
        node = tree[0]
        assert node["displayName"] == "销售域"
        assert node["domainType"] == "Aggregate"
        assert node["childrenCount"] == 2

    async def test_parent_soft_deleted_falls_back_to_root(self, fqn_index, monkeypatch):
        child = _domain("sales.crm", "dom-crm", parent_fqn="sales")
        monkeypatch.setattr(domain_service, "_list_domains", AsyncMock(return_value=[child]))
        tree = await domain_service.hierarchy(_session())
        assert [node["fullyQualifiedName"] for node in tree] == ["sales.crm"]
        assert tree[0]["childrenCount"] == 0
