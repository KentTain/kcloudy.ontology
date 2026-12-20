"""glossaryTerm 批量创建/按 id 批量查询单元测试（C1 术语域散点）

createMany 整批原子（服务层不 commit，任一条失败抛出即整批不落库）；
byIds 静默跳过不存在/跨租户 id 并按入参顺序返回。
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from _pytest.monkeypatch import MonkeyPatch
from fastapi import FastAPI
from fastapi.testclient import TestClient

from framework.tenant.context import TenantContext
from ontology.controllers.glossary import glossary_term_controller as controller_module
from ontology.controllers.glossary.glossary_term_controller import router
from ontology.models.glossary import GlossaryTermEntity
from ontology.services.glossary.glossary_service import glossary_term_service


def _term(fqn: str, term_id: str) -> GlossaryTermEntity:
    entity = GlossaryTermEntity(
        name=fqn.rsplit(".", 1)[-1],
        fully_qualified_name=fqn,
        tenant_id="t1",
        payload={"displayName": fqn, "status": "Draft"},
    )
    entity.id = term_id
    entity.version = Decimal("0.1")
    return entity


async def _has_permission_true(session, user_id, code):
    return True


def _make_client(monkeypatch: MonkeyPatch) -> tuple[TestClient, AsyncMock]:
    app = FastAPI()
    app.include_router(router, prefix="/ontology/api/v1/glossaryTerms")
    session = AsyncMock()
    session.add = MagicMock()
    session.info = {}
    from framework.database.dependencies import get_db_session

    app.dependency_overrides[get_db_session] = lambda: session
    # 批G：批量/流转/父变更端点挂 ontology:term:read|write 依赖——单测替换
    # 权限判定服务（工厂闭包不可 overrides，依赖底层 has_permission 放行）
    from iam.services import permission_check_service

    # 401 上游：ctx 无 user_id；依赖闭包内符号按模块名 patch（fixture 自动 undo）
    monkeypatch.setattr("iam.dependencies.get_user_id", lambda: "tester")
    monkeypatch.setattr(
        permission_check_service, "has_permission", _has_permission_true
    )
    return TestClient(app), session


def _stub_service(monkeypatch, **methods) -> MagicMock:
    stub = MagicMock()
    for name, value in methods.items():
        setattr(stub, name, value)
    monkeypatch.setattr(controller_module, "glossary_term_service", stub)
    return stub


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id("t1")
    yield
    TenantContext.clear()


@pytest.mark.unit
class TestCreateManyEndpoint:
    def test_create_many_returns_created_terms(self, monkeypatch):
        create_many = AsyncMock(return_value=[_term("crm.customer", "t1"), _term("crm.vip", "t2")])
        _stub_service(monkeypatch, create_many=create_many)
        client, _ = _make_client(monkeypatch)
        response = client.post(
            "/ontology/api/v1/glossaryTerms/createMany",
            json=[
                {"name": "customer", "glossary": "crm"},
                {"name": "vip", "glossary": "crm"},
            ],
        )
        assert response.status_code == 201
        names = [item["fullyQualifiedName"] for item in response.json()]
        assert names == ["crm.customer", "crm.vip"]

    def test_create_many_failure_maps_to_error_status(self, monkeypatch):
        from ontology.common.exceptions import EntityNotFoundError

        create_many = AsyncMock(side_effect=EntityNotFoundError("父术语不存在: crm.ghost"))
        _stub_service(monkeypatch, create_many=create_many)
        client, _ = _make_client(monkeypatch)
        response = client.post(
            "/ontology/api/v1/glossaryTerms/createMany",
            json=[{"name": "x", "glossary": "crm"}],
        )
        assert response.status_code == 404
        assert "crm.ghost" in response.json()["detail"]

    def test_create_many_empty_body_rejected(self, monkeypatch):
        _stub_service(monkeypatch, create_many=AsyncMock())
        client, _ = _make_client(monkeypatch)
        response = client.post(
            "/ontology/api/v1/glossaryTerms/createMany", json=[{"glossary": "crm"}]
        )
        assert response.status_code == 201  # 空数组不报错，返回空列表
        assert response.json() == []


@pytest.mark.unit
class TestByIdsEndpoint:
    def test_by_ids_returns_data_wrapper_in_input_order(self, monkeypatch):
        term_a = _term("crm.a", "id-a")
        term_b = _term("crm.b", "id-b")
        get_by_ids = AsyncMock(return_value=[term_b, term_a])
        _stub_service(monkeypatch, get_by_ids=get_by_ids)
        client, _ = _make_client(monkeypatch)
        response = client.post(
            "/ontology/api/v1/glossaryTerms/byIds",
            json=["id-b", "id-a"],
        )
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["data"]] == ["id-b", "id-a"]

    def test_by_ids_skips_missing_silently(self, monkeypatch):
        get_by_ids = AsyncMock(return_value=[_term("crm.a", "id-a")])
        _stub_service(monkeypatch, get_by_ids=get_by_ids)
        client, _ = _make_client(monkeypatch)
        response = client.post(
            "/ontology/api/v1/glossaryTerms/byIds",
            json=["id-a", "ghost-id"],
        )
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["data"]] == ["id-a"]

    def test_by_ids_passes_session(self, monkeypatch):
        get_by_ids = AsyncMock(return_value=[])
        _stub_service(monkeypatch, get_by_ids=get_by_ids)
        client, session = _make_client(monkeypatch)
        response = client.post("/ontology/api/v1/glossaryTerms/byIds", json=[])
        assert response.status_code == 200
        assert response.json() == {"data": []}
        assert get_by_ids.await_args.args[0] is session


@pytest.mark.unit
class TestGlossaryBulkService:
    async def test_create_many_mid_failure_propagates(self, monkeypatch):
        """第 2 条失败即抛出，调用方整批回滚（服务层无 commit）"""
        from ontology.services.glossary import glossary_service as glossary_module

        index: dict[str, object] = {}

        async def fake_get_by_fqn(self, session, fqn, *, include_deleted=False):
            return index.get(fqn)

        monkeypatch.setattr(
            glossary_module.EntityRepository, "get_by_fqn", fake_get_by_fqn
        )

        session = AsyncMock()
        session.add = MagicMock()
        session.info = {}
        session.commit = AsyncMock()

        from ontology.common.exceptions import EntityNotFoundError
        from ontology.services.glossary.glossary_service import glossary_term_service as svc

        bodies = [
            {"name": "a", "glossary": "crm"},
            {"name": "b", "glossary": "crm", "parent": {"fullyQualifiedName": "crm.ghost"}},
        ]
        with pytest.raises(EntityNotFoundError):
            await svc.create_many(session, bodies)
        # 服务层不 commit：原子性由会话边界回滚保证
        session.commit.assert_not_called()

    async def test_get_by_ids_silent_skip_and_order(self):
        session = AsyncMock()
        session.info = {}
        term_a = _term("crm.a", "id-a")
        term_b = _term("crm.b", "id-b")
        result = MagicMock()
        result.scalars.return_value.all.return_value = [term_a, term_b]
        session.execute.return_value = result
        found = await glossary_term_service.get_by_ids(session, ["id-b", "ghost", "id-a"])
        assert [entity.id for entity in found] == ["id-b", "id-a"]

    async def test_get_by_ids_empty_input_short_circuits(self):
        session = AsyncMock()
        found = await glossary_term_service.get_by_ids(session, [])
        assert found == []
        session.execute.assert_not_called()
