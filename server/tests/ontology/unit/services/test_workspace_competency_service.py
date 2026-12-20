"""能力问题（CQ）结构化模型单元测试（双中心差异补齐批 E）

问题模型校验边界、blocked/failed/passed 状态机、exact missing/unexpected、
内容指纹、legacy 兼容宽读与 FROM 钉图执行。Fuseki 走注入替身。
"""

import json

import pytest

from ontology.common.exceptions import EntityConflictError, EntityValidationError
from ontology.services.workspace.competency_service import OntologyCompetencyService

QID = "55555555-5555-5555-8555-555555555555"
CLASS_URI = "https://kcloudy.ai/ontology/resource/cls1"
PROP_URI = "https://kcloudy.ai/ontology/resource/prp1"
IND1 = "https://kcloudy.ai/ontology/resource/ind1"
IND2 = "https://kcloudy.ai/ontology/resource/ind2"


def _lit(value):
    return {"type": "literal", "value": str(value)}


def _uri(value):
    return {"type": "uri", "value": value}


class CqStubFuseki:
    """按查询形态分发：ASK / 属性信息 / 实例行 / 计数 / 指纹 / CQ payload"""

    def __init__(self):
        self.queries: list[str] = []
        self.updates: list[str] = []
        self.payloads: list[dict] = []  # {"res","kind","parent","payload"}
        self.ask_result = True
        self.property_rows: list[dict] = []
        self.individual_rows: list[dict] = []
        self.fingerprint_rows: list[dict] = []
        self.triple_count = len(self.fingerprint_rows)

    def _payload_bindings(self):
        return [
            {
                "res": _uri(item["res"]),
                "payload": _lit(json.dumps(item["payload"], ensure_ascii=False)),
            }
            for item in self.payloads
        ]

    async def query(self, sparql):
        self.queries.append(sparql)
        if "ASK WHERE" in sparql:
            return {"boolean": self.ask_result}
        if "SELECT ?name ?propertyType" in sparql:
            return {"results": {"bindings": list(self.property_rows)}}
        if "SELECT ?res ?name ?businessKey ?value" in sparql:
            return {"results": {"bindings": list(self.individual_rows)}}
        if "COUNT(*)" in sparql:
            return {"results": {"bindings": [{"count": _lit(self.triple_count)}]}}
        if "SELECT ?s ?p ?o" in sparql:
            return {"results": {"bindings": list(self.fingerprint_rows)}}
        if "om:cqKind" in sparql:
            return {"results": {"bindings": self._payload_bindings()}}
        return {"results": {"bindings": []}}

    async def update(self, sparql):
        self.updates.append(sparql)


def _individual_row(res, name, value=None, value_type="literal", business_key=None):
    row = {"res": _uri(res), "name": _lit(name)}
    if business_key is not None:
        row["businessKey"] = _lit(business_key)
    if value is not None:
        row["value"] = {"type": value_type, "value": value}
    return row


def _seed_question(stub: CqStubFuseki, payload: dict):
    stub.payloads.append({"res": "record/" + payload["id"], "kind": "QUESTION", "parent": None, "payload": payload})


@pytest.fixture
def tenant():
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.mark.unit
@pytest.mark.asyncio
class TestSaveValidation:
    async def test_filter_without_operator_rejected(self, tenant):
        service = OntologyCompetencyService(CqStubFuseki())
        with pytest.raises(EntityValidationError, match="operator"):
            await service.save_question(
                {"name": "q", "kind": "filter", "classUri": CLASS_URI, "propertyUri": PROP_URI}
            )

    async def test_numeric_operator_requires_numeric_value(self, tenant):
        service = OntologyCompetencyService(CqStubFuseki())
        with pytest.raises(EntityValidationError, match="可解析数字"):
            await service.save_question(
                {
                    "name": "q",
                    "kind": "filter",
                    "classUri": CLASS_URI,
                    "propertyUri": PROP_URI,
                    "operator": "gt",
                    "value": "abc",
                }
            )

    async def test_exact_requires_expected_list(self, tenant):
        service = OntologyCompetencyService(CqStubFuseki())
        with pytest.raises(EntityValidationError, match="expected"):
            await service.save_question(
                {"name": "q", "kind": "list", "classUri": CLASS_URI, "assertion": "exact"}
            )

    async def test_relationship_requires_property_uri(self, tenant):
        service = OntologyCompetencyService(CqStubFuseki())
        with pytest.raises(EntityValidationError, match="propertyUri"):
            await service.save_question({"name": "q", "kind": "relationship", "classUri": CLASS_URI})

    async def test_legacy_requires_sparql(self, tenant):
        service = OntologyCompetencyService(CqStubFuseki())
        with pytest.raises(EntityValidationError, match="sparql"):
            await service.save_question({"name": "q"})

    async def test_structured_save_normalizes_fields(self, tenant):
        stub = CqStubFuseki()
        service = OntologyCompetencyService(stub)
        question = await service.save_question(
            {
                "name": "客户清单",
                "kind": "list",
                "classUri": CLASS_URI,
                "assertion": "nonempty",
                "purpose": "必测",
                "required": True,
            }
        )
        assert question["mode"] == "STRUCTURED"
        assert question["kind"] == "list"
        assert question["required"] is True
        assert question["version"] == 1

    async def test_update_version_conflict(self, tenant):
        stub = CqStubFuseki()
        _seed_question(stub, {"id": QID, "name": "q", "sparql": "SELECT 1", "version": 3})
        service = OntologyCompetencyService(stub)
        with pytest.raises(EntityConflictError):
            await service.save_question({"name": "q", "sparql": "SELECT 1", "expectedVersion": 2}, QID)


@pytest.mark.unit
@pytest.mark.asyncio
class TestLegacyCompat:
    async def test_legacy_read_normalized_to_sparql_mode(self, tenant):
        stub = CqStubFuseki()
        _seed_question(stub, {"id": QID, "name": "q", "sparql": "SELECT 1", "version": 1})
        service = OntologyCompetencyService(stub)
        question = await service.get_question(QID)
        assert question["mode"] == "SPARQL"

    async def test_legacy_run_pins_from_and_records_rowcount(self, tenant):
        stub = CqStubFuseki()
        _seed_question(stub, {"id": QID, "name": "q", "sparql": "SELECT ?x WHERE { ?x ?y ?z }", "version": 1})
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["mode"] == "SPARQL"
        assert run["status"] == "completed"
        assert run["rowCount"] == 0
        exec_query = next(q for q in stub.queries if "FROM <" in q)
        assert f"FROM <http://kcloudy/ontology/tenant-a/default>" in exec_query

    async def test_legacy_run_rejects_from_clause(self, tenant):
        stub = CqStubFuseki()
        _seed_question(
            stub,
            {"id": QID, "name": "q", "sparql": "SELECT ?x FROM <http://x> WHERE { ?x ?y ?z }", "version": 1},
        )
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "error"
        assert "FROM" in run["error"]


@pytest.mark.unit
@pytest.mark.asyncio
class TestStructuredRun:
    async def _seed_list_question(self, stub, assertion="nonempty", **extra):
        payload = {
            "id": QID,
            "name": "客户清单",
            "version": 1,
            "mode": "STRUCTURED",
            "kind": "list",
            "classUri": CLASS_URI,
            "assertion": assertion,
        }
        payload.update(extra)
        _seed_question(stub, payload)
        return payload

    async def test_blocked_when_class_missing(self, tenant):
        stub = CqStubFuseki()
        stub.ask_result = False
        await self._seed_list_question(stub)
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "blocked"
        assert run["passed"] is None
        assert "类不存在" in run["explanation"]

    async def test_blocked_when_property_missing(self, tenant):
        stub = CqStubFuseki()
        await self._seed_list_question(
            stub, kind="filter", propertyUri=PROP_URI, operator="eq", value="VIP"
        )
        stub.property_rows = []
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "blocked"
        assert "属性不存在" in run["explanation"]

    async def test_blocked_when_relationship_property_not_object(self, tenant):
        stub = CqStubFuseki()
        await self._seed_list_question(
            stub, kind="relationship", propertyUri=PROP_URI, assertion="nonempty"
        )
        stub.property_rows = [{"name": _lit("related"), "propertyType": _lit("DATATYPE")}]
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "blocked"
        assert "OBJECT" in run["explanation"]

    async def test_list_nonempty_passes_with_results_and_evidence(self, tenant):
        stub = CqStubFuseki()
        await self._seed_list_question(stub)
        stub.individual_rows = [
            _individual_row(IND1, "客户一", business_key="C-1"),
            _individual_row(IND2, "客户二"),
        ]
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "passed" and run["passed"] is True
        assert run["rowCount"] == 2
        assert {row["uri"] for row in run["results"]} == {IND1, IND2}
        assert run["results"][0]["businessKey"] == "C-1"
        assert run["fingerprint"]

    async def test_filter_operator_and_count_assertion(self, tenant):
        stub = CqStubFuseki()
        await self._seed_list_question(
            stub, kind="filter", propertyUri=PROP_URI, operator="gt", value="10",
            assertion="count", expectedCount=1,
        )
        stub.property_rows = [{"name": _lit("level"), "propertyType": _lit("DATATYPE")}]
        stub.individual_rows = [
            _individual_row(IND1, "客户一", value="99"),
            _individual_row(IND2, "客户二", value="5"),
        ]
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "passed"
        assert run["rowCount"] == 1
        assert run["results"][0]["uri"] == IND1

    async def test_exact_assertion_reports_missing_and_unexpected(self, tenant):
        stub = CqStubFuseki()
        await self._seed_list_question(
            stub, assertion="exact", expected=[IND1, "https://kcloudy.ai/ontology/resource/ind3"]
        )
        stub.individual_rows = [_individual_row(IND1, "客户一"), _individual_row(IND2, "客户二")]
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "failed" and run["passed"] is False
        assert run["missing"] == ["https://kcloudy.ai/ontology/resource/ind3"]
        assert run["unexpected"] == [IND2]

    async def test_relationship_keeps_uri_targets_only(self, tenant):
        stub = CqStubFuseki()
        await self._seed_list_question(
            stub, kind="relationship", propertyUri=PROP_URI, assertion="nonempty"
        )
        stub.property_rows = [{"name": _lit("relatedTo"), "propertyType": _lit("OBJECT")}]
        stub.individual_rows = [
            _individual_row(IND1, "客户一", value="https://kcloudy.ai/ontology/resource/t1", value_type="uri"),
            _individual_row(IND2, "客户二", value="文字面量"),
        ]
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "passed"
        assert run["rowCount"] == 1
        assert run["results"][0]["value"] == "https://kcloudy.ai/ontology/resource/t1"

    async def test_fingerprint_changes_with_content(self, tenant):
        stub = CqStubFuseki()
        service = OntologyCompetencyService(stub)
        stub.fingerprint_rows = [
            {"s": _uri("http://x/1"), "p": _uri("http://p"), "o": _lit("a")},
        ]
        stub.triple_count = 1
        fp1 = await service._content_fingerprint("http://g")
        stub.fingerprint_rows.append({"s": _uri("http://x/2"), "p": _uri("http://p"), "o": _lit("b")})
        stub.triple_count = 2
        fp2 = await service._content_fingerprint("http://g")
        assert fp1 != fp2

    async def test_fingerprint_rejects_over_limit(self, tenant):
        stub = CqStubFuseki()
        stub.triple_count = 50001
        service = OntologyCompetencyService(stub)
        with pytest.raises(EntityValidationError, match="指纹上限"):
            await service._content_fingerprint("http://g")

    async def test_context_lists_kinds_and_fingerprint(self, tenant):
        stub = CqStubFuseki()
        stub.individual_rows = [_individual_row(IND1, "客户一")]
        service = OntologyCompetencyService(stub)
        ctx = await service.context()
        assert ctx["maxResults"] == 100
        assert ctx["fingerprint"]
        assert "classes" in ctx and "properties" in ctx and "individuals" in ctx
    async def test_uri_injection_rejected(self, tenant):
        service = OntologyCompetencyService(CqStubFuseki())
        for bad in ("http://x/> } UNION { GRAPH ?g { ?s ?p ?o } }", "a b", 'q"uote'):
            with pytest.raises(EntityValidationError, match="非法字符"):
                await service.save_question({"name": "q", "kind": "list", "classUri": bad})

    async def test_filter_multi_value_dedupes_by_instance(self, tenant):
        stub = CqStubFuseki()
        _seed_question(stub, {
            "id": QID, "name": "去重", "version": 1, "mode": "STRUCTURED",
            "kind": "filter", "classUri": CLASS_URI, "propertyUri": PROP_URI,
            "operator": "eq", "value": "VIP", "assertion": "count", "expectedCount": 1,
        })
        stub.property_rows = [{"name": _lit("level"), "propertyType": _lit("DATATYPE")}]
        stub.individual_rows = [
            _individual_row(IND1, "客户一", value="VIP"),
            _individual_row(IND1, "客户一", value="VIP"),
        ]
        service = OntologyCompetencyService(stub)
        run = await service.run_question(QID)
        assert run["status"] == "passed" and run["rowCount"] == 1
