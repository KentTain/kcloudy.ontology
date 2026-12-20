"""共享库服务单元测试（双中心差异补齐批 A1）

visible_entry_ids 租户过滤与上限、list_entries sourceTenant 过滤与解析、
import_into 未知条目 404（_get_entry 租户过滤路径）。Fuseki 走注入替身。
"""

import pytest

from ontology.common.exceptions import EntityNotFoundError
from ontology.services.workspace.shared_library_service import (
    ENTRY_KIND,
    OntologySharedLibraryService,
)


class StubFuseki:
    def __init__(self, bindings=None):
        self.queries: list[str] = []
        self.updates: list[str] = []
        self._bindings = bindings if bindings is not None else []

    async def query(self, sparql):
        self.queries.append(sparql)
        return {"results": {"bindings": list(self._bindings)}}

    async def update(self, sparql):
        self.updates.append(sparql)


def _lit(value):
    return {"type": "literal", "value": value}


def _entry_row(entry_id, tenant, triple_count=10):
    return {
        "entryId": _lit(entry_id),
        "sourceTenant": _lit(tenant),
        "sourceApplication": _lit("app-a"),
        "sourceVersion": _lit("v1"),
        "tripleCount": _lit(str(triple_count)),
    }


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
@pytest.mark.asyncio
class TestVisibleEntryIds:
    async def test_filters_by_tenant_and_returns_ids(self):
        stub = StubFuseki([_entry_row("e1", "tenant-a"), _entry_row("e2", "tenant-a")])
        service = OntologySharedLibraryService(stub)
        ids = await service.visible_entry_ids("tenant-a")
        assert ids == ["e1", "e2"]
        sparql = stub.queries[0]
        assert 'om:sourceTenant "tenant-a"' in sparql
        assert f'om:workspaceKind "{ENTRY_KIND}"' in sparql
        assert "LIMIT 100" in sparql

    async def test_limit_passthrough(self):
        stub = StubFuseki([])
        service = OntologySharedLibraryService(stub)
        ids = await service.visible_entry_ids("tenant-a", limit=5)
        assert ids == []
        assert "LIMIT 5" in stub.queries[0]

    async def test_escape_in_tenant_literal(self):
        stub = StubFuseki([])
        service = OntologySharedLibraryService(stub)
        await service.visible_entry_ids('tenant"x')
        assert 'tenant\\"x' in stub.queries[0]


@pytest.mark.unit
@pytest.mark.asyncio
class TestListEntries:
    async def test_parses_source_tenant(self):
        stub = StubFuseki([_entry_row("e1", "tenant-a")])
        service = OntologySharedLibraryService(stub)
        entries = await service.list_entries(tenant_id="tenant-a")
        assert entries[0]["sourceTenant"] == "tenant-a"
        assert 'FILTER(?sourceTenant = "tenant-a")' in stub.queries[0]

    async def test_no_tenant_filter_without_tenant_id(self):
        stub = StubFuseki([])
        service = OntologySharedLibraryService(stub)
        await service.list_entries()
        assert "FILTER(?sourceTenant" not in stub.queries[0]


@pytest.mark.unit
@pytest.mark.asyncio
class TestImportInto:
    async def test_unknown_entry_for_tenant_404(self, tenant):
        stub = StubFuseki([])
        service = OntologySharedLibraryService(stub)
        with pytest.raises(EntityNotFoundError):
            await service.import_into("tenant-a", "app1", "missing-entry")
