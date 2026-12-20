"""inner 共用写面单元测试（批 A5）

身份头缺失 400 fail-closed、ForbiddenError 403、领域异常 400/404/409 映射、
身份参数源头=X-Tenant-Id/X-User-Id（审计 actor 源头）、rdf-validate
非变更面免审、动作缺失 400。
"""

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.inner.shared_controller import (
    SharedIdentity,
    require_shared_identity,
)

TENANT = "tenant-a"
USER = "user-1"


class StubSession:
    pass


IDENTITY = SharedIdentity(tenant_id=TENANT, user_id=USER)


class FakeGateway:
    """替身网关：记录调用参数，可注入异常"""

    def __init__(self, exc=None):
        self.seen = {}
        self.exc = exc

    def _capture(self, **kwargs):
        self.seen.update(kwargs)
        if self.exc is not None:
            raise self.exc
        return {"ok": True}

    async def model_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def individual_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def concept_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def mapping_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def rule_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def artifact_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def release_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def shared_library_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def job_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def shacl_write(self, session, **kwargs):
        return self._capture(**kwargs)

    async def rdf_validate(self, **kwargs):
        self.seen.update(kwargs)
        return {"conforms": True}


@pytest.fixture
def fake_gateway(monkeypatch):
    import ontology.services.gateway.tool_gateway as gw_module

    gateway = FakeGateway()
    monkeypatch.setattr(gw_module, "tool_gateway", gateway)
    return gateway


@pytest.mark.unit
@pytest.mark.asyncio
class TestIdentityDependency:
    async def test_missing_tenant_400(self):
        dep = require_shared_identity()
        with pytest.raises(HTTPException) as exc_info:
            await dep(x_tenant_id=None, x_user_id=USER)
        assert exc_info.value.status_code == 400

    async def test_missing_user_400_fail_closed(self):
        dep = require_shared_identity(require_user=True)
        with pytest.raises(HTTPException) as exc_info:
            await dep(x_tenant_id=TENANT, x_user_id=None)
        assert exc_info.value.status_code == 400

    async def test_blank_user_400(self):
        dep = require_shared_identity(require_user=True)
        with pytest.raises(HTTPException) as exc_info:
            await dep(x_tenant_id=TENANT, x_user_id="  ")
        assert exc_info.value.status_code == 400

    async def test_user_optional_when_not_required(self):
        dep = require_shared_identity(require_user=False)
        identity = await dep(x_tenant_id=TENANT, x_user_id=None)
        assert identity == SharedIdentity(tenant_id=TENANT, user_id=None)


@pytest.mark.unit
@pytest.mark.asyncio
class TestWriteEndpoints:
    async def test_identity_sourced_from_headers(self, fake_gateway):
        """身份参数源头=头：X-Tenant-Id/X-User-Id 直译（审计 actor 源头）"""
        from ontology.controllers.inner import shared_controller as sc

        result = await sc.model_write(
            body={"action": "class_create", "payload": {"name": "客户"}},
            identity=IDENTITY,
            session=StubSession(),
        )
        assert result == {"ok": True}
        assert fake_gateway.seen["tenant_id"] == TENANT
        assert fake_gateway.seen["user_id"] == USER
        assert fake_gateway.seen["action"] == "class_create"
        assert fake_gateway.seen["application"] == "default"

    async def test_missing_action_400(self, fake_gateway):
        from ontology.controllers.inner import shared_controller as sc

        with pytest.raises(HTTPException) as exc_info:
            await sc.model_write(
                body={"payload": {"name": "x"}},
                identity=IDENTITY,
                session=StubSession(),
            )
        assert exc_info.value.status_code == 400

    async def test_forbidden_maps_403(self, fake_gateway, monkeypatch):
        from framework.common.exceptions import ForbiddenError
        from ontology.controllers.inner import shared_controller as sc

        gateway = FakeGateway(exc=ForbiddenError("权限不足: ontology:model:write"))
        monkeypatch.setattr(
            "ontology.services.gateway.tool_gateway.tool_gateway", gateway
        )
        with pytest.raises(HTTPException) as exc_info:
            await sc.model_write(
                body={"action": "class_create", "payload": {}},
                identity=IDENTITY,
                session=StubSession(),
            )
        assert exc_info.value.status_code == 403

    @pytest.mark.parametrize(
        ("exc_factory", "expected_status"),
        [
            (lambda: EntityValidationError("参数非法"), 400),
            (lambda: EntityNotFoundError("不存在"), 404),
            (lambda: EntityConflictError("冲突"), 409),
        ],
    )
    async def test_domain_exception_mapping(
        self, monkeypatch, exc_factory, expected_status
    ):
        from ontology.controllers.inner import shared_controller as sc

        gateway = FakeGateway(exc=exc_factory())
        monkeypatch.setattr(
            "ontology.services.gateway.tool_gateway.tool_gateway", gateway
        )
        with pytest.raises(HTTPException) as exc_info:
            await sc.release_write(
                body={"action": "publish", "id": "r1"},
                identity=IDENTITY,
                session=StubSession(),
            )
        assert exc_info.value.status_code == expected_status

    async def test_job_write_maps_job_id_and_params(self, fake_gateway):
        from ontology.controllers.inner import shared_controller as sc

        await sc.job_write(
            body={
                "action": "submit",
                "application": "crm",
                "job_type": "INFERENCE",
                "params": {"content": "x"},
            },
            identity=IDENTITY,
            session=StubSession(),
        )
        assert fake_gateway.seen["job_type"] == "INFERENCE"
        assert fake_gateway.seen["params"] == {"content": "x"}
        assert fake_gateway.seen["entity_id"] is None
        assert fake_gateway.seen["application"] == "crm"

    async def test_shared_library_import_requires_entry_id(self, fake_gateway):
        from ontology.controllers.inner import shared_controller as sc

        with pytest.raises(HTTPException) as exc_info:
            await sc.shared_library_import(
                body={},
                identity=IDENTITY,
                session=StubSession(),
            )
        assert exc_info.value.status_code == 400

        await sc.shared_library_import(
            body={"entry_id": "e1"},
            identity=IDENTITY,
            session=StubSession(),
        )
        assert fake_gateway.seen["entry_id"] == "e1"

    async def test_rule_write_limit_passthrough(self, fake_gateway):
        from ontology.controllers.inner import shared_controller as sc

        await sc.rule_write(
            body={"action": "dry_run", "id": "r1", "limit": 20},
            identity=IDENTITY,
            session=StubSession(),
        )
        assert fake_gateway.seen["limit"] == 20
        assert fake_gateway.seen["entity_id"] == "r1"


@pytest.mark.unit
@pytest.mark.asyncio
class TestRdfValidate:
    async def test_user_header_optional_and_no_audit(self, fake_gateway, monkeypatch):
        from ontology.controllers.inner import shared_controller as sc
        from ontology.controllers.inner.tool_auth import record_tool_audit

        audit_calls = []

        async def fake_audit(session, **kwargs):
            audit_calls.append(kwargs)

        monkeypatch.setattr(
            "ontology.controllers.inner.tool_auth.record_tool_audit", fake_audit
        )
        identity = await require_shared_identity(require_user=False)(
            x_tenant_id=TENANT, x_user_id=None
        )
        result = await sc.rdf_validate(
            body={"content": "<a> <b> <c> .", "format": "ttl"},
            identity=identity,
            session=StubSession(),
        )
        assert result == {"conforms": True}
        assert fake_gateway.seen["content"] == "<a> <b> <c> ."
        assert fake_gateway.seen["format"] == "ttl"
        assert audit_calls == []

    async def test_missing_content_400(self, fake_gateway):
        from ontology.controllers.inner import shared_controller as sc

        with pytest.raises(HTTPException) as exc_info:
            await sc.rdf_validate(
                body={},
                identity=SharedIdentity(tenant_id=TENANT, user_id=None),
                session=StubSession(),
            )
        assert exc_info.value.status_code == 400
