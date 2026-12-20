"""工作区 TBox 建模服务单元测试（T14）

SPARQL 构造（GRAPH 限定防 union 默认图跨租户）、聚合、乐观版本、引用三级
解析、escape 防注入、Jena 6.2 缺陷规避（update/delete 拆多次请求）。
Fuseki 走注入替身，不真连。
"""

import types

import pytest

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.model_service import (
    OM_NAMESPACE,
    RESOURCE_BASE,
    OntologyModelService,
    to_reference,
    workspace_graph,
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

    async def put_graph(self, graph_uri, ttl):  # pragma: no cover - 本服务不触达
        raise AssertionError("model service 不应使用 GSP")

    async def delete_graph(self, graph_uri):  # pragma: no cover
        raise AssertionError("model service 不应使用 GSP")

    async def ping(self):  # pragma: no cover
        return True


C1 = "11111111-1111-4111-8111-111111111111"
PR1 = "22222222-2222-4222-8222-222222222222"


def _lit(value):
    return {"type": "literal", "value": value}


def _uri(value):
    return {"type": "uri", "value": value}


def _class_row(res, entity_id, name, label, version, comment=None, ref=None, term=None):
    row = {
        "res": _uri(res),
        "id": _lit(entity_id),
        "name": _lit(name),
        "label": _lit(label),
        "version": _lit(str(version)),
    }
    if comment is not None:
        row["comment"] = _lit(comment)
    if ref is not None:
        row["ref"] = _uri(ref)
    if term is not None:
        row["termJson"] = _lit(term)
    return row


def _property_row(res, entity_id, name, label, version, ptype="DATATYPE", domain=None, range_=None):
    row = {
        "res": _uri(res),
        "id": _lit(entity_id),
        "name": _lit(name),
        "label": _lit(label),
        "version": _lit(str(version)),
        "propertyType": _lit(ptype),
    }
    if domain is not None:
        row["domain"] = _uri(domain)
    if range_ is not None:
        row["range"] = _uri(range_)
    return row


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
class TestHelpers:
    def test_workspace_graph_shape(self):
        assert workspace_graph("t1") == "http://kcloudy/ontology/t1/default"

    def test_to_reference_three_levels(self):
        assert to_reference("http://x/y") == "http://x/y"
        assert to_reference("om:common/glossaryTerm") == f"{OM_NAMESPACE}common/glossaryTerm"
        assert to_reference("abc-id") == RESOURCE_BASE + "abc-id"

    @pytest.mark.asyncio
    async def test_missing_tenant_fails_loud(self):
        service = OntologyModelService(StubFuseki())
        with pytest.raises(TenantContextMissingError):
            await service.list_classes()


@pytest.mark.unit
@pytest.mark.asyncio
class TestClassCrud:
    async def test_create_builds_owl_class_triples(self, tenant):
        stub = StubFuseki()
        service = OntologyModelService(stub)
        item = await service.create_class(
            {"name": "Customer", "label": "客户", "comment": " 主语实体 ", "parentClass": ["p1"]}
        )
        assert item["version"] == 1 and len(item["id"]) == 36
        assert item["comment"] == "主语实体"
        assert len(stub.updates) == 1
        sparql = stub.updates[0]
        assert f"GRAPH <http://kcloudy/ontology/{tenant}/default>" in sparql
        assert "INSERT DATA" in sparql
        assert "rdf:type owl:Class" in sparql
        assert 'om:workspaceKind "CLASS"' in sparql
        assert f'rdfs:subClassOf <{RESOURCE_BASE}p1>' in sparql
        assert "om:version 1" in sparql

    async def test_create_requires_name_and_label(self, tenant):
        service = OntologyModelService(StubFuseki())
        with pytest.raises(EntityValidationError):
            await service.create_class({"name": " ", "label": "x"})
        with pytest.raises(EntityValidationError):
            await service.create_class({"name": "x"})

    async def test_create_escapes_sparql_injection(self, tenant):
        stub = StubFuseki()
        service = OntologyModelService(stub)
        await service.create_class({"name": 'a"b\\c', "label": "l"})
        assert 'a\\"b\\\\c' in stub.updates[0]
        assert 'a"b\\c"' not in stub.updates[0]

    async def test_list_graph_scoped_and_aggregated(self, tenant):
        res = RESOURCE_BASE + "c1"
        stub = StubFuseki(
            [
                _class_row(res, C1, "Customer", "客户", 2),
                _class_row(res, C1, "Customer", "客户", 2, ref=RESOURCE_BASE + "p1"),
                _class_row(res, C1, "Customer", "客户", 2, ref=RESOURCE_BASE + "p2"),
                _class_row(RESOURCE_BASE + "c2", "c2", "Order", "订单", 1, comment="单据"),
            ]
        )
        service = OntologyModelService(stub)
        items = await service.list_classes("客")
        assert "FILTER(CONTAINS(STR(?label), \"客\"))" in stub.queries[0]
        assert len(items) == 2
        first = next(i for i in items if i["id"] == C1)
        assert first["parentClass"] == ["p1", "p2"]
        assert first["version"] == 2
        second = next(i for i in items if i["id"] == "c2")
        assert second["comment"] == "单据" and second["parentClass"] == []

    async def test_get_by_id_filters_and_validates(self, tenant):
        res = RESOURCE_BASE + C1
        stub = StubFuseki([_class_row(res, C1, "C", "类", 1)])
        service = OntologyModelService(stub)
        item = await service.get_class(C1)
        assert item["id"] == C1
        assert f'FILTER(?id = "{C1}")' in stub.queries[0]
        with pytest.raises(EntityValidationError):
            await service.get_class("not-a-uuid; DROP")
        empty = StubFuseki()
        with pytest.raises(EntityNotFoundError):
            await OntologyModelService(empty).get_class(C1)

    async def test_update_bumps_version_and_splits_requests(self, tenant):
        res = RESOURCE_BASE + C1
        stub = StubFuseki([_class_row(res, C1, "Customer", "客户", 3)])
        service = OntologyModelService(stub)
        item = await service.update_class(
            C1, {"name": "Customer", "label": "客户新", "expectedVersion": 3, "parentClass": []}
        )
        assert item["version"] == 4
        assert len(stub.updates) == 3
        assert "DELETE WHERE" in stub.updates[0] and f"<{res}>" in stub.updates[0]
        assert "?s ?p" in stub.updates[1] and f"<{res}>" in stub.updates[1]
        assert "INSERT DATA" in stub.updates[2] and "om:version 4" in stub.updates[2]

    async def test_update_version_conflict(self, tenant):
        stub = StubFuseki([_class_row(RESOURCE_BASE + C1, C1, "C", "类", 3)])
        service = OntologyModelService(stub)
        with pytest.raises(EntityConflictError):
            await service.update_class(
                C1, {"name": "C", "label": "类", "expectedVersion": 2, "parentClass": []}
            )

    async def test_delete_removes_subject_and_object_sides(self, tenant):
        res = RESOURCE_BASE + C1
        stub = StubFuseki([_class_row(res, C1, "C", "类", 1)])
        service = OntologyModelService(stub)
        await service.delete_class(C1)
        assert len(stub.updates) == 2
        assert f"DELETE WHERE {{ GRAPH <http://kcloudy/ontology/{tenant}/default> {{ <{res}> ?p ?o" in stub.updates[0].replace("\n", " ")
        assert f"?s ?p <{res}>" in stub.updates[1]

    async def test_reference_forms_accepted_on_parent(self, tenant):
        stub = StubFuseki()
        service = OntologyModelService(stub)
        await service.create_class(
            {
                "name": "C",
                "label": "类",
                "parentClass": ["http://ext/p", "om:ns/x", "raw-id"],
            }
        )
        sparql = stub.updates[0]
        assert "rdfs:subClassOf <http://ext/p>" in sparql
        assert f"rdfs:subClassOf <{OM_NAMESPACE}ns/x>" in sparql
        assert f"rdfs:subClassOf <{RESOURCE_BASE}raw-id>" in sparql


@pytest.mark.unit
@pytest.mark.asyncio
class TestPropertyCrud:
    async def test_create_datatype_vs_object(self, tenant):
        stub = StubFuseki()
        service = OntologyModelService(stub)
        await service.create_property(
            {
                "name": "totalAmount",
                "label": "总金额",
                "propertyType": "DATATYPE",
                "domain": ["order"],
                "range": ["http://www.w3.org/2001/XMLSchema#decimal"],
            }
        )
        sparql = stub.updates[0]
        assert "rdf:type owl:DatatypeProperty" in sparql
        assert 'om:propertyType "DATATYPE"' in sparql
        assert f"rdfs:domain <{RESOURCE_BASE}order>" in sparql
        assert "rdfs:range <http://www.w3.org/2001/XMLSchema#decimal>" in sparql

        await service.create_property(
            {"name": "ownedBy", "label": "归属", "propertyType": "OBJECT", "domain": [], "range": []}
        )
        assert "rdf:type owl:ObjectProperty" in stub.updates[1]

    async def test_create_rejects_unknown_property_type(self, tenant):
        service = OntologyModelService(StubFuseki())
        with pytest.raises(EntityValidationError):
            await service.create_property(
                {"name": "x", "label": "y", "propertyType": "WEIRD"}
            )

    async def test_list_aggregates_domain_range(self, tenant):
        res = RESOURCE_BASE + "pr1"
        stub = StubFuseki(
            [
                _property_row(res, PR1, "total", "总额", 1, "DATATYPE",
                              domain=RESOURCE_BASE + "o1", range_="http://www.w3.org/2001/XMLSchema#decimal"),
                _property_row(res, PR1, "total", "总额", 1, "DATATYPE",
                              domain=RESOURCE_BASE + "o2", range_="http://www.w3.org/2001/XMLSchema#decimal"),
            ]
        )
        items = await OntologyModelService(stub).list_properties()
        assert len(items) == 1
        assert items[0]["domain"] == ["o1", "o2"]
        assert items[0]["range"] == ["http://www.w3.org/2001/XMLSchema#decimal"]

    async def test_update_property_flow(self, tenant):
        res = RESOURCE_BASE + PR1
        stub = StubFuseki([_property_row(res, PR1, "total", "总额", 2, "DATATYPE")])
        service = OntologyModelService(stub)
        item = await service.update_property(
            PR1,
            {
                "name": "total",
                "label": "总额改",
                "propertyType": "OBJECT",
                "domain": [],
                "range": [],
                "expectedVersion": 2,
            },
        )
        assert item["version"] == 3
        assert len(stub.updates) == 3
        assert "rdf:type owl:ObjectProperty" in stub.updates[2]

    async def test_delete_property_requires_existing(self, tenant):
        stub = StubFuseki()
        with pytest.raises(EntityNotFoundError):
            await OntologyModelService(stub).delete_property(PR1)
        assert stub.updates == []
class StubTermDirectory:
    """glossary_term_service 替身：按 id 返回术语实体（SimpleNamespace）"""

    def __init__(self, terms):
        self.terms = {t.id: t for t in terms}

    async def get_by_ids(self, session, ids):
        return [self.terms[i] for i in ids if i in self.terms]


def _term(entity_id, fqn, name, version=3):
    return types.SimpleNamespace(
        id=entity_id, fully_qualified_name=fqn, name=name, version=version
    )


@pytest.fixture
def term_directory(monkeypatch):
    import ontology.services.glossary.glossary_service as glossary_module

    directory = StubTermDirectory([_term("t1", "Glossary.客户", "客户"), _term("t2", "Glossary.订单", "订单")])
    monkeypatch.setattr(glossary_module, "glossary_term_service", directory)
    return directory


@pytest.mark.unit
@pytest.mark.asyncio
class TestGlossaryBinding:
    async def test_create_binds_terms_with_server_snapshot(self, tenant, term_directory):
        stub = StubFuseki()
        service = OntologyModelService(stub)
        item = await service.create_class(
            {
                "name": "Customer",
                "label": "客户",
                "glossaryTerms": [{"id": "t1", "fqn": "伪造", "name": "伪造"}],
            },
            session=object(),
        )
        assert item["glossaryTerms"] == [
            {"id": "t1", "fqn": "Glossary.客户", "name": "客户", "version": 3}
        ]
        sparql = stub.updates[0]
        assert 'om:sourceGlossaryTerm "{\\"id\\":\\"t1\\",\\"fqn\\":\\"Glossary.客户\\",\\"name\\":\\"客户\\",\\"version\\":3}"' in sparql
        assert f"om:businessTerm <{OM_NAMESPACE}business-term/t1>" in sparql

    async def test_update_keeps_binding_when_field_absent(self, tenant, term_directory):
        res = RESOURCE_BASE + C1
        stub = StubFuseki(
            [_class_row(res, C1, "Customer", "客户", 3, term='{"id":"t1","fqn":"Glossary.客户","name":"客户","version":3}')]
        )
        service = OntologyModelService(stub)
        item = await service.update_class(
            C1, {"name": "Customer", "label": "客户新", "expectedVersion": 3, "parentClass": []}
        )
        assert item["glossaryTerms"][0]["id"] == "t1"
        assert "om:sourceGlossaryTerm" in stub.updates[2]

    async def test_update_unbinds_with_explicit_empty_list(self, tenant, term_directory):
        res = RESOURCE_BASE + C1
        stub = StubFuseki(
            [_class_row(res, C1, "Customer", "客户", 3, term='{"id":"t1","fqn":"G","name":"客户","version":3}')]
        )
        service = OntologyModelService(stub)
        item = await service.update_class(
            C1,
            {"name": "Customer", "label": "客户新", "expectedVersion": 3, "parentClass": [], "glossaryTerms": []},
        )
        assert item["glossaryTerms"] == []
        assert "om:sourceGlossaryTerm" not in stub.updates[2]

    async def test_refresh_without_ids_rejected(self, tenant, term_directory):
        service = OntologyModelService(StubFuseki())
        with pytest.raises(EntityValidationError):
            await service.create_class(
                {"name": "C", "label": "类", "refreshGlossaryTerms": True}
            )

    async def test_missing_term_id_rejected(self, tenant, term_directory):
        service = OntologyModelService(StubFuseki())
        with pytest.raises(EntityNotFoundError):
            await service.create_class(
                {"name": "C", "label": "类", "glossaryTerms": [{"id": "ghost"}]}, session=object()
            )

    async def test_binding_without_session_rejected(self, tenant):
        service = OntologyModelService(StubFuseki())
        with pytest.raises(EntityValidationError):
            await service.create_class({"name": "C", "label": "类", "glossaryTerms": [{"id": "t1"}]})

    async def test_refresh_rejects_untreated_ids(self, tenant, term_directory):
        """refresh 只按 id 重取快照：服务端无此术语即 400"""
        service = OntologyModelService(StubFuseki())
        with pytest.raises(EntityNotFoundError):
            await service.create_class(
                {"name": "C", "label": "类", "refreshGlossaryTerms": True, "glossaryTerms": [{"id": "ghost"}]},
                session=object(),
            )

    async def test_read_back_parses_term_json_tolerantly(self, tenant):
        res = RESOURCE_BASE + C1
        stub = StubFuseki(
            [
                _class_row(res, C1, "Customer", "客户", 2, term='{"id":"t1","fqn":"Glossary.客户","name":"客户","version":3}'),
                _class_row(res, C1, "Customer", "客户", 2, term='not-json{'),
            ]
        )
        service = OntologyModelService(stub)
        items = await service.list_classes()
        first = next(i for i in items if i["id"] == C1)
        assert first["glossaryTerms"] == [
            {"id": "t1", "fqn": "Glossary.客户", "name": "客户", "version": 3}
        ]

    async def test_read_back_without_terms_defaults_empty(self, tenant):
        stub = StubFuseki([_class_row(RESOURCE_BASE + C1, C1, "C", "类", 1)])
        service = OntologyModelService(stub)
        items = await service.list_classes()
        assert items[0]["glossaryTerms"] == []
