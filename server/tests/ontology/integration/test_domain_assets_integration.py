"""domain 资产面 OM 契约对齐集成测试（真库，C8 组3 任务 3.5）

覆盖：批量挂摘原子性/幂等、list_assets 分页与 type 过滤、双形态挂载、
跨租户拒绝、与自研单资产端点并存互不干扰、hierarchy childrenCount 与
父软删回落根。itest 租户用后零残留。
"""

import pytest
import pytest_asyncio
from sqlalchemy import text

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.controllers.domain.domain_controller import _target_fqn_by_id, list_domain_assets
from ontology.services.domain import domain_service as ds_module
from ontology.services.domain.domain_service import domain_service
from ontology.services.asset.asset_service import asset_service
from framework.entity.repository import EntityRepository
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-da-a"
TENANT_B = "itest-da-b"

_SQL_TABLES = (
    "entity_relation",
    "domain_entity_version",
    "domain_entity",
    "data_product_entity_version",
    "data_product_entity",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)


@pytest_asyncio.fixture()
async def da_engine(postgres_engine):
    register_tenant_auto_filter()
    # 生产由 engine_pool 注册；测试引擎直建需补注册 before_insert 租户自动填充
    register_tenant_events()
    for tenant in (TENANT_A, TENANT_B):
        await _cleanup(postgres_engine, tenant)
    yield postgres_engine
    for tenant in (TENANT_A, TENANT_B):
        await _cleanup(postgres_engine, tenant)


async def _cleanup(engine, tenant: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(engine) as session:
        for table in _SQL_TABLES:
            await session.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{tenant}'")
            )
        await session.commit()


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    class _Stub:
        async def publish(self, *args, **kwargs):
            return None

    monkeypatch.setattr(er, "event_publisher", _Stub())


def _session(engine):
    from sqlalchemy.ext.asyncio import AsyncSession

    return AsyncSession(engine, expire_on_commit=False)


async def _seed_domain(engine, name: str, parent: str | None = None, **payload):
    async with _session(engine) as session:
        domain = await domain_service.create_domain(session, {"name": name, **({"parent": parent} if parent else {}), **payload})
        await session.commit()
        return domain


async def _seed_table(engine, name: str = "orders", suffix: str = "") -> str:
    service_name = f"pg-da{suffix}"
    database_name = f"crm-da{suffix}"
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService", session, {"name": service_name, "serviceType": "Postgres"}
        )
        await session.commit()
    async with _session(engine) as session:
        database = await asset_service.create_asset(
            "database", session, {"name": database_name, "parent": service_name}
        )
        await session.commit()
    async with _session(engine) as session:
        schema = await asset_service.create_asset(
            "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
        )
        await session.commit()
    async with _session(engine) as session:
        table = await asset_service.create_asset(
            "table",
            session,
            {"name": name, "parent": schema.fully_qualified_name, "columns": [{"name": "id"}]},
        )
        await session.commit()
        return table.fully_qualified_name


async def _edge_count(engine, tenant: str) -> int:
    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(engine) as session:
        return (
            await session.execute(
                text(
                    f"SELECT count(*) FROM ontology.entity_relation "
                    f"WHERE tenant_id = '{tenant}' AND relation = 'assetOf'"
                )
            )
        ).scalar_one()


@pytest.mark.integration
@pytest.mark.asyncio
class TestBulkMount:
    async def test_bulk_add_idempotent(self, da_engine):
        table_fqn = await _seed_table(da_engine)
        await _seed_domain(da_engine, "sales")
        async with _session(da_engine) as session:
            first = await domain_service.bulk_add_assets(
                session, "domain", "sales", [{"type": "table", "fullyQualifiedName": table_fqn}]
            )
            await session.commit()
        async with _session(da_engine) as session:
            second = await domain_service.bulk_add_assets(
                session, "domain", "sales", [{"type": "table", "fullyQualifiedName": table_fqn}]
            )
            await session.commit()
        assert [row["fullyQualifiedName"] for row in first["success"]] == [table_fqn]
        assert second["success"] == []
        assert await _edge_count(da_engine, TENANT_A) == 1

    async def test_bulk_add_rejects_atomically_on_invalid_ref(self, da_engine):
        await _seed_table(da_engine)
        await _seed_domain(da_engine, "sales")
        async with _session(da_engine) as session:
            with pytest.raises(EntityNotFoundError) as error:
                await domain_service.bulk_add_assets(
                    session,
                    "domain",
                    "sales",
                    [
                        {"type": "table", "fullyQualifiedName": "pg-da.crm-da.public.orders"},
                        {"type": "table", "fullyQualifiedName": "pg-da.crm-da.public.ghost"},
                    ],
                )
            await session.rollback()
        assert "ghost" in str(error.value)
        assert await _edge_count(da_engine, TENANT_A) == 0

    async def test_bulk_remove_drops_edges(self, da_engine):
        table_fqn = await _seed_table(da_engine)
        await _seed_domain(da_engine, "sales")
        async with _session(da_engine) as session:
            await domain_service.bulk_add_assets(
                session, "domain", "sales", [{"type": "table", "fullyQualifiedName": table_fqn}]
            )
            await session.commit()
        async with _session(da_engine) as session:
            removed = await domain_service.bulk_remove_assets(
                session, "domain", "sales", [{"type": "table", "fullyQualifiedName": table_fqn}]
            )
            await session.commit()
        assert [row["fullyQualifiedName"] for row in removed["success"]] == [table_fqn]
        assert await _edge_count(da_engine, TENANT_A) == 0

    async def test_bulk_remove_requires_existing_refs(self, da_engine):
        await _seed_domain(da_engine, "sales")
        async with _session(da_engine) as session:
            with pytest.raises(EntityNotFoundError):
                await domain_service.bulk_remove_assets(
                    session,
                    "domain",
                    "sales",
                    [{"type": "table", "fullyQualifiedName": "pg-da.crm-da.public.ghost"}],
                )


@pytest.mark.integration
@pytest.mark.asyncio
class TestListAssets:
    async def test_pagination_and_type_filter(self, da_engine):
        orders_fqn = await _seed_table(da_engine, "orders")
        customer_fqn = await _seed_table(da_engine, "customer", suffix="2")
        await _seed_domain(da_engine, "sales")
        refs = [
            {"type": "table", "fullyQualifiedName": fqn}
            for fqn in (orders_fqn, customer_fqn)
        ]
        async with _session(da_engine) as session:
            await domain_service.bulk_add_assets(session, "domain", "sales", refs)
            await session.commit()
        async with _session(da_engine) as session:
            page1, total = await domain_service.list_assets(
                session, "domain", "sales", limit=1, offset=0
            )
            page2, _ = await domain_service.list_assets(
                session, "domain", "sales", limit=1, offset=1
            )
        assert total == 2
        # 边序按 created_at,id 排序：同批插入序不锚定，两页不重叠且合计覆盖
        assert {page1[0]["fullyQualifiedName"], page2[0]["fullyQualifiedName"]} == {
            orders_fqn,
            customer_fqn,
        }
        async with _session(da_engine) as session:
            filtered, filtered_total = await domain_service.list_assets(
                session, "domain", "sales", entity_type="topic"
            )
        assert filtered == [] and filtered_total == 0

    async def test_missing_domain_404(self, da_engine):
        async with _session(da_engine) as session:
            with pytest.raises(EntityNotFoundError):
                await domain_service.list_assets(session, "domain", "ghost")

    async def test_dual_shape_mount_and_self_serve_coexist(self, da_engine):
        """/{id}/assets 与 /name/{fqn}/assets 双形态 + 自研单资产挂载并存"""
        table_fqn = await _seed_table(da_engine)
        domain = await _seed_domain(da_engine, "sales")
        async with _session(da_engine) as session:
            await domain_service.add_asset(
                session, "tables", table_fqn, "domain", "sales"
            )
            await session.commit()
        async with _session(da_engine) as session:
            resolved_fqn = await _target_fqn_by_id(session, "domain", domain.id)
        assert resolved_fqn == "sales"
        async with _session(da_engine) as session:
            by_id_response = await list_domain_assets(
                domain.id, None, 10, None, None, session
            )
        assert by_id_response["paging"]["total"] == 1
        assert by_id_response["assets"][0]["fullyQualifiedName"] == table_fqn
        async with _session(da_engine) as session:
            counts = await domain_service.asset_counts(session, "domain", "sales")
        assert counts == {"count": 1, "counts": {"table": 1}}

    async def test_soft_deleted_entity_dropped_but_edge_counted(self, da_engine):
        table_fqn = await _seed_table(da_engine)
        await _seed_domain(da_engine, "sales")
        async with _session(da_engine) as session:
            await domain_service.bulk_add_assets(
                session, "domain", "sales", [{"type": "table", "fullyQualifiedName": table_fqn}]
            )
            await session.commit()
        async with _session(da_engine) as session:
            spec_repo = EntityRepository(ds_module.get_entity_spec("table"))
            table_row = await spec_repo.get_by_fqn(session, table_fqn)
            await spec_repo.soft_delete(session, table_row.id)
            await session.commit()
        async with _session(da_engine) as session:
            items, total = await domain_service.list_assets(session, "domain", "sales")
        assert total == 1
        assert items == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestHierarchyDetails:
    async def test_children_count_and_detail_fields(self, da_engine):
        parent = await _seed_domain(da_engine, "sales", displayName="销售域", domainType="Aggregate")
        await _seed_domain(da_engine, "crm", parent="sales")
        await _seed_domain(da_engine, "ads", parent="sales")
        async with _session(da_engine) as session:
            tree = await domain_service.hierarchy(session)
        node = tree[0]
        assert node["fullyQualifiedName"] == "sales"
        assert node["displayName"] == "销售域"
        assert node["domainType"] == "Aggregate"
        assert node["childrenCount"] == 2
        assert sorted(c["fullyQualifiedName"] for c in node["children"]) == ["sales.ads", "sales.crm"]

    async def test_parent_soft_deleted_falls_back_to_root(self, da_engine):
        await _seed_domain(da_engine, "sales")
        await _seed_domain(da_engine, "crm", parent="sales")
        async with _session(da_engine) as session:
            parent = await domain_service.repository.get_by_fqn(session, "sales")
            await domain_service.repository.soft_delete(session, parent.id)
            await session.commit()
        async with _session(da_engine) as session:
            tree = await domain_service.hierarchy(session)
        assert [node["fullyQualifiedName"] for node in tree] == ["sales.crm"]
        assert tree[0]["childrenCount"] == 0


@pytest.mark.integration
@pytest.mark.asyncio
class TestTenantIsolation:
    async def test_cross_tenant_domain_invisible(self, da_engine):
        table_fqn = await _seed_table(da_engine)
        await _seed_domain(da_engine, "sales")
        async with _session(da_engine) as session:
            await domain_service.bulk_add_assets(
                session, "domain", "sales", [{"type": "table", "fullyQualifiedName": table_fqn}]
            )
            await session.commit()
        TenantContext.set_tenant_id(TENANT_B)
        async with _session(da_engine) as session:
            with pytest.raises(EntityNotFoundError):
                await domain_service.list_assets(session, "domain", "sales")
            with pytest.raises(EntityNotFoundError):
                await domain_service.bulk_add_assets(
                    session,
                    "domain",
                    "sales",
                    [{"type": "table", "fullyQualifiedName": table_fqn}],
                )
        TenantContext.set_tenant_id(TENANT_A)
        assert await _edge_count(da_engine, TENANT_B) == 0


@pytest.mark.integration
@pytest.mark.asyncio
class TestZeroResidue:
    async def test_no_leftover_rows(self, da_engine):
        from sqlalchemy.ext.asyncio import AsyncSession

        async with AsyncSession(da_engine) as session:
            for table in ("entity_relation", "domain_entity", "table_entity"):
                rows = (
                    await session.execute(
                        text(
                            f"SELECT count(*) FROM ontology.{table} "
                            f"WHERE tenant_id LIKE 'itest-da%'"
                        )
                    )
                ).scalar_one()
                assert rows == 0
