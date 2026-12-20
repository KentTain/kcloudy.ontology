"""探索检索服务单元测试（过滤解析/双通道融合/向量降级）"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.services.search import search_service as ss
from ontology.services.search.search_service import parse_query_filter, search_service


def _row(fqn: str, rank: float = 0.5, entity_type: str = "table"):
    return {
        "id": f"id-{fqn}",
        "name": fqn.rsplit(".", 1)[-1],
        "fqn": fqn,
        "payload": {"displayName": fqn, "description": "d"},
        "entity_type": entity_type,
        "rank": rank,
        "distance": 0.2,
    }


class _FakeProvider:
    def __init__(self, fail=False):
        self.fail = fail

    async def embed(self, texts):
        if self.fail:
            raise RuntimeError("向量服务不可用")
        return [[0.1] * 1024]


@pytest.fixture(autouse=True)
def _reset_provider():
    from ontology.services.search.embedding_provider import set_embedding_provider

    set_embedding_provider(None)
    yield
    set_embedding_provider(None)


def _session(execute_results):
    session = AsyncMock()
    session.execute.side_effect = execute_results
    return session


def _mapping_result(rows):
    result = MagicMock()
    result.mappings.return_value.all.return_value = rows
    return result


@pytest.mark.unit
class TestParseQueryFilter:
    def test_none_filter(self):
        filters = parse_query_filter(None)
        assert filters.entity_types == []
        assert filters.tag is None

    def test_full_filter_and_list_entity_types(self):
        filters = parse_query_filter(
            {"entityType": ["table", "dashboard"], "tag": "PII", "owner": "u1", "domain": "sales", "unknown": 1}
        )
        assert filters.entity_types == ["table", "dashboard"]
        assert filters.tag == "PII"
        assert filters.owner == "u1"
        assert filters.domain == "sales"

    def test_string_entity_type(self):
        assert parse_query_filter({"entityType": "table"}).entity_types == ["table"]


@pytest.mark.unit
class TestSearchFusion:
    async def test_vector_failure_degrades_to_fulltext(self, monkeypatch):
        from ontology.services.search.embedding_provider import set_embedding_provider

        set_embedding_provider(_FakeProvider(fail=True))
        # entityType 限定 table -> 只查 1 张表，仅 1 次全文 execute
        fulltext_rows = [_row("pg.crm.orders", rank=0.8)]
        session = _session([_mapping_result(fulltext_rows)])

        result = await search_service.search(
            session, "订单", {"entityType": "table"}, limit=10, offset=0
        )
        assert session.execute.call_count == 1
        assert result["total"] == 1
        assert result["data"][0]["fullyQualifiedName"] == "pg.crm.orders"
        assert result["data"][0]["entityType"] == "table"

    async def test_dual_channel_fusion_dedupes_by_rrf(self, monkeypatch):
        from ontology.services.search.embedding_provider import set_embedding_provider

        set_embedding_provider(_FakeProvider())
        # 全文命中 2 行（orders 名次1、customers 名次2），向量命中 1 行（orders 名次1）
        fulltext_rows = [_row("pg.crm.orders", rank=0.9), _row("pg.crm.customers", rank=0.4)]
        vector_rows = [_row("pg.crm.orders")]
        session = _session([_mapping_result(fulltext_rows), _mapping_result(vector_rows)])

        result = await search_service.search(
            session, "crm", {"entityType": "table"}, limit=10, offset=0
        )
        assert result["total"] == 2
        # orders 双通道命中 -> rrf 分更高排前
        assert result["data"][0]["fullyQualifiedName"] == "pg.crm.orders"
        assert result["data"][1]["fullyQualifiedName"] == "pg.crm.customers"

    async def test_pagination_slice(self, monkeypatch):
        from ontology.services.search.embedding_provider import set_embedding_provider

        set_embedding_provider(_FakeProvider(fail=True))
        rows = [_row(f"pg.crm.t{i}") for i in range(5)]
        session = _session([_mapping_result(rows)])

        page = await search_service.search(
            session, "t", {"entityType": "table"}, limit=2, offset=2
        )
        assert page["total"] == 5
        assert [item["name"] for item in page["data"]] == ["t2", "t3"]


@pytest.mark.unit
class TestPinyinChannel:
    """C7 D3：全文表达式含拼音串；查询侧按变体数扩展 tsquery（OR + rank 求和）"""

    def _fulltext_sql(self, q: str) -> str:
        from ontology.entities import GLOSSARY_SPEC
        from ontology.services.search.search_service import SearchFilters, _fulltext_query

        return str(_fulltext_query(GLOSSARY_SPEC, q, SearchFilters()).compile())

    def test_fulltext_expression_includes_pinyin(self):
        assert "pinyin" in self._fulltext_sql("用户")

    def test_tsquery_expansion_matches_variant_count(self):
        from ontology.common.pinyin_utils import pinyin_query_variants

        for q in ("用户", "yonghu", "x" * 30):
            expected = 1 + len(pinyin_query_variants(q))
            assert self._fulltext_sql(q).count("plainto_tsquery") >= expected


@pytest.mark.unit
class TestStructuredQueryFilter:
    """C10 余项 B2：query_filter 结构化形态（must/must_not×field×operator，fail-loud）"""

    def test_structured_form_parsed(self):
        filters = parse_query_filter(
            {
                "must": [{"field": "tag", "operator": "eq", "value": "PII.Sensitive"}],
                "must_not": [{"field": "name", "operator": "contains", "value": "tmp_"}],
            }
        )
        assert [(c.field, c.operator, c.value) for c in filters.must] == [
            ("tag", "eq", "PII.Sensitive")
        ]
        assert [(c.field, c.operator, c.value) for c in filters.must_not] == [
            ("name", "contains", "tmp_")
        ]

    def test_structured_form_merges_flat_keys(self):
        filters = parse_query_filter(
            {
                "entityType": ["table"],
                "domain": "Sales",
                "must": [{"field": "owner", "operator": "eq", "value": "u1"}],
            }
        )
        assert filters.entity_types == ["table"]
        assert filters.domain == "Sales"
        assert len(filters.must) == 1

    def test_unknown_field_raises(self):
        from ontology.common.exceptions import EntityValidationError

        with pytest.raises(EntityValidationError, match="未知字段"):
            parse_query_filter({"must": [{"field": "hax", "operator": "eq", "value": 1}]})

    def test_unknown_operator_raises(self):
        from ontology.common.exceptions import EntityValidationError

        with pytest.raises(EntityValidationError, match="未知操作符"):
            parse_query_filter({"must": [{"field": "name", "operator": "regex", "value": "x"}]})

    def test_in_requires_list_and_exists_requires_bool(self):
        from ontology.common.exceptions import EntityValidationError

        with pytest.raises(EntityValidationError, match="数组"):
            parse_query_filter({"must": [{"field": "name", "operator": "in", "value": "a"}]})
        with pytest.raises(EntityValidationError, match="布尔"):
            parse_query_filter({"must": [{"field": "tag", "operator": "exists", "value": "yes"}]})

    def test_malformed_condition_and_list_raise(self):
        from ontology.common.exceptions import EntityValidationError

        with pytest.raises(EntityValidationError):
            parse_query_filter({"must": ["not-a-dict"]})
        with pytest.raises(EntityValidationError):
            parse_query_filter({"must_not": {"field": "name"}})

    def test_flat_form_still_ignores_unknown_keys(self):
        filters = parse_query_filter({"entityType": "table", "surprise": 1})
        assert filters.entity_types == ["table"]
        assert filters.must == []


@pytest.mark.unit
class TestConditionTranslation:
    """C10 余项 B2：结构化条件 → SQL 翻译矩阵（must AND / must_not NOT 包络）"""

    def _spec(self):
        return ss._SEARCHABLE_SPECS["table"]

    def _sql(self, **filter_kwargs) -> str:
        from sqlalchemy import and_
        from sqlalchemy.dialects import postgresql

        filters = ss.SearchFilters(**filter_kwargs)
        expression = and_(*ss._table_conditions(self._spec(), filters))
        return str(expression.compile(dialect=postgresql.dialect()))

    def test_must_and_envelope_and_must_not_any_hit_excluded(self):
        sql = self._sql(
            must=[
                ss.FilterCondition("name", "eq", "orders"),
                ss.FilterCondition("domain", "eq", "Sales"),
            ],
            must_not=[
                ss.FilterCondition("service", "eq", "pg_tmp"),
                ss.FilterCondition("tag", "eq", "PII.Sensitive"),
            ],
        )
        # must 两条件同层 AND；must_not 为 ES bool 语义——各条件分别排除
        # （NOT(coalesce(OR(...), FALSE))，任一命中即剔除）；coalesce 兜
        # containment/引用类条件对缺键行的 NULL（NOT(NULL) 会在 WHERE 静默丢行）
        assert "fully_qualified_name" in sql
        assert "NOT coalesce" in sql
        assert " OR " in sql

    def test_must_not_empty_query_untruncated(self):
        """空查询为浏览语义：全文召回池不截断（每类型取全量）；带词保持 _TOP_K"""
        from sqlalchemy.dialects import postgresql

        empty = str(
            ss._fulltext_query(self._spec(), "", ss.SearchFilters())
            .compile(dialect=postgresql.dialect())
        )
        assert "LIMIT" not in empty
        keyword = str(
            ss._fulltext_query(self._spec(), "orders", ss.SearchFilters())
            .compile(dialect=postgresql.dialect())
        )
        assert "LIMIT" in keyword

    def test_text_field_operators(self):
        contains = self._sql(must=[ss.FilterCondition("displayName", "contains", "订单")])
        assert "ILIKE" in contains
        include = self._sql(must=[ss.FilterCondition("name", "in", ["a", "b"])])
        assert "IN" in include
        missing = self._sql(must=[ss.FilterCondition("description", "exists", False)])
        # exists False → NOT(非空 且 非空串)（渲染为 NOT (... IS NOT NULL ...)）
        assert "NOT" in missing and "IS NOT NULL" in missing

    def _sql_literal(self, **filter_kwargs) -> str:
        from sqlalchemy import and_
        from sqlalchemy.dialects import postgresql

        filters = ss.SearchFilters(**filter_kwargs)
        expression = and_(*ss._table_conditions(self._spec(), filters))
        return str(
            expression.compile(
                dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
            )
        )

    def test_tag_uses_containment(self):
        sql = self._sql(must=[ss.FilterCondition("tag", "eq", "PII.Sensitive")])
        assert "@>" in sql
        # tagFQN 字面量在绑定参数内，literal_binds 内联后可见
        literal_sql = self._sql_literal(
            must=[ss.FilterCondition("tag", "eq", "PII.Sensitive")]
        )
        assert "tagFQN" in literal_sql and "PII.Sensitive" in literal_sql
        multi = self._sql(must=[ss.FilterCondition("tag", "in", ["A", "B"])])
        assert multi.count("@>") == 2

    def test_service_uses_fqn_first_segment(self):
        sql = self._sql(must=[ss.FilterCondition("service", "eq", "pg_prod")])
        assert "split_part" in sql

    @pytest.mark.asyncio
    async def test_search_passes_structured_filter_to_sql(self):
        """search() 全链路：结构化 queryFilter 落进执行语句（facets 同走 _table_conditions）"""
        from ontology.services.search.embedding_provider import set_embedding_provider

        set_embedding_provider(_FakeProvider(fail=True))
        session = AsyncMock()
        session.execute.side_effect = lambda *_a, **_k: _mapping_result([])
        await search_service.search(
            session,
            "t",
            {"must": [{"field": "service", "operator": "eq", "value": "pg_prod"}]},
        )
        executed = str(session.execute.call_args_list[0][0][0].compile())
        assert "split_part" in executed


@pytest.mark.unit
class TestEsBoolDomainFilter:
    """复数 domains.* 契约（Alon 前端/OM 2.0.x）与 term+prefix 域过滤修复

    缺陷背景：别名表缺 domains.fullyQualifiedName、prefix 操作符不支持、
    SQL 读 payload.domain 单键——三处断链致域资产页签恒显全库计数。
    """

    def _domain_es_filter(self, fqn: str) -> dict:
        """复刻前端 buildDomainScopedAssetFilter 形态（domain-utils.ts）"""
        return {
            "query": {
                "bool": {
                    "must": [
                        {
                            "bool": {
                                "should": [
                                    {"term": {"domains.fullyQualifiedName": fqn}},
                                    {"prefix": {"domains.fullyQualifiedName": f"{fqn}."}},
                                ]
                            }
                        }
                    ],
                    "must_not": [
                        {"terms": {"entityType": ["dataProduct", "tableColumn"]}}
                    ],
                }
            }
        }

    def test_term_prefix_pair_merges_to_under(self):
        filters = parse_query_filter(self._domain_es_filter("HR"))
        assert [(c.field, c.operator, c.value) for c in filters.must] == [
            ("domain", "under", "HR")
        ]

    def test_must_not_entity_type_still_parsed(self):
        filters = parse_query_filter(self._domain_es_filter("HR"))
        assert [(c.field, c.operator, c.value) for c in filters.must_not] == [
            ("entityType", "in", ["dataProduct", "tableColumn"])
        ]

    def test_nested_must_not_inside_must_parsed_as_exclusions(self):
        """must 内嵌 bool.must_not（域弹窗排除已挂资产形态）不再被静默丢弃"""
        filters = parse_query_filter(
            {
                "query": {
                    "bool": {
                        "must": [
                            {
                                "bool": {
                                    "must_not": [
                                        {"term": {"domains.fullyQualifiedName": "HR.Recruiting"}}
                                    ]
                                }
                            },
                            {
                                "bool": {
                                    "must_not": [{"terms": {"entityType": ["tableColumn"]}}]
                                }
                            },
                        ]
                    }
                }
            }
        )
        assert filters.must == []
        assert [(c.field, c.operator, c.value) for c in filters.must_not] == [
            ("domain", "eq", "HR.Recruiting"),
            ("entityType", "in", ["tableColumn"]),
        ]

    def test_same_field_all_eq_should_merges_to_in(self):
        filters = parse_query_filter(
            {
                "query": {
                    "bool": {
                        "must": [
                            {
                                "bool": {
                                    "should": [
                                        {"term": {"domains.fullyQualifiedName": "A"}},
                                        {"term": {"domains.fullyQualifiedName": "B"}},
                                    ]
                                }
                            }
                        ]
                    }
                }
            }
        )
        assert [(c.field, c.operator, c.value) for c in filters.must] == [
            ("domain", "in", ["A", "B"])
        ]

    def test_prefix_only_clause_parsed(self):
        filters = parse_query_filter(
            {
                "query": {
                    "bool": {"must": [{"prefix": {"domains.fullyQualifiedName": "HR."}}]}
                }
            }
        )
        assert [(c.field, c.operator, c.value) for c in filters.must] == [
            ("domain", "prefix", "HR.")
        ]

    def test_structured_under_allows_domain_rejects_others(self):
        from ontology.common.exceptions import EntityValidationError

        filters = parse_query_filter(
            {"must": [{"field": "domain", "operator": "under", "value": "HR"}]}
        )
        assert filters.must[0].operator == "under"
        with pytest.raises(EntityValidationError, match="under"):
            parse_query_filter(
                {"must": [{"field": "name", "operator": "under", "value": "x"}]}
            )

    def test_domain_condition_sql_compiles_edge_subquery(self):
        """domain 条件 SQL：payload 直挂 ∪ assetOf 边表 EXISTS 双路径"""
        from sqlalchemy import and_
        from sqlalchemy.dialects import postgresql

        filters = ss.SearchFilters(must=[ss.FilterCondition("domain", "under", "HR")])
        expression = and_(*ss._table_conditions(ss._SEARCHABLE_SPECS["table"], filters))
        sql = str(
            expression.compile(
                dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
            )
        )
        assert "entity_relation" in sql
        assert "'assetOf'" in sql
        # payload 直挂路径（dataProduct 形态）保留
        assert "'domain'" in sql

    def test_domain_prefix_condition_sql_escapes_wildcards(self):
        from sqlalchemy import and_
        from sqlalchemy.dialects import postgresql

        filters = ss.SearchFilters(must=[ss.FilterCondition("domain", "prefix", "HR.%")])
        expression = and_(*ss._table_conditions(ss._SEARCHABLE_SPECS["table"], filters))
        sql = str(
            expression.compile(
                dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
            )
        )
        # 走 LIKE + ESCAPE 转义路径（ES prefix 为字面量前缀语义，%/_ 不作通配）
        assert "ESCAPE" in sql and "HR." in sql

    def test_data_products_term_alias_parsed(self):
        """dataProducts.fullyQualifiedName 必须登记别名——缺登记被 fail-soft
        丢弃后，数据产品资产页签计数退化为全量池（2026-11-24 修复）"""
        filters = parse_query_filter(
            {
                "query": {
                    "bool": {
                        "must": [
                            {"term": {"dataProducts.fullyQualifiedName": "HR.hr_core_assets"}}
                        ],
                        "must_not": [{"terms": {"entityType": ["dataProduct"]}}],
                    }
                }
            }
        )
        assert [(c.field, c.operator, c.value) for c in filters.must] == [
            ("dataProduct", "eq", "HR.hr_core_assets")
        ]
        assert filters.must_not[0].field == "entityType"

    def test_data_product_condition_sql_compiles_edge_subquery(self):
        """dataProduct 条件 SQL：payload.assets 直挂 ∪ assetOf 边表 EXISTS 双路径"""
        from sqlalchemy import and_
        from sqlalchemy.dialects import postgresql

        filters = ss.SearchFilters(
            must=[ss.FilterCondition("dataProduct", "eq", "HR.hr_core_assets")]
        )
        expression = and_(*ss._table_conditions(ss._SEARCHABLE_SPECS["table"], filters))
        sql = str(
            expression.compile(
                dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
            )
        )
        assert "entity_relation" in sql
        assert "'assetOf'" in sql
        # payload.assets containment 直挂路径保留
        assert "'assets'" in sql
        assert "hr_core_assets" in sql
