"""inner 原语面单元测试（批 A6）

租户头缺失 400、spec_key 未知 404、领域异常 400/404/409 映射、
get 未命中 404、传参形态（identity.tenant_id 直译头）。
"""

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
)
from ontology.controllers.inner.provision_controller import require_provision_identity
from ontology.controllers.inner.shared_controller import SharedIdentity

TENANT = "tenant-a"
IDENTITY = SharedIdentity(tenant_id=TENANT, user_id=None)


class StubSession:
    pass


class FakeGateway:
    def __init__(self, result=None, exc=None):
        self.seen = {}
        self.result = result
        self.exc = exc

    async def _call(self, **kwargs):
        self.seen.update(kwargs)
        if self.exc is not None:
            raise self.exc
        return self.result

    async def entity_get_by_fqn(self, session, **kwargs):
        return await self._call(**kwargs)

    async def entity_get_by_id(self, session, **kwargs):
        return await self._call(**kwargs)

    async def entity_get_by_fqns(self, session, **kwargs):
        return await self._call(**kwargs)

    async def entity_create(self, session, **kwargs):
        return await self._call(**kwargs)

    async def entity_update_payload(self, session, **kwargs):
        return await self._call(**kwargs)

    async def entity_patch(self, session, **kwargs):
        return await self._call(**kwargs)

    async def service_create(self, session, **kwargs):
        return await self._call(**kwargs)

    async def asset_create(self, session, **kwargs):
        return await self._call(**kwargs)

    async def domain_create(self, session, **kwargs):
        return await self._call(**kwargs)

    async def domain_bulk_add_assets(self, session, **kwargs):
        return await self._call(**kwargs)

    async def term_create(self, session, **kwargs):
        return await self._call(**kwargs)

    async def unit_get(self, session, **kwargs):
        return await self._call(**kwargs)

    async def unit_create(self, session, **kwargs):
        return await self._call(**kwargs)

    async def metric_create(self, session, **kwargs):
        return await self._call(**kwargs)

    async def tag_apply(self, session, **kwargs):
        return await self._call(**kwargs)

    async def tag_remove(self, session, **kwargs):
        return await self._call(**kwargs)

    async def data_product_create(self, session, **kwargs):
        return await self._call(**kwargs)


@pytest.fixture
def fake_gateway(monkeypatch):
    import ontology.services.gateway.provision_gateway as gw_module

    gateway = FakeGateway()
    monkeypatch.setattr(gw_module, "provision_gateway", gateway)
    return gateway


@pytest.mark.unit
@pytest.mark.asyncio
class TestIdentity:
    async def test_missing_tenant_400(self):
        dep = require_provision_identity()
        with pytest.raises(HTTPException) as exc_info:
            await dep(x_tenant_id=None)
        assert exc_info.value.status_code == 400

    async def test_tenant_header_translated(self):
        dep = require_provision_identity()
        identity = await dep(x_tenant_id=f" {TENANT} ")
        assert identity.tenant_id == TENANT


@pytest.mark.unit
@pytest.mark.asyncio
class TestEntityEndpoints:
    async def test_get_by_fqn_translates_identity(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        fake_gateway.result = {"id": "e1", "name": "t1"}
        result = await pc.entity_get_by_fqn(
            "table", fqn="svc.db.t1", identity=IDENTITY, session=StubSession()
        )
        assert result["id"] == "e1"
        assert fake_gateway.seen["spec_key"] == "table"
        assert fake_gateway.seen["tenant_id"] == TENANT
        assert fake_gateway.seen["fqn"] == "svc.db.t1"

    async def test_get_by_fqn_miss_404(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        fake_gateway.result = None
        with pytest.raises(HTTPException) as exc_info:
            await pc.entity_get_by_fqn(
                "table", fqn="ghost", identity=IDENTITY, session=StubSession()
            )
        assert exc_info.value.status_code == 404

    async def test_get_by_id_include_deleted(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        fake_gateway.result = {"id": "p1"}
        result = await pc.entity_get_by_id(
            "ingestionPipeline", "p1", include_deleted=True,
            identity=IDENTITY, session=StubSession(),
        )
        assert result["id"] == "p1"
        assert fake_gateway.seen["include_deleted"] is True

    async def test_unknown_spec_key_400(self, monkeypatch):
        from ontology.controllers.inner import provision_controller as pc

        gateway = FakeGateway(exc=EntitySpecNotFoundError("未知实体类型: noSuch"))
        monkeypatch.setattr(
            "ontology.services.gateway.provision_gateway.provision_gateway", gateway
        )
        with pytest.raises(HTTPException) as exc_info:
            await pc.entity_get_by_fqn(
                "noSuch", fqn="x", identity=IDENTITY, session=StubSession()
            )
        # 400 而非 404：与直调模式 client 翻译归一（SpecNotFound→Validation），
        # 避免 HTTP 模式 tolerant 读把未知 spec 吞成 None
        assert exc_info.value.status_code == 400

    async def test_by_fqns_requires_string_array(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        with pytest.raises(HTTPException) as exc_info:
            await pc.entity_get_by_fqns(
                "table", body={"fqns": "not-a-list"},
                identity=IDENTITY, session=StubSession(),
            )
        assert exc_info.value.status_code == 400

        fake_gateway.result = []
        result = await pc.entity_get_by_fqns(
            "table", body={"fqns": ["a", "b"]},
            identity=IDENTITY, session=StubSession(),
        )
        assert result == []
        assert fake_gateway.seen["fqns"] == ["a", "b"]

    async def test_create_requires_name_and_payload(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        with pytest.raises(HTTPException) as exc_info:
            await pc.entity_create(
                "glossaryTerm", body={"payload": {}},
                identity=IDENTITY, session=StubSession(),
            )
        assert exc_info.value.status_code == 400

        fake_gateway.result = {"id": "e1"}
        await pc.entity_create(
            "glossaryTerm",
            body={"name": "入职", "payload": {"displayName": "入职"}},
            identity=IDENTITY, session=StubSession(),
        )
        assert fake_gateway.seen["name"] == "入职"
        assert fake_gateway.seen["payload"] == {"displayName": "入职"}

    async def test_domain_conflict_maps_409(self, monkeypatch):
        from ontology.controllers.inner import provision_controller as pc

        gateway = FakeGateway(exc=EntityConflictError("域 FQN 已存在"))
        monkeypatch.setattr(
            "ontology.services.gateway.provision_gateway.provision_gateway", gateway
        )
        with pytest.raises(HTTPException) as exc_info:
            await pc.domain_create(
                body={"name": "招聘"}, identity=IDENTITY, session=StubSession()
            )
        assert exc_info.value.status_code == 409

    @pytest.mark.parametrize(
        ("exc", "expected_status"),
        [
            (EntityValidationError("非法"), 400),
            (EntityNotFoundError("不存在"), 404),
        ],
    )
    async def test_exception_mapping(self, monkeypatch, exc, expected_status):
        from ontology.controllers.inner import provision_controller as pc

        gateway = FakeGateway(exc=exc)
        monkeypatch.setattr(
            "ontology.services.gateway.provision_gateway.provision_gateway", gateway
        )
        with pytest.raises(HTTPException) as exc_info:
            await pc.metric_create(
                body={"name": "m"}, identity=IDENTITY, session=StubSession()
            )
        assert exc_info.value.status_code == expected_status


@pytest.mark.unit
@pytest.mark.asyncio
class TestDomainEndpoints:
    async def test_bulk_add_assets_requires_array(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        with pytest.raises(HTTPException) as exc_info:
            await pc.domain_bulk_add_assets(
                "招聘", body={"assets": "bad"},
                identity=IDENTITY, session=StubSession(),
            )
        assert exc_info.value.status_code == 400

        fake_gateway.result = {"added": []}
        result = await pc.domain_bulk_add_assets(
            "招聘", body={"assets": [{"type": "table", "fullyQualifiedName": "x"}]},
            identity=IDENTITY, session=StubSession(),
        )
        assert fake_gateway.seen["domain_name"] == "招聘"

    async def test_unit_get_miss_404(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        fake_gateway.result = None
        with pytest.raises(HTTPException) as exc_info:
            await pc.unit_get("ghost", identity=IDENTITY, session=StubSession())
        assert exc_info.value.status_code == 404

    async def test_service_create_path_param(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        fake_gateway.result = {"id": "s1"}
        await pc.service_create(
            "databaseService", body={"name": "pg"},
            identity=IDENTITY, session=StubSession(),
        )
        assert fake_gateway.seen["service_type"] == "databaseService"


@pytest.mark.unit
@pytest.mark.asyncio
class TestTagAndDataProductEndpoints:
    async def test_tag_apply_translates_params(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        fake_gateway.result = {"id": "e1"}
        await pc.tag_apply(
            "tables", "svc.db.t1", body={"tagFQN": "HR人力资源类"},
            identity=IDENTITY, session=StubSession(),
        )
        assert fake_gateway.seen == {
            "tenant_id": TENANT, "collection": "tables",
            "entity_fqn": "svc.db.t1", "tag_fqn": "HR人力资源类",
        }

    async def test_tag_apply_requires_tag_fqn(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        for body in ({}, {"tagFQN": ""}, {"tagFQN": "   "}):
            with pytest.raises(HTTPException) as exc_info:
                await pc.tag_apply(
                    "tables", "svc.db.t1", body=body,
                    identity=IDENTITY, session=StubSession(),
                )
            assert exc_info.value.status_code == 400

    @pytest.mark.parametrize(
        ("exc", "expected_status"),
        [
            (EntityConflictError("标签已挂载"), 409),
            (EntityNotFoundError("实体不存在"), 404),
            (EntitySpecNotFoundError("集合路径未注册"), 400),
        ],
    )
    async def test_tag_apply_exception_mapping(
        self, monkeypatch, exc, expected_status
    ):
        from ontology.controllers.inner import provision_controller as pc

        gateway = FakeGateway(exc=exc)
        monkeypatch.setattr(
            "ontology.services.gateway.provision_gateway.provision_gateway", gateway
        )
        with pytest.raises(HTTPException) as exc_info:
            await pc.tag_apply(
                "tables", "svc.db.t1", body={"tagFQN": "x"},
                identity=IDENTITY, session=StubSession(),
            )
        assert exc_info.value.status_code == expected_status

    async def test_tag_remove_translates_params(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        fake_gateway.result = {"id": "e1"}
        await pc.tag_remove(
            "tables", "svc.db.t1", "HR人力资源类",
            identity=IDENTITY, session=StubSession(),
        )
        assert fake_gateway.seen == {
            "tenant_id": TENANT, "collection": "tables",
            "entity_fqn": "svc.db.t1", "tag_fqn": "HR人力资源类",
        }

    async def test_data_product_create_translates_body(self, fake_gateway):
        from ontology.controllers.inner import provision_controller as pc

        fake_gateway.result = {"id": "dp1"}
        await pc.data_product_create(
            body={"name": "hr_core_assets", "domain": "HR"},
            identity=IDENTITY, session=StubSession(),
        )
        assert fake_gateway.seen == {
            "tenant_id": TENANT,
            "body": {"name": "hr_core_assets", "domain": "HR"},
        }
