"""资产实体族（FQN 层级链）单元测试"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from metadata_ingestion.models.service import ServiceEntity
from ontology.registry import get_spec_by_collection
from ontology.services.asset import asset_service as as_module
from ontology.services.asset.asset_service import asset_service


def _service(fqn: str) -> ServiceEntity:
    entity = ServiceEntity(
        name=fqn, fully_qualified_name=fqn, tenant_id="t1", payload={"serviceType": "Postgres"}
    )
    entity.id = f"svc-{fqn}"
    entity.version = Decimal("0.1")
    return entity


def _asset(entity_type: str, fqn: str):
    spec = get_spec_by_collection(
        {
            "database": "databases",
            "databaseSchema": "databaseSchemas",
            "table": "tables",
        }[entity_type]
    )
    entity = spec.model(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload={}
    )
    entity.id = f"{entity_type}-{fqn}"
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

    monkeypatch.setattr(as_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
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
class TestAssetSpecs:
    @pytest.mark.parametrize(
        ("collection", "entity_type"),
        [
            ("databases", "database"),
            ("databaseSchemas", "databaseSchema"),
            ("tables", "table"),
            ("dashboards", "dashboard"),
            ("apiCollections", "apiCollection"),
            ("apiEndpoints", "apiEndpoint"),
        ],
    )
    def test_asset_specs_registered(self, collection, entity_type):
        import ontology.entities  # noqa: F401

        assert get_spec_by_collection(collection).entity_type == entity_type

    def test_v2_parent_field_covers_all_asset_types(self):
        """ASSET_PARENT_FIELD 须覆盖 v2 资产族全部带父容器类型——漏键使创建时
        KeyError('entity_type')（searchIndex 存量缺陷先例：创建恒 500）"""
        from ontology.entities import ASSET_V2_ENTITY_TYPES
        from ontology.services.asset.asset_service import ASSET_PARENT_FIELD

        # query 无父容器、Drive 族四类走 DRIVE_PARENT_FIELD，均走独立分支豁免
        exempt = {"query", "file", "directory", "spreadsheet", "worksheet"}
        for entity_type, _, _ in ASSET_V2_ENTITY_TYPES:
            if entity_type in exempt:
                continue
            assert entity_type in ASSET_PARENT_FIELD, entity_type


@pytest.mark.unit
class TestFqnChain:
    async def test_database_chain(self, fqn_index):
        fqn_index["pg"] = _service("pg")
        session = _session()
        database = await asset_service.create_asset(
            "database", session, {"name": "crm", "parent": "pg"}
        )
        assert database.fully_qualified_name == "pg.crm"
        assert database.payload["service"]["fullyQualifiedName"] == "pg"

    async def test_full_table_chain(self, fqn_index):
        fqn_index["pg"] = _service("pg")
        fqn_index["pg.crm"] = _asset("database", "pg.crm")
        fqn_index["pg.crm.public"] = _asset("databaseSchema", "pg.crm.public")

        session = _session()
        table = await asset_service.create_asset(
            "table",
            session,
            {
                "name": "orders",
                "parent": "pg.crm.public",
                "columns": [
                    {"name": "id", "dataType": "BIGINT", "constraint": "PRIMARY KEY"},
                    {"name": "customer_id", "dataType": "BIGINT"},
                ],
            },
        )
        assert table.fully_qualified_name == "pg.crm.public.orders"
        # 列定义内嵌 payload（OM 行为：column 非独立实体）
        assert [c["name"] for c in table.payload["columns"]] == ["id", "customer_id"]

    async def test_missing_parent_rejected(self, fqn_index):
        session = _session()
        with pytest.raises(EntityNotFoundError):
            await asset_service.create_asset(
                "table", session, {"name": "orders", "parent": "pg.crm.ghost"}
            )

    async def test_api_chain(self, fqn_index):
        fqn_index["petstore"] = _service("petstore")

        session = _session()
        collection = await asset_service.create_asset(
            "apiCollection", session, {"name": "v1", "parent": "petstore"}
        )
        assert collection.fully_qualified_name == "petstore.v1"
        assert collection.payload["service"]["fullyQualifiedName"] == "petstore"

    async def test_parent_required(self, fqn_index):
        session = _session()
        with pytest.raises(ValueError):
            await asset_service.create_asset("database", session, {"name": "x"})
