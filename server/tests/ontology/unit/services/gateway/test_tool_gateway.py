"""tool_gateway 单元测试（批 A1）

读面：catalog 投影不包应用上下文 / workspace 投影并包应用上下文 /
rdf_validate 纯函数无投影。
写面：10 族权限门（无身份/权限不足 ForbiddenError）、成功审计映射逐字、
免审面（mapping suggest / rule dry_run / release validate）不落审计、
非法 action EntityValidationError。
"""

import pytest

from framework.common.ctx import get_context
from framework.common.exceptions import ForbiddenError
from ontology.common.exceptions import EntityValidationError
from ontology.services.gateway.tool_gateway import tool_gateway
from ontology.services.workspace.graph_naming import CURRENT_APPLICATION

TENANT = "tenant-a"
USER = "user-1"
APP = "default"


class StubSession:
    """审计 flush 由 fake record_tool_audit 吸收，会话仅作透传占位"""


@pytest.fixture(autouse=True)
def _restore_ctx():
    ctx = get_context()
    previous = (ctx.tenant_id, ctx.user_id)
    yield
    ctx.tenant_id, ctx.user_id = previous


def _patch_permission(monkeypatch, allowed: bool):
    import iam.services as iam_services

    async def fake_has_permission(session, user_id, permission):
        return allowed

    monkeypatch.setattr(
        iam_services.permission_check_service, "has_permission", fake_has_permission
    )


def _patch_audit(monkeypatch) -> list[dict]:
    calls: list[dict] = []

    async def fake_record_tool_audit(session, **kwargs):
        calls.append(kwargs)

    monkeypatch.setattr(
        "ontology.controllers.inner.tool_auth.record_tool_audit",
        fake_record_tool_audit,
    )
    return calls


def _patch_service_method(monkeypatch, module_path, singleton, method, impl):
    import importlib

    module = importlib.import_module(module_path)
    target = module if singleton is None else getattr(module, singleton)
    monkeypatch.setattr(target, method, impl)


@pytest.mark.unit
@pytest.mark.asyncio
class TestReadFace:
    async def test_catalog_read_projects_tenant_no_app_scope(self, monkeypatch):
        """catalog 读：投影租户 + user_id 显式清空，不包应用上下文"""
        seen = {}
        token = CURRENT_APPLICATION.set("probe-app")

        async def fake_search(session, *, q, entity_type, limit):
            ctx = get_context()
            seen["tenant_id"] = ctx.tenant_id
            seen["user_id"] = ctx.user_id
            seen["app"] = CURRENT_APPLICATION.get()
            seen["args"] = (q, entity_type, limit)
            return {"data": []}

        try:
            _patch_service_method(
                monkeypatch,
                "ontology.services.agent_tools.agent_tool_service",
                None,
                "search_metadata",
                fake_search,
            )
            result = await tool_gateway.search_metadata(
                StubSession(), tenant_id=TENANT, q="客户", entity_type="table", limit=5
            )
        finally:
            CURRENT_APPLICATION.reset(token)
        assert result == {"data": []}
        assert seen["tenant_id"] == TENANT
        assert seen["user_id"] is None
        assert seen["app"] == "probe-app"
        assert seen["args"] == ("客户", "table", 5)

    async def test_workspace_read_wraps_app_scope(self, monkeypatch):
        """workspace 读：投影并包应用上下文（CURRENT_APPLICATION=application）"""
        seen = {}

        async def fake_get_class(entity_id):
            seen["entity_id"] = entity_id
            seen["app"] = CURRENT_APPLICATION.get()
            seen["user_id"] = get_context().user_id
            return {"id": entity_id}

        _patch_service_method(
            monkeypatch,
            "ontology.services.workspace.model_service",
            "ontology_model_service",
            "get_class",
            fake_get_class,
        )
        result = await tool_gateway.model_read(
            tenant_id=TENANT, application="crm", action="class_get", entity_id="c1"
        )
        assert result == {"id": "c1"}
        assert seen["app"] == "crm"
        assert seen["user_id"] is None

    async def test_rdf_validate_pure_function_no_projection(self, monkeypatch):
        """rdf_validate：纯函数直调，无投影（ctx 保持原值）"""
        ctx = get_context()
        ctx.tenant_id, ctx.user_id = "other-tenant", "other-user"

        def fake_validate(*args, **kwargs):
            return {"valid": True}

        from ontology.services.workspace import compliance_service

        monkeypatch.setattr(compliance_service, "validate_rdf", fake_validate)
        result = await tool_gateway.rdf_validate(content="<rdf>...</rdf>")
        assert result == {"valid": True}
        assert get_context().tenant_id == "other-tenant"
        assert get_context().user_id == "other-user"

    async def test_invalid_read_action_rejected(self):
        with pytest.raises(EntityValidationError):
            await tool_gateway.model_read(
                tenant_id=TENANT, application=APP, action="bogus"
            )

    async def test_shared_library_read_passes_tenant(self, monkeypatch):
        async def fake_list_entries(*, tenant_id):
            return [{"id": "e1"}]

        _patch_service_method(
            monkeypatch,
            "ontology.services.workspace.shared_library_service",
            "ontology_shared_library_service",
            "list_entries",
            fake_list_entries,
        )
        result = await tool_gateway.shared_library_read(
            tenant_id=TENANT, application=APP
        )
        assert result == {"data": [{"id": "e1"}]}


@pytest.mark.unit
@pytest.mark.asyncio
class TestWriteFacePermissionGate:
    async def test_missing_user_identity_fail_closed(self, monkeypatch):
        async def fail(*args, **kwargs):
            raise AssertionError("权限门前置校验失败时应不触达服务")

        _patch_service_method(
            monkeypatch,
            "ontology.services.workspace.model_service",
            "ontology_model_service",
            "create_class",
            fail,
        )
        with pytest.raises(ForbiddenError):
            await tool_gateway.model_write(
                StubSession(), tenant_id=TENANT, user_id=None,
                application=APP, action="class_create", payload={"name": "x"},
            )

    async def test_permission_denied_fail_closed(self, monkeypatch):
        _patch_permission(monkeypatch, allowed=False)
        async def fail(*args, **kwargs):
            raise AssertionError("权限不足时应不触达服务")

        _patch_service_method(
            monkeypatch,
            "ontology.services.workspace.model_service",
            "ontology_model_service",
            "create_class",
            fail,
        )
        with pytest.raises(ForbiddenError):
            await tool_gateway.model_write(
                StubSession(), tenant_id=TENANT, user_id=USER,
                application=APP, action="class_create", payload={"name": "x"},
            )


@pytest.mark.unit
@pytest.mark.asyncio
class TestWriteFaceAudit:
    """10 写族成功路径审计映射逐字（蓝本 ai ontology_tools.py）"""

    async def _run(self, monkeypatch, *, module_path, singleton, method,
                   gateway_call, expected):
        seen = {}

        async def impl(*args, **kwargs):
            seen["args"] = args
            seen["kwargs"] = kwargs
            return {"ok": True}

        async def fake_perm(session, user_id, permission):
            return True

        _patch_service_method(monkeypatch, module_path, singleton, method, impl)
        import iam.services as iam_services

        monkeypatch.setattr(
            iam_services.permission_check_service, "has_permission", fake_perm
        )
        calls = _patch_audit(monkeypatch)
        result = await gateway_call()
        assert result == {"ok": True}
        assert len(calls) == 1
        audit = calls[0]
        for key, value in expected.items():
            assert audit[key] == value, f"审计字段 {key} 不符"
        return seen

    async def test_model_write_class_create(self, monkeypatch):
        await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.model_service",
            singleton="ontology_model_service",
            method="create_class",
            gateway_call=lambda: tool_gateway.model_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="class_create", payload={"name": "客户"},
            ),
            expected={
                "permission": "ontology:model:write",
                "operation_type": "创建类",
                "resource_type": "workspaceClass",
                "resource_name": "客户",
                "resource_id": None,
                "detail": {"application": APP},
            },
        )

    async def test_model_write_class_update_audits_entity_id(self, monkeypatch):
        await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.model_service",
            singleton="ontology_model_service",
            method="update_class",
            gateway_call=lambda: tool_gateway.model_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="class_update", entity_id="c1", payload={},
            ),
            expected={
                "operation_type": "更新类",
                "resource_name": "c1",
                "resource_id": "c1",
            },
        )

    async def test_individual_write_generate(self, monkeypatch):
        await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.individual_service",
            singleton="ontology_individual_service",
            method="generate_individuals",
            gateway_call=lambda: tool_gateway.individual_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="generate", payload={"class": "客户"},
            ),
            expected={
                "permission": "ontology:individual:write",
                "operation_type": "批量生成实例",
                "resource_type": "workspaceIndividual",
                "resource_name": "客户",
            },
        )

    async def test_concept_write_scheme_create(self, monkeypatch):
        await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.concept_service",
            singleton="ontology_concept_scheme_service",
            method="create_scheme",
            gateway_call=lambda: tool_gateway.concept_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="scheme_create", payload={"name": "行业体系"},
            ),
            expected={
                "permission": "ontology:skos:write",
                "operation_type": "创建概念体系",
                "resource_type": "conceptScheme",
                "resource_name": "行业体系",
            },
        )

    async def test_mapping_write_create(self, monkeypatch):
        await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.mapping_service",
            singleton="ontology_mapping_service",
            method="create_mapping",
            gateway_call=lambda: tool_gateway.mapping_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="create", payload={"name": "m1"},
            ),
            expected={
                "permission": "ontology:mapping:write",
                "operation_type": "创建映射",
                "resource_type": "mapping",
                "resource_name": "m1",
            },
        )

    async def test_rule_write_execute(self, monkeypatch):
        seen = await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.rule_service",
            singleton="ontology_rule_service",
            method="execute_rule",
            gateway_call=lambda: tool_gateway.rule_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="execute", entity_id="r1",
            ),
            expected={
                "permission": "ontology:rule:write",
                "operation_type": "执行规则",
                "resource_type": "rule",
                "resource_name": "r1",
                "resource_id": "r1",
            },
        )
        assert seen["args"] == ("r1", None)

    async def test_artifact_write_create(self, monkeypatch):
        await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.artifact_service",
            singleton="ontology_artifact_service",
            method="create_artifact",
            gateway_call=lambda: tool_gateway.artifact_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="create", payload={"name": "工件"},
            ),
            expected={
                "permission": "ontology:artifact:write",
                "operation_type": "创建工作区工件",
                "resource_type": "artifact",
                "resource_name": "工件",
            },
        )

    async def test_release_write_create_uses_version_as_name(self, monkeypatch):
        await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.release_service",
            singleton="ontology_release_service",
            method="create_release",
            gateway_call=lambda: tool_gateway.release_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="create", payload={"version": "v2"},
            ),
            expected={
                "permission": "ontology:release:write",
                "operation_type": "创建发布版本",
                "resource_type": "release",
                "resource_name": "v2",
            },
        )

    async def test_shared_library_write_import(self, monkeypatch):
        seen = await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.shared_library_service",
            singleton="ontology_shared_library_service",
            method="import_into",
            gateway_call=lambda: tool_gateway.shared_library_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                entry_id="e9",
            ),
            expected={
                "permission": "ontology:shared-library:write",
                "operation_type": "导入共享库条目",
                "resource_type": "sharedLibraryEntry",
                "resource_name": "e9",
                "resource_id": "e9",
            },
        )
        assert seen["args"] == (TENANT, APP, "e9")

    async def test_job_write_submit_passes_user(self, monkeypatch):
        seen = await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.job_service",
            singleton="ontology_job_service",
            method="submit_job",
            gateway_call=lambda: tool_gateway.job_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="submit", job_type="import", params={"k": 1},
            ),
            expected={
                "permission": "ontology:job:write",
                "operation_type": "提交任务",
                "resource_type": "job",
                "resource_name": "import",
            },
        )
        assert seen["args"][1:] == (APP, "import", {"k": 1}, USER)

    async def test_job_write_cancel(self, monkeypatch):
        seen = await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.job_service",
            singleton="ontology_job_service",
            method="cancel_job",
            gateway_call=lambda: tool_gateway.job_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="cancel", entity_id="j1",
            ),
            expected={
                "operation_type": "取消任务",
                "resource_type": "job",
                "resource_name": "j1",
                "resource_id": "j1",
            },
        )
        assert seen["args"][1:] == ("j1", APP)

    async def test_job_write_retry_passes_user(self, monkeypatch):
        seen = await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.job_service",
            singleton="ontology_job_service",
            method="retry_job",
            gateway_call=lambda: tool_gateway.job_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="retry", entity_id="j1",
            ),
            expected={
                "operation_type": "重试任务",
                "resource_type": "job",
                "resource_name": "j1",
                "resource_id": "j1",
            },
        )
        assert seen["args"][1:] == ("j1", USER, APP)

    async def test_shacl_write_uses_target_graph_as_name(self, monkeypatch):
        await self._run(
            monkeypatch,
            module_path="ontology.services.workspace.shacl_service",
            singleton="ontology_shacl_service",
            method="validate_and_record",
            gateway_call=lambda: tool_gateway.shacl_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                payload={"targetGraph": "g1"},
            ),
            expected={
                "permission": "ontology:compliance:write",
                "operation_type": "SHACL 校验",
                "resource_type": "shaclValidation",
                "resource_name": "g1",
            },
        )


@pytest.mark.unit
@pytest.mark.asyncio
class TestWriteFaceNoAudit:
    """免审面：动作执行但审计不落库"""

    async def _assert_no_audit(self, monkeypatch, *, module_path, singleton,
                               method, gateway_call):
        seen = {}

        async def impl(*args, **kwargs):
            seen["called"] = True
            return {"ok": True}

        async def fake_perm(session, user_id, permission):
            return True

        _patch_service_method(monkeypatch, module_path, singleton, method, impl)
        import iam.services as iam_services

        monkeypatch.setattr(
            iam_services.permission_check_service, "has_permission", fake_perm
        )
        calls = _patch_audit(monkeypatch)
        result = await gateway_call()
        assert result == {"ok": True}
        assert seen["called"] is True
        assert calls == []

    async def test_mapping_suggest_skips_audit(self, monkeypatch):
        await self._assert_no_audit(
            monkeypatch,
            module_path="ontology.services.workspace.mapping_service",
            singleton="ontology_mapping_service",
            method="suggest_mappings",
            gateway_call=lambda: tool_gateway.mapping_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="suggest", payload={"name": "s"},
            ),
        )

    async def test_rule_dry_run_skips_audit(self, monkeypatch):
        await self._assert_no_audit(
            monkeypatch,
            module_path="ontology.services.workspace.rule_service",
            singleton="ontology_rule_service",
            method="dry_run",
            gateway_call=lambda: tool_gateway.rule_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="dry_run", entity_id="r1", limit=50,
            ),
        )

    async def test_release_validate_skips_audit(self, monkeypatch):
        await self._assert_no_audit(
            monkeypatch,
            module_path="ontology.services.workspace.release_service",
            singleton="ontology_release_service",
            method="validate_release",
            gateway_call=lambda: tool_gateway.release_write(
                StubSession(), tenant_id=TENANT, user_id=USER, application=APP,
                action="validate", entity_id="rel1",
            ),
        )


@pytest.mark.unit
@pytest.mark.asyncio
class TestActionValidation:
    async def test_invalid_write_action_rejected(self):
        with pytest.raises(EntityValidationError):
            await tool_gateway.model_write(
                StubSession(), tenant_id=TENANT, user_id=USER,
                application=APP, action="bogus", payload={},
            )

    async def test_write_audits_within_projection(self, monkeypatch):
        """审计与动作同投影：记录的 actor 来自投影后的 tenant/user"""
        seen: dict = {}

        async def impl(payload, session):
            return {"ok": True}

        async def fake_perm(session, user_id, permission):
            seen["perm_user"] = user_id
            return True

        _patch_service_method(
            monkeypatch,
            "ontology.services.workspace.model_service",
            "ontology_model_service",
            "create_class",
            impl,
        )
        import iam.services as iam_services

        monkeypatch.setattr(
            iam_services.permission_check_service, "has_permission", fake_perm
        )

        async def fake_audit(session, **kwargs):
            seen["audit_ctx"] = (
                get_context().tenant_id,
                get_context().user_id,
            )

        monkeypatch.setattr(
            "ontology.controllers.inner.tool_auth.record_tool_audit", fake_audit
        )
        await tool_gateway.model_write(
            StubSession(), tenant_id=TENANT, user_id=USER,
            application=APP, action="class_create", payload={"name": "x"},
        )
        assert seen["perm_user"] == USER
        assert seen["audit_ctx"] == (TENANT, USER)
