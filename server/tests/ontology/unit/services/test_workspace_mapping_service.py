"""工作区映射与推荐服务单元测试（T18）

映射三元组构造（om:FieldMapping + om:workspaceKind "MAPPING"）、状态白名单、
裸 id canonical 化、同字段冲突检测（REJECTED 放行）、乐观版本（更新仅主语向
拆两次 update）、suggest 确定性评分（文本三档 + 四信号 + Top5 + persisted
false）+ CJK bigram + 血缘 best-effort 异常空集。Fuseki 走注入替身，不真连。
"""

import pytest

import ontology.services.lineage.lineage_service as lineage_module
import ontology.services.workspace.model_service as model_module
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TenantContextMissingError,
)
from ontology.services.workspace.mapping_service import OntologyMappingService, _tokens
from ontology.services.workspace.model_service import RESOURCE_BASE

GRAPH = "http://kcloudy/ontology/tenant-a/default"
PROP_URI = RESOURCE_BASE + "p1"
PROP_URI2 = RESOURCE_BASE + "p2"
# _validate_id 要求 36 位 UUID 形态
MAP_ID = "11111111-1111-4111-8111-111111111111"

PROPERTIES = [
    {"id": "p1", "uri": PROP_URI, "name": "total_amount", "label": "总金额"},
    {"id": "p2", "uri": PROP_URI2, "name": "order_id", "label": "订单标识"},
]


class StubFuseki:
    def __init__(self, mapping_rows=None, sample_rows=None, concept_rows=None):
        self.queries: list[str] = []
        self.updates: list[str] = []
        self._mapping_rows = mapping_rows if mapping_rows is not None else []
        self._sample_rows = sample_rows if sample_rows is not None else []
        self._concept_rows = concept_rows if concept_rows is not None else []

    async def query(self, sparql: str):
        self.queries.append(sparql)
        if "SELECT DISTINCT ?p" in sparql:
            rows = self._sample_rows
        elif "skos:prefLabel" in sparql:
            rows = self._concept_rows
        else:
            rows = self._mapping_rows
        return {"results": {"bindings": list(rows)}}

    async def update(self, sparql: str):
        self.updates.append(sparql)


def _lit(value):
    return {"type": "literal", "value": value}


def _uri(value):
    return {"type": "uri", "value": value}


def _mapping_row(
    mapping_id=MAP_ID,
    field="pg.shop.orders.total",
    prop_uri=PROP_URI,
    status="DRAFT",
    version=2,
    confidence=None,
):
    row = {
        "res": _uri(RESOURCE_BASE + mapping_id),
        "id": _lit(mapping_id),
        "field": _lit(field),
        "property": _uri(prop_uri),
        "status": _lit(status),
        "version": _lit(str(version)),
        "updatedAt": _lit("2026-10-14T00:00:00+00:00"),
    }
    if confidence is not None:
        row["confidence"] = _lit(str(confidence))
    return row


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


@pytest.fixture
def property_pool(monkeypatch):
    async def fake_list_properties():
        return PROPERTIES

    monkeypatch.setattr(model_module.ontology_model_service, "list_properties", fake_list_properties)


@pytest.fixture
def lineage_stub(monkeypatch):
    async def fake_get_lineage(session, **kwargs):
        return {"edges": []}

    monkeypatch.setattr(lineage_module.lineage_service, "get_lineage", fake_get_lineage)


def make_service(stub: StubFuseki) -> OntologyMappingService:
    return OntologyMappingService(stub)


@pytest.mark.unit
@pytest.mark.asyncio
class TestMappingCrud:
    async def test_create_inserts_mapping_triples(self, tenant, property_pool):
        stub = StubFuseki(mapping_rows=[_mapping_row()])
        service = make_service(stub)
        item = await service.create_mapping(
            {
                "sourceField": "pg.shop.orders.total",
                "targetProperty": "p1",
                "status": "REVIEW",
                "sourceType": "NUMERIC",
                "confidence": 0.9,
            }
        )
        assert len(stub.updates) == 1
        body = stub.updates[0]
        assert f"GRAPH <{GRAPH}>" in body
        assert "rdf:type om:FieldMapping" in body
        assert 'om:workspaceKind "MAPPING"' in body
        assert 'om:sourceField "pg.shop.orders.total"' in body
        assert f"om:targetProperty <{PROP_URI}>" in body
        assert 'om:status "REVIEW"' in body
        assert "om:version 1" in body
        assert 'om:sourceType "NUMERIC"' in body
        assert 'om:confidence "0.9"' in body
        assert 'om:updatedAt "' in body
        # 回读走 stub 行：targetPropertyId 出站剥 RESOURCE_BASE 回 id
        assert item["targetProperty"] == PROP_URI
        assert item["targetPropertyId"] == "p1"
        assert item["version"] == 2

    async def test_create_rejects_invalid_status(self, tenant, property_pool):
        service = make_service(StubFuseki())
        with pytest.raises(EntityValidationError, match="status 须为"):
            await service.create_mapping(
                {"sourceField": "f", "targetProperty": "p1", "status": "CLOSED"}
            )

    async def test_create_rejects_unknown_property(self, tenant, property_pool):
        service = make_service(StubFuseki())
        with pytest.raises(EntityValidationError, match="未知本体属性"):
            await service.create_mapping({"sourceField": "f", "targetProperty": "ghost"})

    async def test_create_conflict_on_same_field_different_target(self, tenant, property_pool):
        stub = StubFuseki(
            mapping_rows=[_mapping_row(field="f1", prop_uri=PROP_URI, status="DRAFT")]
        )
        service = make_service(stub)
        with pytest.raises(EntityValidationError, match="MAPPING_CONFLICT"):
            await service.create_mapping({"sourceField": "f1", "targetProperty": "p2"})

    async def test_create_same_target_no_conflict(self, tenant, property_pool):
        stub = StubFuseki(
            mapping_rows=[_mapping_row(field="f1", prop_uri=PROP_URI, status="DRAFT")]
        )
        service = make_service(stub)
        await service.create_mapping({"sourceField": "f1", "targetProperty": "p1"})
        assert len(stub.updates) == 1

    async def test_create_rejected_mapping_not_blocking(self, tenant, property_pool):
        stub = StubFuseki(
            mapping_rows=[_mapping_row(field="f1", prop_uri=PROP_URI, status="REJECTED")]
        )
        service = make_service(stub)
        await service.create_mapping({"sourceField": "f1", "targetProperty": "p2"})
        assert len(stub.updates) == 1

    async def test_update_version_conflict(self, tenant, property_pool):
        service = make_service(StubFuseki(mapping_rows=[_mapping_row(version=2)]))
        with pytest.raises(EntityConflictError, match="版本冲突"):
            await service.update_mapping(
                MAP_ID,
                {
                    "sourceField": "pg.shop.orders.total",
                    "targetProperty": PROP_URI,
                    "expectedVersion": 1,
                },
            )

    async def test_update_bumps_version_and_rewrites_subject(self, tenant, property_pool):
        stub = StubFuseki(mapping_rows=[_mapping_row(version=2)])
        service = make_service(stub)
        item = await service.update_mapping(
            MAP_ID,
            {
                "sourceField": "pg.shop.orders.total",
                "targetProperty": PROP_URI,
                "expectedVersion": 2,
                "status": "ACCEPTED",
            },
        )
        # 回读走 stub 行（恒 v2）；新版本在 INSERT 体断言
        assert item["version"] == 2
        assert len(stub.updates) == 2
        assert "DELETE WHERE" in stub.updates[0]
        assert "INSERT DATA" in stub.updates[1]
        assert (
            f"DELETE WHERE {{ GRAPH <{GRAPH}> {{ <{RESOURCE_BASE}{MAP_ID}> ?p ?o }} }}"
            in stub.updates[0]
        )
        assert "om:version 3" in stub.updates[1]
        assert 'om:status "ACCEPTED"' in stub.updates[1]

    async def test_delete_removes_subject(self, tenant, property_pool):
        stub = StubFuseki(mapping_rows=[_mapping_row()])
        service = make_service(stub)
        await service.delete_mapping(MAP_ID)
        assert len(stub.updates) == 1
        assert "DELETE WHERE" in stub.updates[0]
        assert f"<{RESOURCE_BASE}{MAP_ID}>" in stub.updates[0]

    async def test_delete_missing_maps_404(self, tenant):
        service = make_service(StubFuseki())
        with pytest.raises(EntityNotFoundError):
            await service.delete_mapping("00000000-0000-4000-8000-000000000000")

    async def test_get_missing_maps_404(self, tenant):
        service = make_service(StubFuseki())
        with pytest.raises(EntityNotFoundError):
            await service.get_mapping("00000000-0000-4000-8000-000000000000")

    async def test_list_applies_search_and_order(self, tenant):
        stub = StubFuseki(mapping_rows=[_mapping_row()])
        service = make_service(stub)
        items = await service.list_mappings(search="订单", limit=25)
        assert items[0]["id"] == MAP_ID
        sparql = stub.queries[0]
        assert 'CONTAINS(LCASE(STR(?field)), LCASE("订单"))' in sparql
        assert "ORDER BY DESC(?updatedAt)" in sparql
        assert "LIMIT 25" in sparql

    async def test_row_confidence_casts_to_number(self, tenant):
        """om:confidence 图里是字符串字面量，出站须转 float——前端 toFixed 需 number"""
        stub = StubFuseki(mapping_rows=[_mapping_row(confidence=0.9)])
        service = make_service(stub)
        items = await service.list_mappings()
        assert items[0]["confidence"] == 0.9
        assert isinstance(items[0]["confidence"], float)

    async def test_missing_tenant_context(self):
        from framework.tenant.context import TenantContext

        TenantContext.clear()
        service = make_service(StubFuseki())
        with pytest.raises(TenantContextMissingError):
            await service.list_mappings()


@pytest.mark.unit
@pytest.mark.asyncio
class TestSuggestMappings:
    async def suggest(self, stub, fields, session=object()):
        service = make_service(stub)
        return await service.suggest_mappings(session, {"fields": fields})

    async def test_empty_fields_rejected(self, tenant, property_pool, lineage_stub):
        with pytest.raises(EntityValidationError, match="fields 不能为空"):
            await self.suggest(StubFuseki(), [])

    async def test_blank_name_rejected(self, tenant, property_pool, lineage_stub):
        with pytest.raises(EntityValidationError, match="字段名"):
            await self.suggest(StubFuseki(), [{"name": "   "}])

    async def test_exact_match_recommended_and_persisted_false(
        self, tenant, property_pool, lineage_stub
    ):
        result = await self.suggest(StubFuseki(), [{"name": "total_amount"}])
        assert result["persisted"] is False
        assert result["candidateSource"] == "WORKSPACE_MODEL_PROPERTIES+WORKSPACE_SIGNALS"
        suggestion = result["suggestions"][0]
        assert suggestion["field"] == "total_amount"
        assert suggestion["meaning"] == "Total Amount"
        assert len(suggestion["candidates"]) == 1
        top = suggestion["candidates"][0]
        assert top["uri"] == PROP_URI
        assert top["score"] == 1.0
        assert top["recommended"] is True
        # 归一全等仍走 token 集合路径：名字与标签均共享 token → evidence 记 token_overlap
        assert top["evidence"] == ["token_overlap"]

    async def test_token_overlap_scores_ordered(self, tenant, property_pool, lineage_stub):
        # p1 共享 {total,amount} 两 token（0.55），p2 仅共享 {order} 一个（0.40）
        result = await self.suggest(StubFuseki(), [{"name": "order_total_amount"}])
        candidates = result["suggestions"][0]["candidates"]
        assert [(c["uri"], c["score"]) for c in candidates] == [
            (PROP_URI, 0.55),
            (PROP_URI2, 0.4),
        ]
        assert all(c["recommended"] is False for c in candidates)

    async def test_single_token_substring_recommended(self, tenant, lineage_stub, monkeypatch):
        # label 与 name 同 token：单 token 子串判定要求两侧 tokens 均为单元素
        props = PROPERTIES + [
            {"id": "p3", "uri": RESOURCE_BASE + "p3", "name": "status", "label": "status"}
        ]

        async def fake_list_properties():
            return props

        monkeypatch.setattr(
            model_module.ontology_model_service, "list_properties", fake_list_properties
        )
        result = await self.suggest(StubFuseki(), [{"name": "orderstatus"}])
        by_uri = {c["uri"]: c for c in result["suggestions"][0]["candidates"]}
        assert by_uri[RESOURCE_BASE + "p3"]["score"] == 0.75
        assert by_uri[RESOURCE_BASE + "p3"]["recommended"] is True

    async def test_sample_value_signal(self, tenant, property_pool, lineage_stub):
        stub = StubFuseki(sample_rows=[{"p": _uri(PROP_URI)}])
        result = await self.suggest(stub, [{"name": "foo", "samples": ["V100"]}])
        top = result["suggestions"][0]["candidates"][0]
        assert top["uri"] == PROP_URI
        assert top["score"] == 0.9
        assert top["recommended"] is True
        assert "sample_value_match" in top["evidence"]

    async def test_similar_accepted_mapping_signal(self, tenant, property_pool, lineage_stub):
        stub = StubFuseki(
            mapping_rows=[
                _mapping_row(field="order_total_v2", prop_uri=PROP_URI2, status="ACCEPTED")
            ]
        )
        result = await self.suggest(stub, [{"name": "order_note"}])
        by_uri = {c["uri"]: c for c in result["suggestions"][0]["candidates"]}
        assert by_uri[PROP_URI2]["score"] == 0.65
        assert "similar_accepted_mapping:order_total_v2" in by_uri[PROP_URI2]["evidence"]

    async def test_native_lineage_signal(self, tenant, property_pool, monkeypatch):
        async def fake_get_lineage(session, **kwargs):
            assert kwargs.get("collection") == "tables"
            assert kwargs.get("ref") == "pg.shop.orders"
            return {
                "edges": [
                    {
                        "edgeJson": {
                            "columnsLineage": [
                                {
                                    "fromColumns": ["pg.shop.orders.total"],
                                    "toColumn": "pg.shop.orders.note",
                                }
                            ]
                        }
                    }
                ]
            }

        monkeypatch.setattr(lineage_module.lineage_service, "get_lineage", fake_get_lineage)
        stub = StubFuseki(
            mapping_rows=[
                _mapping_row(field="pg.shop.orders.total", prop_uri=PROP_URI, status="ACCEPTED")
            ]
        )
        result = await self.suggest(stub, [{"name": "pg.shop.orders.note"}])
        top = result["suggestions"][0]["candidates"][0]
        assert top["uri"] == PROP_URI
        assert top["score"] == 0.8
        assert "native_lineage:pg.shop.orders.total" in top["evidence"]

    async def test_glossary_concept_affinity_pure_gain(self, tenant, property_pool, lineage_stub):
        stub = StubFuseki(concept_rows=[{"c": _uri(RESOURCE_BASE + "c1"), "label": _lit("订单金额")}])
        result = await self.suggest(stub, [{"name": "amount_info", "glossaryTerms": ["订单"]}])
        suggestion = result["suggestions"][0]
        assert suggestion["matchedConcepts"]
        top = suggestion["candidates"][0]
        assert top["uri"] == PROP_URI
        assert top["score"] == 0.5
        assert "glossary_concept" in top["evidence"]

    async def test_top5_cap(self, tenant, lineage_stub, monkeypatch):
        # name 取 "col_{i}" 共享 token "col"（0.4 重叠档）；字段须避开与
        # prop name 归一全等（"col" 会让每候选直上 1.0）
        props = [
            {"id": f"c{i}", "uri": RESOURCE_BASE + f"c{i}", "name": f"col_{i}", "label": f"列{i}"}
            for i in range(6)
        ]

        async def fake_list_properties():
            return props

        monkeypatch.setattr(
            model_module.ontology_model_service, "list_properties", fake_list_properties
        )
        result = await self.suggest(StubFuseki(), [{"name": "col_extra"}])
        candidates = result["suggestions"][0]["candidates"]
        assert len(candidates) == 5
        assert all(c["score"] == 0.4 for c in candidates)

    async def test_lineage_exception_is_best_effort(self, tenant, property_pool, monkeypatch):
        async def broken_get_lineage(session, **kwargs):
            raise RuntimeError("lineage down")

        monkeypatch.setattr(lineage_module.lineage_service, "get_lineage", broken_get_lineage)
        result = await self.suggest(StubFuseki(), [{"name": "total_amount"}])
        assert result["suggestions"][0]["candidates"][0]["score"] == 1.0

    async def test_cjk_bigram_exact_match(self, tenant, property_pool, lineage_stub, monkeypatch):
        # 1.0 全等要求 prop name 归一 token 集相等（CJK bigram）；
        # 仅 label 相交只是弱重叠档（p1 label "总金额" 交 {总金,金额} → 0.55）
        props = PROPERTIES + [
            {"id": "p4", "uri": RESOURCE_BASE + "p4", "name": "订单总金额", "label": "订单总金额"}
        ]

        async def fake_list_properties():
            return props

        monkeypatch.setattr(
            model_module.ontology_model_service, "list_properties", fake_list_properties
        )
        result = await self.suggest(StubFuseki(), [{"name": "订单总金额"}])
        candidates = result["suggestions"][0]["candidates"]
        assert candidates[0]["uri"] == RESOURCE_BASE + "p4"
        assert candidates[0]["score"] == 1.0
        by_uri = {c["uri"]: c for c in candidates}
        assert by_uri[PROP_URI]["score"] == 0.55


@pytest.mark.unit
class TestTokens:
    def test_cjk_single_char_self(self):
        assert _tokens("单") == {"单"}

    def test_cjk_run_bigram(self):
        assert _tokens("订单") == {"订单"}

    def test_ascii_camel_split(self):
        assert _tokens("totalAmount") == {"total", "amount"}

    def test_ascii_single_char_dropped(self):
        assert _tokens("a_b") == set()
