"""检索分面与端点单元测试（P2 任务 3.7）"""

from unittest.mock import AsyncMock, MagicMock

import metadata_ingestion.entities  # noqa: F401  mi 实体注册

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from ontology.controllers.search.search_controller import router as search_router
from ontology.services.search.search_service import search_service


def _scalar_result(value):
    result = MagicMock()
    result.scalar_one.return_value = value
    result.all.return_value = []
    return result


def _session(execute_results):
    session = AsyncMock()
    session.execute.side_effect = execute_results
    return session


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _fulltext_only(monkeypatch):
    from ontology.services.search.embedding_provider import set_embedding_provider

    class _NoVector:
        async def embed(self, texts):
            raise RuntimeError("不可用")

    set_embedding_provider(_NoVector())
    yield
    set_embedding_provider(None)


def _searchable_count() -> int:
    from ontology.services.search import search_service

    search_service._ensure_spec_tables()
    return len(search_service._SEARCHABLE_SPECS)


@pytest.mark.unit
class TestFacets:
    async def test_entity_type_counts_with_zero_skipped(self):
        # 逐表交错：count -> tag -> domain -> owner -> service（非零表 5 次，
        # C7 D4 扩维）；前两表非零，其余 count=0 跳过后续聚合
        def _group_result(pairs):
            result = MagicMock()
            result.all.return_value = pairs
            return result

        tag_result = _group_result([("PII.Sensitive", 2), ("TIER.Gold", 1)])
        domain_result = _group_result([("Sales.domain", 3)])
        owner_result = _group_result([("user-1", 2)])
        service_result = _group_result([("pg", 3)])
        per_table = [
            _scalar_result(3),
            tag_result,
            domain_result,
            owner_result,
            service_result,
        ]
        executes = per_table * 2 + [
            _scalar_result(0) for _ in range(_searchable_count() - 2)
        ]
        session = _session(executes)

        facets = await search_service.facets(session, {"entityType": []})
        assert [item["count"] for item in facets["entityType"]] == [3, 3]
        assert "PII.Sensitive" in [item["name"] for item in facets["tag"]]
        assert facets["domain"] == [{"name": "Sales.domain", "count": 6}]
        assert facets["owner"] == [{"name": "user-1", "count": 4}]
        assert facets["service"] == [{"name": "pg", "count": 6}]

    async def test_search_response_includes_paging(self, monkeypatch):
        from ontology.services.search import search_service as ss

        row = {
            "id": "x",
            "name": "orders",
            "fqn": "pg.crm.orders",
            "payload": {},
            "entity_type": "table",
            "rank": 0.5,
        }
        result_mock = MagicMock()
        result_mock.mappings.return_value.all.return_value = [row]
        session = _session([result_mock])

        response = await ss.search_service.search(
            session, "订单", {"entityType": "table"}, limit=10, offset=0
        )
        assert "paging" in response
        assert response["total"] == 1


@pytest.mark.unit
class TestSearchEndpoint:
    @pytest.fixture(autouse=True)
    def _auth_stub(self, monkeypatch):
        # OM 2.0.7 批G（40f5c920e）search/query 挂 ontology:asset:read 权限门——
        # 权限依赖为工厂闭包不可 overrides，按 test_glossary_bulk 惯例 patch 底层判定
        from iam.services import permission_check_service

        async def _allow(session, user_id, code):
            return True

        monkeypatch.setattr("iam.dependencies.get_user_id", lambda: "tester")
        monkeypatch.setattr(permission_check_service, "has_permission", _allow)

    def _client(self, session):
        app = FastAPI()
        app.include_router(search_router, prefix="/ontology/api/v1")
        app.dependency_overrides[get_db_session] = lambda: session
        return TestClient(app)

    def test_search_query_returns_data_paging_facets(self):
        row = {
            "id": "x",
            "name": "orders",
            "fqn": "pg.crm.orders",
            "payload": {},
            "entity_type": "table",
            "rank": 0.5,
        }
        hit = MagicMock()
        hit.mappings.return_value.all.return_value = [row]
        zero = _scalar_result(0)
        # 顺序：检索全文 1 次；facets：全部可检索表 count + 0 次 tag
        session = _session([hit] + [zero] * _searchable_count())
        client = self._client(session)

        response = client.post(
            "/ontology/api/v1/search/query",
            json={"q": "订单", "queryFilter": {"entityType": "table"}, "limit": 10},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["data"][0]["fullyQualifiedName"] == "pg.crm.orders"
        assert "paging" in body
        assert "facets" in body

    def test_empty_query_returns_200_with_zero(self):
        empty_hit = MagicMock()
        empty_hit.mappings.return_value.all.return_value = []
        zero = _scalar_result(0)
        # 无 entityType 过滤：检索各表 1 次全文 + facets 各表 1 次 count
        session = _session([empty_hit] * _searchable_count() + [zero] * _searchable_count())
        client = self._client(session)

        response = client.post(
            "/ontology/api/v1/search/query", json={"q": "不存在的关键词xyz"}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["data"] == []
        # paging.total 恒在（ometa list 契约），空结果无游标
        assert body["paging"] == {"total": 0}
        assert body["facets"]["entityType"] == []
