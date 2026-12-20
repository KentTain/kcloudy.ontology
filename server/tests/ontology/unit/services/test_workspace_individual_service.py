"""工作区实例（ABox）服务单元测试（双中心批 C1）

SPARQL 构造（GRAPH 限定）、stableId 幂等、businessKey 冲突 409、generate
跳过已存在键、映射与直通行内键双形态、字面量强类型。Fuseki 走注入替身。
"""

import pytest

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.services.workspace.individual_service import (
    OntologyIndividualService,
    stable_individual_id,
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


def _uri(value):
    return {"type": "uri", "value": value}


def _service(bindings=None) -> OntologyIndividualService:
    return OntologyIndividualService(StubFuseki(bindings))


@pytest.fixture
def tenant():
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.asyncio
async def test_stable_id_deterministic_and_distinct():
    assert stable_individual_id("default", "http://x/A", "k1") == stable_individual_id(
        "default", "http://x/A", "k1"
    )
    assert stable_individual_id("default", "http://x/A", "k1") != stable_individual_id(
        "default", "http://x/A", "k2"
    )


@pytest.mark.asyncio
async def test_create_writes_typed_triples(tenant):
    service = _service()
    item = await service.create_individual(
        {
            "class": "om:Customer",
            "businessKey": "C-001",
            "name": "客户一",
            "sourceSystem": "OpenMetadata",
            "properties": {"level": "VIP", "age": 30, "active": True},
        }
    )
    assert item["businessKey"] == "C-001"
    assert item["version"] == 1
    stub = service._fuseki()
    assert len(stub.updates) == 1
    update = stub.updates[0]
    assert 'om:workspaceKind "INDIVIDUAL"' in update
    assert "rdf:type <https://kcloudy.ai/ontology/Customer>" in update
    assert 'om:businessKey "C-001"' in update
    assert 'om:prop.level "VIP"' in update
    assert "om:prop.age 30" in update
    assert "om:prop.active true" in update


@pytest.mark.asyncio
async def test_create_business_key_conflict_409(tenant):
    service = _service(bindings=[{"res": _uri("http://r"), "id": _lit("x")}])
    with pytest.raises(EntityConflictError, match="INDIVIDUAL_EXISTS"):
        await service.create_individual({"class": "om:Customer", "businessKey": "C-001", "name": "n"})


@pytest.mark.asyncio
async def test_create_requires_class(tenant):
    service = _service()
    with pytest.raises(EntityValidationError, match="class"):
        await service.create_individual({"businessKey": "k", "name": "n"})


@pytest.mark.asyncio
async def test_get_aggregates_properties(tenant):
    row = {
        "res": _uri("http://kcloudy/resource/33333333-3333-4333-8333-333333333333"),
        "id": _lit("33333333-3333-4333-8333-333333333333"),
        "name": _lit("客户一"),
        "class": _uri("https://kcloudy.ai/ontology/Customer"),
        "version": _lit(2),
        "businessKey": _lit("C-001"),
        "sourceSystem": _lit("OM"),
        "prop": _uri("https://kcloudy.ai/ontology/prop.level"),
        "value": _lit("VIP"),
    }
    service = _service([row])
    item = await service.get_individual("33333333-3333-4333-8333-333333333333")
    assert item["class"] == "https://kcloudy.ai/ontology/Customer"
    assert item["properties"]["level"] == "VIP"
    assert item["version"] == 2


@pytest.mark.asyncio
async def test_get_missing_404(tenant):
    service = _service([])
    with pytest.raises(EntityNotFoundError):
        await service.get_individual("33333333-3333-4333-8333-333333333333")


@pytest.mark.asyncio
async def test_generate_skips_existing_and_maps_fields(tenant):
    class SequenceStub(StubFuseki):
        def __init__(self):
            super().__init__()
            self.exists_first = True

        async def query(self, sparql):
            self.queries.append(sparql)
            if "om:workspaceId ?id" in sparql and "prop." not in sparql and self.exists_first:
                self.exists_first = False
                return {"results": {"bindings": [{"res": _uri("http://r"), "id": _lit("x")}]}}
            return {"results": {"bindings": []}}

    stub = SequenceStub()
    service = OntologyIndividualService(stub)
    result = await service.generate_individuals(
        {
            "class": "om:Customer",
            "rows": [
                {"customer_id": "C-001", "level": "VIP"},
                {"customer_id": "C-002", "level": "NORMAL"},
            ],
            "businessKeyField": "customer_id",
            "mappings": [{"sourceField": "customer_id", "targetProperty": "code"}],
        }
    )
    # stub 首查命中存在旗标：C-001 跳过、C-002 创建——验证跳过逻辑本身
    assert result["created"] == 1
    assert result["skipped"] == 1
    inserts = [u for u in stub.updates if "INSERT DATA" in u]
    assert len(inserts) >= 1


@pytest.mark.asyncio
async def test_generate_requires_rows(tenant):
    service = _service()
    with pytest.raises(EntityValidationError, match="rows"):
        await service.generate_individuals({"class": "om:Customer", "rows": []})


@pytest.mark.asyncio
async def test_update_version_conflict(tenant):
    row = {
        "res": _uri("http://kcloudy/resource/33333333-3333-4333-8333-333333333333"),
        "id": _lit("33333333-3333-4333-8333-333333333333"),
        "name": _lit("客户一"),
        "class": _uri("https://kcloudy.ai/ontology/Customer"),
        "version": _lit(3),
        "prop": _uri("https://kcloudy.ai/ontology/prop.x"),
        "value": _lit("y"),
    }
    service = _service([row])
    with pytest.raises(EntityConflictError, match="版本冲突"):
        await service.update_individual("33333333-3333-4333-8333-333333333333", {"class": "om:Customer", "expectedVersion": 2})
PROP_URI = "https://kcloudy.ai/ontology/resource/p1"


class DispatchStub(StubFuseki):
    """按查询类型分发：PROPERTY 索引查询回属性行，其余回实例行"""

    def __init__(self, prop_rows=None, other_bindings=None):
        super().__init__(other_bindings)
        self.prop_rows = prop_rows or []

    async def query(self, sparql):
        self.queries.append(sparql)
        rows = self.prop_rows if 'om:workspaceKind "PROPERTY"' in sparql else self._bindings
        return {"results": {"bindings": list(rows)}}


@pytest.mark.unit
@pytest.mark.asyncio
class TestPropertyKeyNormalization:
    async def _prop_index_rows(self):
        return [{"res": _uri(PROP_URI), "name": _lit("level")}]

    async def test_uri_key_maps_to_workspace_property_name(self, tenant):
        stub = DispatchStub(prop_rows=await self._prop_index_rows())
        service = OntologyIndividualService(stub)
        item = await service.create_individual(
            {"class": "om:Customer", "name": "客户一", "properties": {PROP_URI: "VIP"}}
        )
        assert item["properties"] == {"level": "VIP"}
        assert "om:prop.level" in stub.updates[0]
        assert "om:prop.https" not in stub.updates[0]

    async def test_plain_name_key_passthrough(self, tenant):
        stub = DispatchStub(prop_rows=await self._prop_index_rows())
        service = OntologyIndividualService(stub)
        item = await service.create_individual(
            {"class": "om:Customer", "name": "客户一", "properties": {"level": "VIP", "age": 30}}
        )
        assert item["properties"] == {"level": "VIP", "age": 30}

    async def test_unknown_uri_key_rejected(self, tenant):
        service = OntologyIndividualService(DispatchStub())
        with pytest.raises(EntityValidationError, match="未知本体属性"):
            await service.create_individual(
                {"class": "om:Customer", "name": "客户一", "properties": {PROP_URI: "VIP"}}
            )

    async def test_illegal_key_rejected(self, tenant):
        service = OntologyIndividualService(DispatchStub(prop_rows=await self._prop_index_rows()))
        for bad in ("bad key", "http://external.example/x", "a:b", "om:level"):
            with pytest.raises(EntityValidationError, match="属性键不合法"):
                await service.create_individual(
                    {"class": "om:Customer", "name": "客户一", "properties": {bad: "v"}}
                )

    async def test_generate_path_normalizes_mapping_target(self, tenant):
        stub = DispatchStub(prop_rows=await self._prop_index_rows())
        service = OntologyIndividualService(stub)
        result = await service.generate_individuals(
            {
                "class": "om:Customer",
                "businessKeyField": "code",
                "rows": [{"code": "C-1", "vip": "Y"}],
                "mappings": [{"sourceField": "vip", "targetProperty": PROP_URI}],
            }
        )
        assert result["created"] == 1 and result["errors"] == []
        assert "om:prop.level" in stub.updates[0]

    async def test_generate_path_normalizes_inline_keys(self, tenant):
        stub = DispatchStub(prop_rows=await self._prop_index_rows())
        service = OntologyIndividualService(stub)
        result = await service.generate_individuals(
            {"class": "om:Customer", "rows": [{"name": "row-1", PROP_URI: "VIP"}]}
        )
        assert result["created"] == 1
        assert "om:prop.level" in stub.updates[0]
