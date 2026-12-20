"""usage 数据面与 query 归一化单元测试（INGESTION 缺失项补齐批 C）

- POST /usage/table/{id}：usageHistory 按日期覆盖写 + 30 天剪枝 + usageSummary
  滚动计算（复跑幂等）
- POST /usage/compute.percentile/{entityType}/{date}：当日计数排名 percentileRank
- GET /users/name/{fqn}：iam 解析命中/404 降级
- query 创建/PUT 归一：name 缺省 md5(query)、fqn 同值、service/users 引用归一、
  白名单外键剥除（vendor Query extra=forbid）
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import ontology.entities  # noqa: F401  # import 即登记注册表
from framework.tenant.context import TenantContext
from ontology.controllers.entity.entity_controller_factory import build_entity_router
from ontology.entities import ASSET_V2_SPECS
from ontology.registry import get_spec_by_collection
from ontology.services.asset.asset_service import asset_service
from framework.entity.repository import EntityRepository
from ontology.services.entity import usage_service as usage_service_module
from ontology.services.entity.usage_service import usage_service


def _entity(spec, payload):
    row = MagicMock()
    row.id = "row-1"
    row.name = "itest"
    row.tenant_id = "tenant-1"
    row.version = 1
    row.payload = payload
    row.entity_type = spec.entity_type
    return row


def _repo_session(first_row=None, scalars_all=None):
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = first_row
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalar_one.return_value = 1
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestPublishTableUsage:
    async def test_history_overwrite_prune_and_summary(self):
        session = _repo_session()
        spec = get_spec_by_collection("tables")
        entity = _entity(
            spec,
            {
                "usageHistory": [
                    {"date": "2026-11-01", "count": 5},
                    {"date": "2026-11-02", "count": 3},
                ]
            },
        )
        repository = EntityRepository(spec)
        repository.require_by_id = AsyncMock(return_value=entity)
        repository.update_entity = AsyncMock()

        summary = await usage_service.publish_table_usage(
            session, repository, "row-1", date="2026-11-02", count=9
        )

        payload = repository.update_entity.call_args.kwargs["payload"]
        history = payload["usageHistory"]
        # 按日期覆盖写（复跑幂等）：11-02 的 3 被 9 覆盖
        assert history == [
            {"date": "2026-11-01", "count": 5},
            {"date": "2026-11-02", "count": 9},
        ]
        # usageSummary 从 history 滚动计算（UsageDetails 形状）
        assert summary["dailyStats"]["count"] == 9
        assert summary["weeklyStats"]["count"] == 14
        assert summary["monthlyStats"]["count"] == 14
        assert summary["date"] == "2026-11-02"
        assert payload["usageSummary"] == summary

    async def test_history_pruned_to_30_days(self):
        session = _repo_session()
        spec = get_spec_by_collection("tables")
        history = [
            {"date": f"2026-10-{day:02d}", "count": 1} for day in range(1, 32)
        ]
        entity = _entity(spec, {"usageHistory": history})
        repository = EntityRepository(spec)
        repository.require_by_id = AsyncMock(return_value=entity)
        repository.update_entity = AsyncMock()

        await usage_service.publish_table_usage(
            session, repository, "row-1", date="2026-11-01", count=2
        )

        payload = repository.update_entity.call_args.kwargs["payload"]
        dates = [entry["date"] for entry in payload["usageHistory"]]
        assert len(dates) == 30
        assert "2026-10-01" not in dates  # 最旧剪除
        assert dates[-1] == "2026-11-01"

    async def test_invalid_date_rejected(self):
        session = _repo_session()
        spec = get_spec_by_collection("tables")
        repository = EntityRepository(spec)
        with pytest.raises(Exception, match="YYYY-MM-DD"):
            await usage_service.publish_table_usage(
                session, repository, "row-1", date="20261101", count=1
            )

    async def test_negative_count_rejected(self):
        session = _repo_session()
        spec = get_spec_by_collection("tables")
        repository = EntityRepository(spec)
        with pytest.raises(Exception, match="非负整数"):
            await usage_service.publish_table_usage(
                session, repository, "row-1", date="2026-11-01", count=-1
            )


@pytest.mark.unit
class TestComputePercentile:
    async def test_rank_writes_percentile_rank(self):
        spec = get_spec_by_collection("tables")
        low = _entity(spec, {"usageHistory": [{"date": "2026-11-01", "count": 2}]})
        high = _entity(spec, {"usageHistory": [{"date": "2026-11-01", "count": 8}]})
        session = _repo_session(scalars_all=[low, high])
        repository = EntityRepository(spec)
        repository.update_entity = AsyncMock()

        updated = await usage_service.compute_percentile(
            session, repository, date="2026-11-01"
        )

        assert updated == 2
        payloads = [
            call.kwargs["payload"] for call in repository.update_entity.call_args_list
        ]
        ranks = {p["usageSummary"]["dailyStats"]["count"]: p["usageSummary"]["dailyStats"]["percentileRank"] for p in payloads}
        # OM Java 语义：percentileRank = 更低计数实体数/参与总数×100
        assert ranks[2] == 0
        assert ranks[8] == 50

    async def test_no_entries_returns_zero(self):
        spec = get_spec_by_collection("tables")
        session = _repo_session(scalars_all=[])
        repository = EntityRepository(spec)
        assert await usage_service.compute_percentile(session, repository, date="2026-11-01") == 0


@pytest.mark.unit
class TestGetUserByName:
    async def test_hit_returns_user_parseable_shape(self, monkeypatch):
        user = MagicMock(id="u-1", username="alice", nickname="Alice", email="a@x.com")
        monkeypatch.setattr(
            usage_service, "_tenant_users", AsyncMock(return_value=[user])
        )
        session = _repo_session()
        TenantContext.set_tenant_id("tenant-1")
        try:
            shape = await usage_service.get_user_by_name(session, "alice")
        finally:
            TenantContext.clear()
        # vendor User 模型解析面：id/name/email 必填，不得带 type 键（extra=forbid）
        assert shape == {
            "id": "u-1",
            "name": "alice",
            "fullyQualifiedName": "alice",
            "displayName": "Alice",
            "email": "a@x.com",
            "deleted": False,
        }

    async def test_miss_raises_not_found(self, monkeypatch):
        monkeypatch.setattr(usage_service, "_tenant_users", AsyncMock(return_value=[]))
        from ontology.common.exceptions import EntityNotFoundError

        with pytest.raises(EntityNotFoundError, match="用户不存在"):
            await usage_service.get_user_by_name(_repo_session(), "ghost")


@pytest.mark.unit
class TestTenantUsersCache:
    """_tenant_users 租户级 TTL 缓存（代码审查：usage bulkSink 逐 query
    解析用户，无缓存时 O(查询数×用户数) 全量拉取轮次）"""

    def setup_method(self):
        usage_service._users_cache.clear()

    def teardown_method(self):
        usage_service._users_cache.clear()

    async def test_same_tenant_refetched_once_within_ttl(self, monkeypatch):
        TenantContext.set_tenant_id("tenant-c1")
        client = MagicMock()
        client.get_tenant_user_ids = AsyncMock(return_value=["u-1"])
        client.get_users_batch = AsyncMock(return_value=[MagicMock(username="alice")])
        monkeypatch.setattr(usage_service_module, "get_iam_client", lambda: client)
        session = _repo_session()
        try:
            await usage_service._tenant_users(session)
            await usage_service._tenant_users(session)
        finally:
            TenantContext.clear()
        assert client.get_tenant_user_ids.await_count == 1
        assert client.get_users_batch.await_count == 1

    async def test_ttl_expiry_refetches(self, monkeypatch):
        TenantContext.set_tenant_id("tenant-c1")
        client = MagicMock()
        client.get_tenant_user_ids = AsyncMock(return_value=["u-1"])
        client.get_users_batch = AsyncMock(return_value=[MagicMock(username="alice")])
        monkeypatch.setattr(usage_service_module, "get_iam_client", lambda: client)
        session = _repo_session()
        try:
            await usage_service._tenant_users(session)
            # 快进越过 TTL
            ts, users = usage_service._users_cache["tenant-c1"]
            usage_service._users_cache["tenant-c1"] = (
                ts - usage_service_module._TENANT_USERS_TTL_SECONDS,
                users,
            )
            await usage_service._tenant_users(session)
        finally:
            TenantContext.clear()
        assert client.get_users_batch.await_count == 2


@pytest.mark.unit
class TestQueryUpsertNormalization:
    def _client(self, session, first_row=None, scalars_all=None):
        spec = ASSET_V2_SPECS["query"]
        app = FastAPI()
        app.include_router(
            build_entity_router(
                spec,
                create_handler=lambda s, body: asset_service.create_asset_v2("query", s, body),
            ),
            prefix=f"/ontology/api/v1/{spec.collection_path}",
        )
        from framework.database.dependencies import get_db_session

        app.dependency_overrides[get_db_session] = lambda: session
        return TestClient(app)

    async def test_put_without_name_derives_md5_and_normalizes(self, monkeypatch):
        """vendor 语义：CreateQueryRequest 不带 name，服务端按 md5(query) 派生"""
        session = _repo_session(first_row=None)
        # service 引用归一：宽匹配解析桩化（单测钉形状，不追仓储层）
        monkeypatch.setattr(
            asset_service,
            "_resolve_service_ref",
            AsyncMock(
                return_value={
                    "id": "svc-1",
                    "type": "databaseService",
                    "fullyQualifiedName": "pg_prod",
                }
            ),
        )
        # iam 用户解析
        alice = MagicMock(id="u-1", username="alice", nickname="A", email="a@x.com")
        monkeypatch.setattr(
            usage_service, "_tenant_users", AsyncMock(return_value=[alice])
        )
        # repository.create 落库
        spec = ASSET_V2_SPECS["query"]
        row = _entity(spec, {})

        async def fake_create(s, *, name, payload, fully_qualified_name=None, tenant_id=None):
            row.name = name
            row.payload = payload
            row.fully_qualified_name = fully_qualified_name
            return row

        with __import__("unittest").mock.patch.object(
            EntityRepository, "create", side_effect=fake_create
        ):
            resp = self._client(session).put(
                "/ontology/api/v1/queries",
                json={
                    "query": "SELECT * FROM orders",
                    "service": "pg_prod",
                    "users": ["alice", "ghost"],
                    "usedBy": ["ghost"],
                    "dialect": "Postgres",
                },
            )

        # PUT 为 upsert 语义，创建分支响应 200（OM PUT 无 201）
        assert resp.status_code == 200
        body = resp.json()
        # name = md5(query 文本)（vendor _get_query_hash 同法）；
        # fqn = {service.fqn}.{md5}（上游 QueryRepository 语义——裸 hash 让
        # publish_query_cost 的 GET /queries/name/{service}.{hash} 恒 404）
        import hashlib

        digest = hashlib.md5(b"SELECT * FROM orders").hexdigest()
        assert body["name"] == digest
        assert body["fullyQualifiedName"] == f"pg_prod.{digest}"
        # service 字符串归一为 EntityReference
        payload = row.payload
        assert payload["service"]["id"] == "svc-1"
        assert payload["service"]["type"] == "databaseService"
        assert payload["service"]["fullyQualifiedName"] == "pg_prod"
        # users 字符串归一：命中转引用、未命中丢弃（stage 已拆 usedBy）
        assert payload["users"] == [{"id": "u-1", "type": "user", "fullyQualifiedName": "alice"}]
        assert payload["usedBy"] == ["ghost"]
        # 白名单外键剥除（vendor Query extra=forbid）
        assert "dialect" not in payload

    def test_put_without_name_and_query_still_400(self):
        session = _repo_session(first_row=None)
        resp = self._client(session).put("/ontology/api/v1/queries", json={})
        assert resp.status_code == 400
