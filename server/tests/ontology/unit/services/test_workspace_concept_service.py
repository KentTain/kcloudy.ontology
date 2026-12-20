"""工作区 SKOS 概念服务单元测试（T17）

体系/概念三元组构造（skos:ConceptScheme/Concept + om:workspaceKind）、
状态白名单、乐观版本、更新保 om:glossaryFqn、体系删除有概念挂靠拒绝、
更新/删除仅主语向、术语导入确定性 id（md5 uuid3）+ 幂等替换（DELETE/INSERT
拆两次 update）+ broader 仅同批父 + 溯源注解。Fuseki 走注入替身，不真连。
"""

import pytest

from ontology.common.exceptions import EntityConflictError, EntityNotFoundError, EntityValidationError
from ontology.services.workspace.concept_service import (
    OntologyConceptSchemeService,
    OntologyConceptService,
    _deterministic_uuid,
)
from ontology.services.workspace.model_service import RESOURCE_BASE

GRAPH = "http://kcloudy/ontology/tenant-a/default"
SCHEME_ID = "11111111-1111-4111-8111-111111111111"
CONCEPT_ID = "22222222-2222-4222-8222-222222222222"


class StubFuseki:
    def __init__(self, bindings=None, count=0, prop_bindings=None):
        self.queries: list[str] = []
        self.updates: list[str] = []
        self._bindings = bindings if bindings is not None else []
        self._count = count
        self._prop_bindings = prop_bindings if prop_bindings is not None else []

    async def query(self, sparql):
        self.queries.append(sparql)
        if "COUNT(DISTINCT" in sparql:
            return {"results": {"bindings": [{"count": _lit(str(self._count))}]}}
        if "?predicate ?value" in sparql:
            return {"results": {"bindings": list(self._prop_bindings)}}
        return {"results": {"bindings": list(self._bindings)}}

    async def update(self, sparql):
        self.updates.append(sparql)


def _lit(value):
    return {"type": "literal", "value": value}


def _uri(value):
    return {"type": "uri", "value": value}


def _scheme_row(scheme_id=SCHEME_ID, label="客户域", version=3, glossary_fqn=None):
    row = {
        "res": _uri(f"{RESOURCE_BASE}{scheme_id}"),
        "id": _lit(scheme_id),
        "label": _lit(label),
        "status": _lit("PUBLISHED"),
        "version": _lit(str(version)),
        "updatedAt": _lit("2026-10-14T00:00:00+00:00"),
        "definition": _lit("客户相关概念"),
    }
    if glossary_fqn is not None:
        row["glossaryFqn"] = _lit(glossary_fqn)
    return row


def _concept_base_row(concept_id=CONCEPT_ID, label="客户", version=2):
    return {
        "res": _uri(f"{RESOURCE_BASE}{concept_id}"),
        "id": _lit(concept_id),
        "label": _lit(label),
        "status": _lit("DRAFT"),
        "version": _lit(str(version)),
        "updatedAt": _lit("2026-10-14T00:00:00+00:00"),
    }


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
@pytest.mark.asyncio
class TestConceptSchemeService:
    async def test_list_normalizes_rows_and_supports_search(self, tenant):
        stub = StubFuseki(bindings=[_scheme_row()])
        service = OntologyConceptSchemeService(stub)
        items = await service.list_schemes(search="客户")
        assert items == [
            {
                "id": SCHEME_ID,
                "uri": f"{RESOURCE_BASE}{SCHEME_ID}",
                "prefLabel": "客户域",
                "status": "PUBLISHED",
                "version": 3,
                "updatedAt": "2026-10-14T00:00:00+00:00",
                "description": "客户相关概念",
                "glossaryFqn": None,
            }
        ]
        assert 'LCASE("客户")' in stub.queries[0]
        assert "ORDER BY ?label" in stub.queries[0]

    async def test_create_inserts_scheme_triples(self, tenant):
        stub = StubFuseki()
        service = OntologyConceptSchemeService(stub)
        item = await service.create_scheme(
            {"prefLabel": "  客户域  ", "description": "说明", "status": "PUBLISHED"}
        )
        assert item["version"] == 1
        assert item["status"] == "PUBLISHED"
        assert item["glossaryFqn"] is None
        assert len(stub.updates) == 1
        body = stub.updates[0]
        assert f"GRAPH <{GRAPH}>" in body
        assert "INSERT DATA" in body
        assert "skos:ConceptScheme" in body
        assert 'om:workspaceKind "CONCEPT_SCHEME"' in body
        assert 'skos:prefLabel "客户域"' in body
        assert 'skos:definition "说明"' in body
        assert 'om:status "PUBLISHED"' in body
        assert '^^xsd:dateTime' in body

    async def test_create_rejects_bad_status(self):
        with pytest.raises(EntityValidationError, match="DRAFT"):
            await OntologyConceptSchemeService(StubFuseki()).create_scheme(
                {"prefLabel": "x", "status": "LIVE"}
            )

    async def test_get_not_found(self, tenant):
        with pytest.raises(EntityNotFoundError):
            await OntologyConceptSchemeService(StubFuseki()).get_scheme(SCHEME_ID)

    async def test_update_preserves_glossary_fqn_and_splits_updates(self, tenant):
        stub = StubFuseki(bindings=[_scheme_row(version=3, glossary_fqn="hr.Glossary")])
        service = OntologyConceptSchemeService(stub)
        item = await service.update_scheme(
            SCHEME_ID, {"prefLabel": "改名", "description": None, "status": "DRAFT", "expectedVersion": 3}
        )
        assert item["version"] == 4
        assert item["glossaryFqn"] == "hr.Glossary"
        # Jena 6.2：主体替换拆 DELETE + INSERT 两次请求
        assert len(stub.updates) == 2
        assert stub.updates[0].startswith("PREFIX") and "DELETE WHERE" in stub.updates[0]
        assert f"<{RESOURCE_BASE}{SCHEME_ID}> ?p ?o" in stub.updates[0]
        assert "INSERT DATA" in stub.updates[1]
        assert 'om:glossaryFqn "hr.Glossary"' in stub.updates[1]

    async def test_update_version_conflict(self, tenant):
        stub = StubFuseki(bindings=[_scheme_row(version=3)])
        with pytest.raises(EntityConflictError, match="v3"):
            await OntologyConceptSchemeService(stub).update_scheme(
                SCHEME_ID, {"prefLabel": "x", "expectedVersion": 2}
            )

    async def test_delete_blocked_when_concepts_attached(self, tenant):
        stub = StubFuseki(bindings=[_scheme_row()], count=2)
        with pytest.raises(EntityValidationError, match="2 个概念"):
            await OntologyConceptSchemeService(stub).delete_scheme(SCHEME_ID)
        assert stub.updates == []

    async def test_delete_removes_subject_only(self, tenant):
        stub = StubFuseki(bindings=[_scheme_row()], count=0)
        await OntologyConceptSchemeService(stub).delete_scheme(SCHEME_ID)
        assert len(stub.updates) == 1
        assert "DELETE WHERE" in stub.updates[0]
        assert f"GRAPH <{GRAPH}> {{ <{RESOURCE_BASE}{SCHEME_ID}> ?p ?o }}" in stub.updates[0]


@pytest.mark.unit
@pytest.mark.asyncio
class TestConceptService:
    def _service_with_concept(self, prop_bindings=None):
        stub = StubFuseki(
            bindings=[_concept_base_row()],
            prop_bindings=prop_bindings
            if prop_bindings is not None
            else [
                {
                    "res": _uri(f"{RESOURCE_BASE}{CONCEPT_ID}"),
                    "predicate": _uri("http://www.w3.org/2004/02/skos/core#altLabel"),
                    "value": _lit("客户甲"),
                },
                {
                    "res": _uri(f"{RESOURCE_BASE}{CONCEPT_ID}"),
                    "predicate": _uri("http://www.w3.org/2004/02/skos/core#altLabel"),
                    "value": _lit("Customer"),
                },
                {
                    "res": _uri(f"{RESOURCE_BASE}{CONCEPT_ID}"),
                    "predicate": _uri("http://www.w3.org/2004/02/skos/core#definition"),
                    "value": _lit("购买方"),
                },
                {
                    "res": _uri(f"{RESOURCE_BASE}{CONCEPT_ID}"),
                    "predicate": _uri("http://www.w3.org/2004/02/skos/core#broader"),
                    "value": _uri(f"{RESOURCE_BASE}party"),
                },
                {
                    "res": _uri(f"{RESOURCE_BASE}{CONCEPT_ID}"),
                    "predicate": _uri("http://www.w3.org/2004/02/skos/core#inScheme"),
                    "value": _uri(f"{RESOURCE_BASE}{SCHEME_ID}"),
                },
            ],
        )
        return OntologyConceptService(stub), stub

    async def test_get_aggregates_multi_value_properties(self, tenant):
        service, _ = self._service_with_concept()
        item = await service.get_concept(CONCEPT_ID)
        assert item["id"] == CONCEPT_ID
        assert item["prefLabel"] == "客户"
        assert item["altLabel"] == ["客户甲", "Customer"]
        assert item["definition"] == ["购买方"]
        # 引用出站剥 RESOURCE_BASE 前缀（同 T14 parentClass 形态）
        assert item["broader"] == ["party"]
        assert item["scheme"] == SCHEME_ID

    async def test_list_shape_matches_get(self, tenant):
        """列表出站与单条同形（altLabel 等键齐全）——缺键时前端面板 .length 崩溃"""
        service, stub = self._service_with_concept()
        items = await service.list_concepts()
        assert len(items) == 1
        assert items[0]["altLabel"] == ["客户甲", "Customer"]
        assert items[0]["definition"] == ["购买方"]
        assert items[0]["broader"] == ["party"]
        assert items[0]["scheme"] == SCHEME_ID
        # 批量属性查询单次下发（非逐概念 N+1）
        assert len(stub.queries) == 2
        assert "FILTER(?res IN (" in stub.queries[1]

    async def test_list_empty_concepts_no_property_query(self, tenant):
        service, stub = self._service_with_concept(prop_bindings=[])
        stub._bindings = []
        items = await service.list_concepts()
        assert items == []
        assert len(stub.queries) == 1

    async def test_get_not_found(self, tenant):
        with pytest.raises(EntityNotFoundError):
            await OntologyConceptService(StubFuseki()).get_concept(CONCEPT_ID)

    async def test_create_writes_concept_triples_with_references(self, tenant):
        stub = StubFuseki()
        service = OntologyConceptService(stub)
        item = await service.create_concept(
            {
                "prefLabel": "客户",
                "altLabel": ["Customer", " "],
                "definition": ["购买方"],
                "scheme": SCHEME_ID,
                "broader": ["party"],
                "narrower": [],
                "status": "DRAFT",
            }
        )
        assert item["version"] == 1
        assert len(stub.updates) == 1
        body = stub.updates[0]
        assert "skos:Concept" in body
        assert 'om:workspaceKind "CONCEPT"' in body
        assert 'skos:altLabel "Customer"' in body
        assert 'skos:definition "购买方"' in body
        # scheme/broader 引用解析：裸 id → RESOURCE_BASE 拼接（to_reference 三级）
        assert f"skos:inScheme <{RESOURCE_BASE}{SCHEME_ID}>" in body
        assert f"skos:broader <{RESOURCE_BASE}party>" in body
        # 空白 altLabel 被剔除，只写一条
        assert body.count("skos:altLabel") == 1

    async def test_update_bumps_version_and_replaces_subject(self, tenant):
        service, stub = self._service_with_concept()
        item = await service.update_concept(
            CONCEPT_ID,
            {
                "prefLabel": "改名",
                "altLabel": [],
                "definition": [],
                "status": "PUBLISHED",
                "expectedVersion": 2,
            },
        )
        assert item["version"] == 3
        assert len(stub.updates) == 2
        assert "DELETE WHERE" in stub.updates[0]
        assert "INSERT DATA" in stub.updates[1]
        assert 'om:status "PUBLISHED"' in stub.updates[1]

    async def test_delete_subject_only(self, tenant):
        service, stub = self._service_with_concept()
        await service.delete_concept(CONCEPT_ID)
        assert len(stub.updates) == 1
        assert f"<{RESOURCE_BASE}{CONCEPT_ID}> ?p ?o" in stub.updates[0]


@pytest.mark.unit
@pytest.mark.asyncio
class TestGlossaryImport:
    def _import_data(self):
        return {
            "glossary": {"displayName": "人力资源术语", "name": "hr.Glossary"},
            "terms": [
                {
                    "fqn": "hr.Glossary.Employee",
                    "name": "Employee",
                    "displayName": "员工",
                    "description": "在职人员",
                    "synonyms": ["Staff", "职员"],
                },
                {
                    "fqn": "hr.Glossary.Employee.Salary",
                    "name": "Salary",
                    "displayName": "薪资",
                    "parentFqn": "hr.Glossary.Employee",
                },
                {
                    "fqn": "hr.Glossary.Orphan",
                    "name": "Orphan",
                    "displayName": "孤儿",
                    "parentFqn": "hr.Glossary.Missing",
                },
            ],
        }

    async def test_import_deterministic_ids_and_idempotent_replace(self, tenant):
        stub = StubFuseki()
        result = await OntologyConceptService(stub).import_from_glossary(self._import_data())
        assert result["glossary"] == "人力资源术语"
        assert result["imported"] == 3

        scheme_id = _deterministic_uuid("glossary-scheme:tenant-a:hr.Glossary")
        assert result["schemeId"] == scheme_id
        salary_id = _deterministic_uuid("glossary-term:tenant-a:hr.Glossary.Employee.Salary")

        # 体系 + 3 概念，每资源 DELETE→INSERT 两次 update（幂等替换）
        assert len(stub.updates) == 8
        for index in range(0, 8, 2):
            assert "DELETE WHERE" in stub.updates[index]
            assert "INSERT DATA" in stub.updates[index + 1]
        scheme_insert = stub.updates[1]
        assert "skos:ConceptScheme" in scheme_insert
        assert 'skos:prefLabel "人力资源术语"' in scheme_insert
        assert 'om:glossaryFqn "hr.Glossary"' in scheme_insert
        assert 'om:status "PUBLISHED"' in scheme_insert

        salary_insert = stub.updates[5]
        assert f"om:workspaceId \"{salary_id}\"" in salary_insert
        # 溯源注解：om:glossaryTermFqn + om:sourceSystem
        assert 'om:glossaryTermFqn "hr.Glossary.Employee.Salary"' in salary_insert
        assert 'om:sourceSystem "OpenMetadata"' in salary_insert
        # 同批父术语 → skos:broader；不在批内 → 无 broader
        employee_id = _deterministic_uuid("glossary-term:tenant-a:hr.Glossary.Employee")
        assert f"skos:broader <{RESOURCE_BASE}{employee_id}>" in salary_insert
        orphan_insert = stub.updates[7]
        assert "skos:broader" not in orphan_insert
        # 同义词 → altLabel，描述 → definition
        assert 'skos:altLabel "Staff"' in stub.updates[3]
        assert 'skos:definition "在职人员"' in stub.updates[3]

    async def test_import_reimport_same_ids_overwrites(self, tenant):
        stub = StubFuseki()
        first = await OntologyConceptService(stub).import_from_glossary(self._import_data())
        second = await OntologyConceptService(stub).import_from_glossary(self._import_data())
        assert first["schemeId"] == second["schemeId"]
        assert first["imported"] == second["imported"] == 3

    async def test_import_rejects_empty_terms(self, tenant):
        with pytest.raises(EntityValidationError, match="terms"):
            await OntologyConceptService(StubFuseki()).import_from_glossary({"terms": []})

    async def test_import_label_fallback_chain(self, tenant):
        stub = StubFuseki()
        result = await OntologyConceptService(stub).import_from_glossary(
            {"glossaryName": "兜底名", "terms": [{"name": "T1"}]}
        )
        assert result["glossary"] == "兜底名"
        # glossaryFqn 缺省回落 label；displayName 缺省回落 name → fqn
        assert 'skos:prefLabel "兜底名"' in stub.updates[1]
        assert 'skos:prefLabel "T1"' in stub.updates[3]
