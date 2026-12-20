"""Agent 工具面写通道单元测试（差异补齐批 F5/F6）

无 PAT 401、无效 PAT 401、跨租户 403、权限不足 403、成功写审计、
只读/写路由装配唯一性（validate_route_conflicts）。
"""

import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock

from ontology.controllers.inner.tool_auth import record_tool_audit, require_tool_pat

PERMISSION = "ontology:model:write"
ACTOR = {
    "user_id": "bot-1",
    "user_name": "ontology-bot",
    "tenant_id": "tenant-a",
    "permissions": [PERMISSION],
}


class StubSession:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        return None


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("tenant-a")
    yield "tenant-a"
    TenantContext.clear()


def _patch_auth(monkeypatch, payload, has_perm=True):
    import iam.services.pat_service as pat_module
    import iam.services as iam_services

    async def fake_authenticate(session, token):
        return payload

    async def fake_has_permission(session, user_id, code):
        return has_perm

    monkeypatch.setattr(pat_module, "authenticate_pat", fake_authenticate)
    monkeypatch.setattr(iam_services.permission_check_service, "has_permission", fake_has_permission)


@pytest.mark.unit
@pytest.mark.asyncio
class TestRequireToolPat:
    async def test_missing_pat_401(self, monkeypatch):
        dep = require_tool_pat(PERMISSION)
        with pytest.raises(HTTPException) as exc_info:
            await dep(authorization=None, x_tenant_id="tenant-a", session=StubSession())
        assert exc_info.value.status_code == 401

    async def test_invalid_pat_401(self, monkeypatch):
        _patch_auth(monkeypatch, None)
        dep = require_tool_pat(PERMISSION)
        with pytest.raises(HTTPException) as exc_info:
            await dep(
                authorization="Bearer kpat_bad", x_tenant_id="tenant-a", session=StubSession()
            )
        assert exc_info.value.status_code == 401

    async def test_tenant_mismatch_403(self, monkeypatch):
        _patch_auth(monkeypatch, ACTOR)
        dep = require_tool_pat(PERMISSION)
        with pytest.raises(HTTPException) as exc_info:
            await dep(
                authorization="Bearer kpat_ok", x_tenant_id="tenant-b", session=StubSession()
            )
        assert exc_info.value.status_code == 403

    async def test_permission_denied_403(self, monkeypatch):
        _patch_auth(monkeypatch, ACTOR, has_perm=False)
        dep = require_tool_pat(PERMISSION)
        with pytest.raises(HTTPException) as exc_info:
            await dep(
                authorization="Bearer kpat_ok", x_tenant_id="tenant-a", session=StubSession()
            )
        assert exc_info.value.status_code == 403

    async def test_success_sets_tenant_and_returns_actor(self, tenant, monkeypatch):
        _patch_auth(monkeypatch, ACTOR)
        dep = require_tool_pat(PERMISSION)
        actor = await dep(
            authorization="Bearer kpat_ok", x_tenant_id="tenant-a", session=StubSession()
        )
        assert actor["user_id"] == "bot-1"
        from framework.tenant.context import TenantContext

        assert TenantContext.get_tenant_id() == "tenant-a"

    async def test_non_pat_bearer_401(self, monkeypatch):
        dep = require_tool_pat(PERMISSION)
        with pytest.raises(HTTPException) as exc_info:
            await dep(authorization="Bearer eyj...", x_tenant_id="t", session=StubSession())
        assert exc_info.value.status_code == 401


@pytest.mark.unit
@pytest.mark.asyncio
class TestAudit:
    async def test_successful_write_records_audit(self, tenant):
        session = StubSession()
        await record_tool_audit(
            session,
            actor=ACTOR,
            permission=PERMISSION,
            operation_type="创建类",
            resource_type="workspaceClass",
            resource_name="Customer",
            resource_id="c1",
            detail={"application": "app1"},
        )
        assert len(session.added) == 1
        row = session.added[0]
        assert row.business_domain == "ontology"
        assert row.permission_code == PERMISSION
        assert row.operator_by == "bot-1"
        assert row.resource_id == "c1"
        assert row.tenant_id == "tenant-a"


@pytest.mark.unit
class TestRouterAssembly:
    def test_module_routes_unique_with_new_controllers(self):
        from ontology.module import OntologyModule
        from framework.module.route_validator import validate_route_conflicts

        validate_route_conflicts([OntologyModule()])

    def test_write_endpoints_registered_with_expected_permissions(self):
        from ontology.controllers.inner import agent_tools_write_controller as write_module

        assert len(write_module.router.routes) == 40
        paths = {
            (route.path, tuple(sorted(route.methods - {"HEAD", "OPTIONS"})))
            for route in write_module.router.routes
        }
        assert ("/workspace/classes", ("POST",)) in paths
        assert ("/workspace/classes/{class_id}", ("PUT",)) in paths
        assert ("/workspace/classes/{class_id}", ("DELETE",)) in paths
        assert ("/workspace/individuals/generate", ("POST",)) in paths
        assert ("/workspace/releases/{release_id}/publish", ("POST",)) in paths
        assert ("/workspace/shared-library/{entry_id}/import", ("POST",)) in paths
        assert ("/workspace/jobs/{job_id}/retry", ("POST",)) in paths
        assert ("/workspace/jobs", ("POST",)) in paths
        assert ("/workspace/validate-rdf", ("POST",)) in paths
        # 全部为非 GET（写面无只读端点）
        assert all("GET" not in methods for _, methods in paths)

    def test_read_endpoints_cover_workspace_groups(self):
        from ontology.controllers.inner import (
            agent_tools_workspace_controller as read_module,
        )

        paths = {
            route.path
            for route in read_module.router.routes
            if "GET" in (getattr(route, "methods", None) or set())
        }
        for expected in (
            "/workspace/applications",
            "/workspace/model-summary",
            "/workspace/classes",
            "/workspace/properties",
            "/workspace/individuals",
            "/workspace/concept-schemes",
            "/workspace/concepts",
            "/workspace/mappings",
            "/workspace/rules",
            "/workspace/releases",
            "/workspace/shared-library",
            "/workspace/artifacts",
            "/workspace/artifacts/{artifact_id}/versions/{version}",
            "/workspace/graph",
            "/workspace/jobs",
            "/workspace/jobs/{job_id}",
            "/workspace/shacl-history",
            "/workspace/shacl-history/{history_id}",
            "/workspace/quality-report",
            "/workspace/mappings/{mapping_id}",
            "/workspace/rules/{rule_id}",
            "/workspace/concepts/{concept_id}",
            "/workspace/concept-schemes/{scheme_id}",
        ):
            assert expected in paths, expected
@pytest.mark.unit
@pytest.mark.asyncio
class TestConflictMapping:
    async def test_conflict_error_maps_409_via_gateway(self, tenant, monkeypatch):
        """薄壳后领域冲突异常仍经 _invoke 映射 409（编排收口 gateway，映射不变）"""
        from ontology.common.exceptions import EntityConflictError
        from ontology.controllers.inner import agent_tools_write_controller as write_module

        class FakeGateway:
            async def model_write(self, session, **kwargs):
                raise EntityConflictError("版本冲突：当前 v3，请求基于 v2")

        monkeypatch.setattr(
            "ontology.services.gateway.tool_gateway.tool_gateway", FakeGateway()
        )
        with pytest.raises(HTTPException) as exc_info:
            await write_module.update_class(
                class_id="c1",
                payload={"name": "C"},
                application="app1",
                actor=ACTOR,
                session=StubSession(),
            )
        assert exc_info.value.status_code == 409


@pytest.mark.unit
@pytest.mark.asyncio
class TestThinShellDelegation:
    """薄壳直译：actor 身份与 action 直传 gateway；权限门 403；40 端点计数"""

    async def test_identity_and_action_passthrough(self, monkeypatch):
        from ontology.controllers.inner import agent_tools_write_controller as write_module

        seen = {}

        class FakeGateway:
            async def model_write(self, session, **kwargs):
                seen.update(kwargs)
                return {"id": "c1"}

        monkeypatch.setattr(
            "ontology.services.gateway.tool_gateway.tool_gateway", FakeGateway()
        )
        result = await write_module.create_class(
            payload={"name": "客户"},
            application="crm",
            actor=ACTOR,
            session=StubSession(),
        )
        assert result == {"id": "c1"}
        assert seen["tenant_id"] == "tenant-a"
        assert seen["user_id"] == "bot-1"
        assert seen["application"] == "crm"
        assert seen["action"] == "class_create"
        assert seen["payload"] == {"name": "客户"}

    async def test_gateway_forbidden_maps_403(self, monkeypatch):
        from framework.common.exceptions import ForbiddenError
        from ontology.controllers.inner import agent_tools_write_controller as write_module

        class FakeGateway:
            async def model_write(self, session, **kwargs):
                raise ForbiddenError("权限不足: ontology:model:write")

        monkeypatch.setattr(
            "ontology.services.gateway.tool_gateway.tool_gateway", FakeGateway()
        )
        with pytest.raises(HTTPException) as exc_info:
            await write_module.delete_class(
                class_id="c1",
                application="default",
                actor=ACTOR,
                session=StubSession(),
            )
        assert exc_info.value.status_code == 403


@pytest.mark.unit
@pytest.mark.asyncio
class TestNewWriteEndpoints:
    """OM 对齐补齐：任务提交 / RDF 即席校验 handler 行为"""

    async def test_submit_job_missing_type_400(self, tenant):
        from ontology.controllers.inner import agent_tools_write_controller as write_module

        with pytest.raises(HTTPException) as exc_info:
            await write_module.submit_job(
                payload={},
                application="default",
                actor=ACTOR,
                session=StubSession(),
            )
        assert exc_info.value.status_code == 400

    async def test_submit_job_success_delegates(self, tenant, monkeypatch):
        from ontology.controllers.inner import agent_tools_write_controller as write_module

        async def fake_submit(session, application, job_type, params, user_id):
            return {"id": "j1", "jobType": job_type, "status": "QUEUED"}

        async def allow_write(session, user_id, permission):
            return None

        from ontology.services.workspace.job_service import ontology_job_service
        monkeypatch.setattr(ontology_job_service, "submit_job", fake_submit)
        monkeypatch.setattr(
            "ontology.services.gateway.tool_gateway._require_write_permission",
            allow_write,
        )
        result = await write_module.submit_job(
            payload={"jobType": "INFERENCE", "params": {"content": "x"}},
            application="app-1",
            actor=ACTOR,
            session=StubSession(),
        )
        assert result["status"] == "QUEUED"

    async def test_validate_rdf_success_no_audit(self, tenant, monkeypatch):
        from ontology.controllers.inner import agent_tools_write_controller as write_module

        monkeypatch.setattr(
            "ontology.services.workspace.compliance_service.validate_rdf",
            lambda content, fmt, require_ontology_declaration=False: {"errors": []},
        )
        audit = AsyncMock()
        monkeypatch.setattr(
            "ontology.controllers.inner.tool_auth.record_tool_audit", audit
        )
        result = await write_module.validate_rdf(
            payload={"content": "<a> <b> <c> .", "format": "ttl"},
            application="default",
            actor=ACTOR,
            session=StubSession(),
        )
        assert result == {"errors": []}
        audit.assert_not_awaited()  # 即席校验不落审计
