"""责任人服务（owner 设置/我的数据）单元测试"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.database.dependencies import get_db_session
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.controllers.entity.ownership_controller import router as ownership_router
from ontology.models.asset import TableEntity
from ontology.services.entity import ownership_service as os_module
from ontology.services.entity.ownership_service import _MY_DATA_SPECS, ownership_service


def _spec_index(entity_type: str) -> int:
    return [i for i, (et, _spec) in enumerate(_MY_DATA_SPECS) if et == entity_type][0]


def _table(fqn="pg.crm.public.orders", owner=None) -> TableEntity:
    payload = {"displayName": "订单表"}
    if owner:
        payload["owner"] = owner
    entity = TableEntity(
        name=fqn.rsplit(".", 1)[-1], fully_qualified_name=fqn, tenant_id="t1", payload=payload
    )
    entity.id = "table-1"
    entity.version = Decimal("0.1")
    return entity


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


def _session():
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    result = MagicMock()
    result.scalars.return_value.first.return_value = None
    session.execute.return_value = result
    return session


@pytest.mark.unit
class TestSetOwner:
    async def test_set_owner_updates_payload_and_bumps_version(self, monkeypatch):
        table = _table()
        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return table

        async def fake_get_by_id(self, session, entity_id, *, include_deleted=False):
            return table

        monkeypatch.setattr(os_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
        monkeypatch.setattr(os_module.EntityRepository, "get_by_id", fake_get_by_id)
        session = _session()

        updated = await ownership_service.set_owner(
            session, "tables", "pg.crm.public.orders", {"id": "u1", "type": "user", "name": "张三"}
        )
        assert updated.payload["owner"]["id"] == "u1"
        assert updated.version == Decimal("0.2")

    async def test_set_owner_missing_entity(self, monkeypatch):
        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return None

        monkeypatch.setattr(os_module.EntityRepository, "get_by_fqn", fake_get_by_fqn)
        with pytest.raises(EntityNotFoundError):
            await ownership_service.set_owner(session := _session(), "tables", "ghost", {"id": "u1"})


@pytest.mark.unit
class TestMyData:
    @staticmethod
    def _empty():
        result = MagicMock()
        result.scalars.return_value.all.return_value = []
        return result

    async def test_my_data_aggregates_owned_assets(self):
        owned = _table(owner={"id": "u1", "type": "user", "name": "张三"})
        hit = MagicMock()
        hit.scalars.return_value.all.return_value = [owned]
        session = _session()
        session.execute.side_effect = [
            hit if i == _spec_index("table") else self._empty()
            for i in range(len(_MY_DATA_SPECS))
        ]

        items = await ownership_service.my_data(session, "u1")
        assert session.execute.call_count == len(_MY_DATA_SPECS)
        assert items == [
            {
                "entityType": "table",
                "id": "table-1",
                "name": "orders",
                "fullyQualifiedName": "pg.crm.public.orders",
                "displayName": "订单表",
                "owner": {"id": "u1", "type": "user", "name": "张三"},
            }
        ]

    async def test_my_data_follows_unions_owner_and_followed(self):
        # e1 被关注（owner 是 u2）；e2 归 u1 所有（无人关注）——并集均应返回
        followed = _table("pg.crm.public.orders", owner={"id": "u2", "type": "user"})
        owned = _table("pg.crm.public.billing", owner={"id": "u1", "type": "user"})
        hit = MagicMock()
        hit.scalars.return_value.all.return_value = [followed, owned]
        follow_edges = MagicMock()
        follow_edges.scalars.return_value.all.return_value = ["table-1"]
        table_index = _spec_index("table")

        session = _session()
        side: list[MagicMock] = []
        for i in range(len(_MY_DATA_SPECS)):
            if i == table_index:
                side += [follow_edges, hit]
            else:
                side += [self._empty(), self._empty()]
        session.execute.side_effect = side

        items = await ownership_service.my_data(session, "u1", follows=True)
        assert session.execute.call_count == 2 * len(_MY_DATA_SPECS)
        assert [item["fullyQualifiedName"] for item in items] == [
            "pg.crm.public.orders",
            "pg.crm.public.billing",
        ]


@pytest.mark.unit
class TestOwnershipEndpoints:
    def _client(self, my_data_items=None):
        app = FastAPI()
        app.include_router(ownership_router, prefix="/ontology/api/v1")
        session = _session()
        if my_data_items is not None:
            app.dependency_overrides[get_db_session] = lambda: session
        return app, session

    def test_my_data_requires_user(self):
        app, _ = self._client(my_data_items=[])
        client = TestClient(app)
        response = client.get("/ontology/api/v1/myData")
        assert response.status_code == 401

    def test_my_data_with_explicit_user(self, monkeypatch):
        app, session = self._client(my_data_items=[])
        owned = _table(owner={"id": "u1"})
        hit = MagicMock()
        hit.scalars.return_value.all.return_value = [owned]
        empty = MagicMock()
        empty.scalars.return_value.all.return_value = []
        session.execute.side_effect = [
            hit if i == _spec_index("table") else empty
            for i in range(len(_MY_DATA_SPECS))
        ]

        client = TestClient(app)
        response = client.get("/ontology/api/v1/myData?user_id=u1")
        assert response.status_code == 200
        assert response.json()["data"][0]["entityType"] == "table"
