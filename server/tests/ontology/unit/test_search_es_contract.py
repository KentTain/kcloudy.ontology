"""S1：GET /search/query ES 契约纯函数单测（Alon query_filter 形态解析）

覆盖：ES bool 信封解析（term/terms/match/exists/wildcard/嵌套 should 多值
合并 in）、字段路径归一（.keyword 剥除、tags.tagFQN→tag、FQN 段路径）、
entityType 小写提升、既有平面/结构化形态回归、_serialize_es _source 形态。
"""

from ontology.services.search.search_service import (
    FilterCondition,
    SearchFilters,
    _normalize_field,
    _target_specs,
    parse_query_filter,
    search_service,
)


def _es_envelope(*must_clauses: dict) -> dict:
    return {"query": {"bool": {"must": list(must_clauses)}}}


class TestNormalizeField:
    def test_keyword_suffix_stripped(self):
        assert _normalize_field("service.displayName.keyword") == "service"
        assert _normalize_field("entityType.keyword") == "entityType"

    def test_path_aliases(self):
        assert _normalize_field("tags.tagFQN") == "tag"
        assert _normalize_field("databaseSchema.displayName") == "databaseSchema"
        assert _normalize_field("tier") == "tier"

    def test_unknown_returns_none(self):
        assert _normalize_field("chart.displayName") is None
        assert _normalize_field("") is None
        assert _normalize_field(None) is None


class TestParseEsBoolFilter:
    def test_term_clause_becomes_eq(self):
        filters = parse_query_filter(
            _es_envelope({"term": {"serviceType": "Postgres"}})
        )
        assert filters.must == [
            FilterCondition(field="serviceType", operator="eq", value="Postgres")
        ]

    def test_nested_should_single_value_flattens_to_in(self):
        # Alon 探索树 buildQueryFilter 形态：{bool:{should:[{term:{k:v}}]}}
        # 单值同样走 in 合并（与多值统一路径，语义等价 eq）
        filters = parse_query_filter(
            _es_envelope(
                {"bool": {"should": [{"term": {"service.displayName.keyword": "pg_main"}}]}}
            )
        )
        assert filters.must == [
            FilterCondition(field="service", operator="in", value=["pg_main"])
        ]

    def test_should_multi_value_merges_to_in(self):
        filters = parse_query_filter(
            _es_envelope(
                {
                    "bool": {
                        "should": [
                            {"term": {"entityType.keyword": "table"}},
                            {"term": {"entityType.keyword": "topic"}},
                        ]
                    }
                }
            )
        )
        assert len(filters.must) == 1
        assert filters.must[0].operator == "in"
        assert list(filters.must[0].value) == ["table", "topic"]

    def test_entity_type_promoted_case_insensitive(self):
        filters = parse_query_filter(
            _es_envelope({"term": {"entityType.keyword": "table"}})
        )
        # 条件保留（未匹配值不放行全量）+ 收敛集提示
        assert filters.entity_types == ["table"]
        assert filters.must[0].field == "entityType"

    def test_match_and_wildcard_become_contains(self):
        filters = parse_query_filter(
            _es_envelope(
                {"match": {"displayName": "客户"}},
                {"wildcard": {"name": {"value": "dim_*"}}},
            )
        )
        assert all(c.operator == "contains" for c in filters.must)
        assert {c.field for c in filters.must} == {"displayName", "name"}
        wildcard = next(c for c in filters.must if c.field == "name")
        assert wildcard.value == "dim_"

    def test_exists_and_terms(self):
        filters = parse_query_filter(
            _es_envelope(
                {"exists": {"field": "tags.tagFQN"}},
                {"terms": {"owner": ["u1", "u2"]}},
            )
        )
        operators = {(c.field, c.operator) for c in filters.must}
        assert ("tag", "exists") in operators
        assert ("owner", "in") in operators

    def test_must_not_clauses(self):
        filters = parse_query_filter(
            {"query": {"bool": {"must_not": [{"term": {"deleted": True}}]}}}
        )
        assert filters.must_not == [
            FilterCondition(field="deleted", operator="eq", value=True)
        ]

    def test_unknown_field_and_clause_ignored_fail_soft(self):
        filters = parse_query_filter(
            _es_envelope(
                {"term": {"chart.displayName": "x"}},
                {"range": {"created": {"gte": 0}}},
            )
        )
        assert filters.must == []

    def test_post_filter_top_level_bool_envelope(self):
        # {bool:{...}} 无 query 包裹的顶层形态
        filters = parse_query_filter({"bool": {"must": [{"term": {"domain": "d1"}}]}})
        assert filters.must == [
            FilterCondition(field="domain", operator="eq", value="d1")
        ]


class TestLegacyFormsRegression:
    def test_plain_form_unchanged(self):
        filters = parse_query_filter({"entityType": "table", "tag": "PII"})
        assert filters.entity_types == ["table"]
        assert filters.tag == "PII"
        assert filters.must == []

    def test_structured_form_unchanged_and_fail_loud(self):
        import pytest

        from ontology.common.exceptions import EntityValidationError

        filters = parse_query_filter(
            {"must": [{"field": "name", "operator": "contains", "value": "dim"}]}
        )
        assert filters.must == [
            FilterCondition(field="name", operator="contains", value="dim")
        ]
        with pytest.raises(EntityValidationError):
            parse_query_filter({"must": [{"field": "nope", "operator": "eq", "value": 1}]})


class TestSerializeEs:
    def _row(self, **overrides):
        row = {
            "entity_type": "table",
            "id": "id-1",
            "name": "t1",
            "fqn": "pg.db.schema.t1",
            "deleted": False,
            "payload": {"displayName": "表一", "tags": [{"tagFQN": "PII"}]},
        }
        row.update(overrides)
        return row

    def test_source_shape_and_type_alias(self):
        source = search_service._serialize_es(self._row())
        assert source["entityType"] == "table"
        assert source["type"] == "table"
        assert source["fullyQualifiedName"] == "pg.db.schema.t1"
        # 批F TagSource 归一：出站 tags 缺省补 source=Classification
        assert source["tags"] == [{"tagFQN": "PII", "source": "Classification"}]
        assert source["deleted"] is False

    def test_service_fallback_to_fqn_segment(self):
        source = search_service._serialize_es(self._row())
        assert source["service"] == "pg"

    def test_service_reference_preserved(self):
        row = self._row(payload={"service": {"id": "s1", "name": "pg"}})
        source = search_service._serialize_es(row)
        assert source["service"] == {"id": "s1", "name": "pg"}

    def test_pinyin_stripped(self):
        row = self._row(payload={"pinyin": {"full": "biaoyi"}})
        assert "pinyin" not in search_service._serialize_es(row)


class TestServiceFqnAlias:
    """服务详情页 buildDatabaseSearchQueryFilter 形态（term service.fullyQualifiedName.keyword）"""

    def test_service_fqn_keyword_normalizes_to_service(self):
        assert _normalize_field("service.fullyQualifiedName.keyword") == "service"

    def test_term_clause_on_service_fqn_becomes_service_eq(self):
        filters = parse_query_filter(_es_envelope({"term": {"service.fullyQualifiedName.keyword": "hr-pg"}}))
        assert filters.must == [FilterCondition(field="service", operator="eq", value="hr-pg")]


class TestIndexTargeting:
    """前端 *_search_index 索引名族定向：缺项回退全量池曾致计数/搜索跨服务误报"""

    def test_asset_index_scopes_to_entity_type(self):
        from ontology.entities import ASSET_SPECS

        assert _target_specs(SearchFilters(), index="database_search_index") == [ASSET_SPECS["database"]]

    def test_service_index_scopes_to_service_type(self):
        from metadata_ingestion.entities import SERVICE_SPECS

        assert _target_specs(SearchFilters(), index="database_service_search_index") == [
            SERVICE_SPECS["databaseService"]
        ]

    def test_ingestion_pipeline_index_hits_index_only_spec(self):
        from metadata_ingestion.entities import INGESTION_PIPELINE_SPEC

        assert _target_specs(SearchFilters(), index="ingestion_pipeline_search_index") == [
            INGESTION_PIPELINE_SPEC
        ]

    def test_unmodeled_type_maps_to_empty(self):
        assert _target_specs(SearchFilters(), index="security_service_search_index") == []

    def test_unknown_index_falls_back_to_full_pool(self):
        from ontology.services.search.search_service import _SEARCHABLE_SPECS

        specs = _target_specs(SearchFilters(), index="no_such_index")
        assert len(specs) == len(_SEARCHABLE_SPECS)

    def test_ingestion_pipeline_not_in_global_pool(self):
        from ontology.services.search.search_service import _SEARCHABLE_SPECS

        assert "ingestionPipeline" not in _SEARCHABLE_SPECS
