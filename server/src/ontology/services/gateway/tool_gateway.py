"""ai 工具面网关（批 A1：服务共用化统一编排层）

ai builtin 工具族、inner 共享写面与 PAT 写面的统一编排点（蓝本
ai/services/tool_assembly/builtin_tools/ontology_tools.py 迁移）：

- 读面：租户与用户投影（``user_id=None`` 显式清空 = 租户级可读）+ 应用
  上下文（workspace 族包 app_scope；catalog 8 读投影但不包应用上下文；
  ``rdf_validate`` 为纯函数，无投影无应用上下文）。
- 写面：IAM 权限门（fail-closed，``ForbiddenError``）→ 投影 → 应用上下文
  → 领域动作 → 业务审计（免审面：mapping suggest / rule dry_run /
  release validate / rdf_validate）。
- 领域异常（EntityNotFound/EntityValidation/EntityConflict）原样透传，
  归一翻译由消费方（framework client / ai 错误映射）负责。

身份来源为显式参数（tenant_id 必填，写面 user_id 必填），不再依赖
调用链上游隐式压栈，保证 HTTP inner 面与进程内直调双形态同语义。
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Callable

from framework.common.exceptions import ForbiddenError
from ontology.common.exceptions import EntityValidationError

_DEFAULT_APPLICATION = "default"


@contextmanager
def _acting_as(tenant_id: str, user_id: str | None):
    """租户与用户投影：原地改写请求上下文，finally 恢复

    TenantContext 与 framework.common.ctx 共享同一 Context（tenant_id
    同字段），单点投影即同时完成租户压栈；user_id=None 显式清空表达
    租户级可读语义。
    """
    from framework.common.ctx import get_context

    ctx = get_context()
    previous_tenant, previous_user = ctx.tenant_id, ctx.user_id
    ctx.tenant_id, ctx.user_id = tenant_id, user_id
    try:
        yield
    finally:
        ctx.tenant_id, ctx.user_id = previous_tenant, previous_user


def _app_scope(application: str):
    """请求级当前应用上下文（workspace 服务 _graph() 感知，finally 复位）"""
    from ontology.controllers.inner.tool_auth import app_scope

    return app_scope(application)


def _require_action(action: str, allowed: tuple[str, ...]) -> str:
    if action not in allowed:
        raise EntityValidationError(
            f"不支持的 action: {action}，可选：{', '.join(allowed)}"
        )
    return action


async def _require_write_permission(
    session, user_id: str | None, permission: str
) -> None:
    if not user_id:
        raise ForbiddenError("写操作需用户身份")
    from iam.services import permission_check_service

    if not await permission_check_service.has_permission(session, user_id, permission):
        raise ForbiddenError(f"权限不足: {permission}")


async def _audit(
    session,
    *,
    tenant_id: str,
    user_id: str,
    permission: str,
    operation_type: str,
    resource_type: str,
    resource_name: str,
    resource_id: str | None = None,
    application: str = _DEFAULT_APPLICATION,
) -> None:
    """写成功业务审计（复用 inner 写面同一落库口径）"""
    from ontology.controllers.inner.tool_auth import record_tool_audit

    await record_tool_audit(
        session,
        actor={"tenant_id": tenant_id, "user_id": user_id},
        permission=permission,
        operation_type=operation_type,
        resource_type=resource_type,
        resource_name=resource_name,
        resource_id=resource_id,
        detail={"application": application},
    )


async def _run_read(
    application: str, tenant_id: str, user_id: str | None, action: Callable
):
    """workspace 读编排：投影 + 应用上下文"""
    with _acting_as(tenant_id, user_id):
        async with _app_scope(application):
            return await action()


async def _run_write(
    session,
    application: str,
    tenant_id: str,
    user_id: str,
    *,
    permission: str,
    operation_type: str,
    resource_type: str,
    resource_name: str,
    resource_id: str | None,
    action: Callable,
    audit: bool = True,
):
    """写编排：权限门 → 投影 → 应用上下文 → 动作 → 审计（免审面跳过）"""
    await _require_write_permission(session, user_id, permission)
    with _acting_as(tenant_id, user_id):
        async with _app_scope(application):
            result = await action()
        if audit:
            await _audit(
                session,
                tenant_id=tenant_id,
                user_id=user_id,
                permission=permission,
                operation_type=operation_type,
                resource_type=resource_type,
                resource_name=resource_name,
                resource_id=resource_id,
                application=application,
            )
    return result


class OntologyToolGateway:
    """ai 工具面 20 读 + 10 写统一编排（方法与 ai 工具一一对应）"""

    # ── 读面：catalog 8（投影，不包应用上下文）────────────────────

    async def search_metadata(
        self,
        session,
        *,
        tenant_id: str,
        user_id: str | None = None,
        q: str,
        entity_type: str | None = None,
        limit: int = 10,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.search_metadata(
                session,
                q=q,
                entity_type=entity_type,
                limit=limit,
            )

    async def get_entity_detail(
        self, session, *, tenant_id: str, user_id: str | None = None,
        collection: str, fqn: str,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.get_entity_detail(
                session, collection=collection, fqn=fqn
            )

    async def get_term_detail(
        self, session, *, tenant_id: str, user_id: str | None = None, fqn: str
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.get_term_detail(session, fqn=fqn)

    async def get_lineage_graph(
        self, session, *, tenant_id: str, user_id: str | None = None,
        collection: str, ref: str, direction: str = "both", depth: int = 3,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.get_lineage_graph(
                session, collection=collection, ref=ref,
                direction=direction, depth=depth,
            )

    async def get_entity_quality(
        self, session, *, tenant_id: str, user_id: str | None = None,
        entity_type: str, fqn: str,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.get_entity_quality(
                session, entity_type=entity_type, fqn=fqn
            )

    async def semantic_search(
        self, *, tenant_id: str, user_id: str | None = None,
        q: str, entity_type: str | None = None, limit: int = 10,
        multi_hop: bool = False, max_hops: int = 2,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.semantic_search(
                q=q, entity_type=entity_type, limit=limit,
                multi_hop=multi_hop, max_hops=max_hops,
            )

    async def entity_explain(
        self, *, tenant_id: str, user_id: str | None = None,
        entity: str, limit: int = 20,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.entity_explain(entity=entity, limit=limit)

    async def entity_relationship(
        self, *, tenant_id: str, user_id: str | None = None,
        from_ref: str, to_ref: str, max_hops: int = 2, limit: int = 5,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.entity_relationship(
                from_ref=from_ref, to_ref=to_ref,
                max_hops=max_hops, limit=limit,
            )

    # ── 读面：metric 资产族 3（appliedTo 消费面，投影不包应用上下文）──

    async def get_metric_assets(
        self, session, *, tenant_id: str, user_id: str | None = None,
        ref: str, direction: str | None = None,
        entity_type: str | None = None, limit: int = 20,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.get_metric_assets(
                session, ref=ref, direction=direction,
                entity_type=entity_type, limit=limit,
            )

    async def get_asset_metrics(
        self, session, *, tenant_id: str, user_id: str | None = None,
        collection: str, ref: str,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.get_asset_metrics(
                session, collection=collection, ref=ref
            )

    async def get_metric_health(
        self, session, *, tenant_id: str, user_id: str | None = None, ref: str,
    ) -> dict:
        from ontology.services.agent_tools import agent_tool_service

        with _acting_as(tenant_id, user_id):
            return await agent_tool_service.get_metric_health(session, ref=ref)

    # ── 读面：workspace 11（投影 + 应用上下文）────────────────────

    async def application_read(
        self, session, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, search: str | None = None,
        limit: int = 100, scope: str | None = None, mode: str | None = None,
    ) -> dict:
        from ontology.services.workspace.application_service import (
            ontology_application_service,
        )

        _require_action(action, ("list", "graph"))
        if action == "list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_application_service.list_applications(
                    session, limit=limit, search=search
                ),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_application_service.application_graph(
                session, application,
                scope=scope or "application", mode=mode or "model", limit=limit,
            ),
        )

    async def model_read(
        self, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, search: str | None = None,
        entity_id: str | None = None,
    ) -> dict:
        from ontology.services.workspace.model_service import ontology_model_service

        _require_action(
            action,
            ("summary", "class_list", "class_get", "property_list", "property_get"),
        )

        if action == "summary":
            async def summary():
                return {
                    "classes": await ontology_model_service.list_classes(),
                    "properties": await ontology_model_service.list_properties(),
                }

            return await _run_read(application, tenant_id, user_id, summary)
        if action == "class_list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_model_service.list_classes(search),
            )
        if action == "property_list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_model_service.list_properties(search),
            )
        if action == "class_get":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_model_service.get_class(entity_id),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_model_service.get_property(entity_id),
        )

    async def individual_read(
        self, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, search: str | None = None,
        limit: int = 100, entity_id: str | None = None,
    ) -> dict:
        from ontology.services.workspace.individual_service import (
            ontology_individual_service,
        )

        _require_action(action, ("list", "get"))
        if action == "list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_individual_service.list_individuals(search, limit),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_individual_service.get_individual(entity_id),
        )

    async def concept_read(
        self, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, search: str | None = None,
        limit: int = 100, entity_id: str | None = None,
    ) -> dict:
        from ontology.services.workspace.concept_service import (
            ontology_concept_scheme_service,
            ontology_concept_service,
        )

        _require_action(
            action, ("scheme_list", "scheme_get", "concept_list", "concept_get")
        )
        if action == "scheme_list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_concept_scheme_service.list_schemes(search),
            )
        if action == "scheme_get":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_concept_scheme_service.get_scheme(entity_id),
            )
        if action == "concept_list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_concept_service.list_concepts(search, limit),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_concept_service.get_concept(entity_id),
        )

    async def mapping_read(
        self, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, search: str | None = None,
        entity_id: str | None = None,
    ) -> dict:
        from ontology.services.workspace.mapping_service import ontology_mapping_service

        _require_action(action, ("list", "get"))
        if action == "list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_mapping_service.list_mappings(search),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_mapping_service.get_mapping(entity_id),
        )

    async def rule_read(
        self, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, search: str | None = None,
        entity_id: str | None = None,
    ) -> dict:
        from ontology.services.workspace.rule_service import ontology_rule_service

        _require_action(action, ("list", "get"))
        if action == "list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_rule_service.list_rules(search),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_rule_service.get_rule(entity_id),
        )

    async def release_read(
        self, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, entity_id: str | None = None,
        limit: int = 200,
    ) -> dict:
        from ontology.services.workspace.release_service import ontology_release_service

        _require_action(action, ("list", "get", "diff"))
        if action == "list":
            return await _run_read(
                application, tenant_id, user_id,
                ontology_release_service.list_releases,
            )
        if action == "get":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_release_service.get_release(entity_id),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_release_service.diff_release(entity_id, limit),
        )

    async def shared_library_read(
        self, *, tenant_id: str, user_id: str | None = None, application: str
    ) -> dict:
        from ontology.services.workspace.shared_library_service import (
            ontology_shared_library_service,
        )

        entries = await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_shared_library_service.list_entries(tenant_id=tenant_id),
        )
        return {"data": entries}

    async def artifact_read(
        self, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, entity_id: str | None = None,
        version: int = 0,
    ) -> dict:
        from ontology.services.workspace.artifact_service import ontology_artifact_service

        _require_action(action, ("list", "get", "history", "version"))
        if action == "list":
            return await _run_read(
                application, tenant_id, user_id,
                ontology_artifact_service.list_artifacts,
            )
        if action == "get":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_artifact_service.get_artifact(entity_id),
            )
        if action == "history":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_artifact_service.list_history(entity_id),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_artifact_service.get_version(entity_id, version),
        )

    async def job_read(
        self, session, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, status: str | None = None,
        limit: int = 50, entity_id: str | None = None,
    ) -> dict:
        from ontology.services.workspace.job_service import ontology_job_service

        _require_action(action, ("list", "get"))
        if action == "list":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_job_service.list_jobs(
                    session, application_name=application, status=status, limit=limit
                ),
            )
        return await _run_read(
            application, tenant_id, user_id,
            lambda: ontology_job_service.get_job(session, entity_id, application),
        )

    async def shacl_read(
        self, *, tenant_id: str, user_id: str | None = None,
        application: str, action: str, limit: int = 50,
        entity_id: str | None = None,
    ) -> dict:
        from ontology.services.workspace.shacl_service import ontology_shacl_service

        _require_action(action, ("history", "history_get", "quality_report"))
        if action == "history":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_shacl_service.history_list(limit),
            )
        if action == "history_get":
            return await _run_read(
                application, tenant_id, user_id,
                lambda: ontology_shacl_service.history_get(entity_id),
            )
        return await _run_read(
            application, tenant_id, user_id, ontology_shacl_service.quality_report
        )

    # ── 读面：rdf 校验（纯函数，无投影无应用上下文）────────────────

    async def rdf_validate(
        self, *, content: str, format: str | None = None,
        require_ontology_declaration: bool = False,
    ) -> dict:
        from ontology.services.workspace.compliance_service import validate_rdf

        return validate_rdf(
            content, format, require_ontology_declaration=require_ontology_declaration
        )

    # ── 写面：10 族 ────────────────────────────────────────────────

    async def model_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        action: str, entity_id: str | None = None, payload: dict | None = None,
    ) -> dict:
        from ontology.services.workspace.model_service import ontology_model_service

        _require_action(
            action,
            (
                "class_create", "class_update", "class_delete",
                "property_create", "property_update", "property_delete",
            ),
        )
        payload = payload or {}

        if action == "class_create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:model:write", operation_type="创建类",
                resource_type="workspaceClass",
                resource_name=str(payload.get("name") or ""), resource_id=None,
                action=lambda: ontology_model_service.create_class(payload, session),
            )
        if action == "class_update":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:model:write", operation_type="更新类",
                resource_type="workspaceClass",
                resource_name=str(payload.get("name") or entity_id),
                resource_id=entity_id,
                action=lambda: ontology_model_service.update_class(
                    entity_id, payload, session
                ),
            )
        if action == "class_delete":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:model:write", operation_type="删除类",
                resource_type="workspaceClass",
                resource_name=entity_id, resource_id=entity_id,
                action=lambda: ontology_model_service.delete_class(entity_id),
            )
        if action == "property_create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:model:write", operation_type="创建属性",
                resource_type="workspaceProperty",
                resource_name=str(payload.get("name") or ""), resource_id=None,
                action=lambda: ontology_model_service.create_property(payload, session),
            )
        if action == "property_update":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:model:write", operation_type="更新属性",
                resource_type="workspaceProperty",
                resource_name=str(payload.get("name") or entity_id),
                resource_id=entity_id,
                action=lambda: ontology_model_service.update_property(
                    entity_id, payload, session
                ),
            )
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:model:write", operation_type="删除属性",
            resource_type="workspaceProperty",
            resource_name=entity_id, resource_id=entity_id,
            action=lambda: ontology_model_service.delete_property(entity_id),
        )

    async def individual_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        action: str, entity_id: str | None = None, payload: dict | None = None,
    ) -> dict:
        from ontology.services.workspace.individual_service import (
            ontology_individual_service,
        )

        _require_action(action, ("create", "update", "delete", "generate"))
        payload = payload or {}

        if action == "create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:individual:write", operation_type="创建实例",
                resource_type="workspaceIndividual",
                resource_name=str(payload.get("name") or ""), resource_id=None,
                action=lambda: ontology_individual_service.create_individual(payload),
            )
        if action == "generate":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:individual:write", operation_type="批量生成实例",
                resource_type="workspaceIndividual",
                resource_name=str(payload.get("class") or "generate"), resource_id=None,
                action=lambda: ontology_individual_service.generate_individuals(payload),
            )
        if action == "update":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:individual:write", operation_type="更新实例",
                resource_type="workspaceIndividual",
                resource_name=str(payload.get("name") or entity_id),
                resource_id=entity_id,
                action=lambda: ontology_individual_service.update_individual(
                    entity_id, payload
                ),
            )
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:individual:write", operation_type="删除实例",
            resource_type="workspaceIndividual",
            resource_name=entity_id, resource_id=entity_id,
            action=lambda: ontology_individual_service.delete_individual(entity_id),
        )

    async def concept_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        action: str, entity_id: str | None = None, payload: dict | None = None,
    ) -> dict:
        from ontology.services.workspace.concept_service import (
            ontology_concept_scheme_service,
            ontology_concept_service,
        )

        _require_action(
            action,
            (
                "scheme_create", "scheme_update", "scheme_delete",
                "concept_create", "concept_update", "concept_delete",
            ),
        )
        payload = payload or {}

        if action == "scheme_create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:skos:write", operation_type="创建概念体系",
                resource_type="conceptScheme",
                resource_name=str(payload.get("name") or ""), resource_id=None,
                action=lambda: ontology_concept_scheme_service.create_scheme(payload),
            )
        if action == "scheme_update":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:skos:write", operation_type="更新概念体系",
                resource_type="conceptScheme",
                resource_name=str(payload.get("name") or entity_id),
                resource_id=entity_id,
                action=lambda: ontology_concept_scheme_service.update_scheme(
                    entity_id, payload
                ),
            )
        if action == "scheme_delete":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:skos:write", operation_type="删除概念体系",
                resource_type="conceptScheme",
                resource_name=entity_id, resource_id=entity_id,
                action=lambda: ontology_concept_scheme_service.delete_scheme(entity_id),
            )
        if action == "concept_create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:skos:write", operation_type="创建概念",
                resource_type="concept",
                resource_name=str(payload.get("name") or ""), resource_id=None,
                action=lambda: ontology_concept_service.create_concept(payload),
            )
        if action == "concept_update":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:skos:write", operation_type="更新概念",
                resource_type="concept",
                resource_name=str(payload.get("name") or entity_id),
                resource_id=entity_id,
                action=lambda: ontology_concept_service.update_concept(
                    entity_id, payload
                ),
            )
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:skos:write", operation_type="删除概念",
            resource_type="concept",
            resource_name=entity_id, resource_id=entity_id,
            action=lambda: ontology_concept_service.delete_concept(entity_id),
        )

    async def mapping_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        action: str, entity_id: str | None = None, payload: dict | None = None,
    ) -> dict:
        from ontology.services.workspace.mapping_service import ontology_mapping_service

        _require_action(action, ("create", "update", "delete", "suggest"))
        payload = payload or {}

        if action == "create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:mapping:write", operation_type="创建映射",
                resource_type="mapping",
                resource_name=str(payload.get("name") or ""), resource_id=None,
                action=lambda: ontology_mapping_service.create_mapping(payload),
            )
        if action == "suggest":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:mapping:write", operation_type="映射推荐",
                resource_type="mapping",
                resource_name=str(payload.get("name") or "suggestion"),
                resource_id=None,
                action=lambda: ontology_mapping_service.suggest_mappings(
                    session, payload
                ),
                audit=False,
            )
        if action == "update":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:mapping:write", operation_type="更新映射",
                resource_type="mapping",
                resource_name=str(payload.get("name") or entity_id),
                resource_id=entity_id,
                action=lambda: ontology_mapping_service.update_mapping(
                    entity_id, payload
                ),
            )
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:mapping:write", operation_type="删除映射",
            resource_type="mapping",
            resource_name=entity_id, resource_id=entity_id,
            action=lambda: ontology_mapping_service.delete_mapping(entity_id),
        )

    async def rule_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        action: str, entity_id: str | None = None, payload: dict | None = None,
        limit: int = 100,
    ) -> dict:
        from ontology.services.workspace.rule_service import ontology_rule_service

        _require_action(action, ("create", "update", "delete", "dry_run", "execute"))
        payload = payload or {}

        if action == "create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:rule:write", operation_type="创建规则",
                resource_type="rule",
                resource_name=str(payload.get("name") or ""), resource_id=None,
                action=lambda: ontology_rule_service.create_rule(payload),
            )
        if action == "update":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:rule:write", operation_type="更新规则",
                resource_type="rule",
                resource_name=str(payload.get("name") or entity_id),
                resource_id=entity_id,
                action=lambda: ontology_rule_service.update_rule(entity_id, payload),
            )
        if action == "delete":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:rule:write", operation_type="删除规则",
                resource_type="rule", resource_name=entity_id, resource_id=entity_id,
                action=lambda: ontology_rule_service.delete_rule(entity_id),
            )
        if action == "dry_run":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:rule:write", operation_type="规则试运行",
                resource_type="rule", resource_name=entity_id, resource_id=entity_id,
                action=lambda: ontology_rule_service.dry_run(entity_id, limit),
                audit=False,
            )
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:rule:write", operation_type="执行规则",
            resource_type="rule", resource_name=entity_id, resource_id=entity_id,
            action=lambda: ontology_rule_service.execute_rule(entity_id, None),
        )

    async def artifact_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        action: str, entity_id: str | None = None, payload: dict | None = None,
    ) -> dict:
        from ontology.services.workspace.artifact_service import ontology_artifact_service

        _require_action(action, ("create", "update", "delete"))
        payload = payload or {}

        if action == "create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:artifact:write", operation_type="创建工作区工件",
                resource_type="artifact",
                resource_name=str(payload.get("name") or ""), resource_id=None,
                action=lambda: ontology_artifact_service.create_artifact(payload),
            )
        if action == "update":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:artifact:write", operation_type="更新工作区工件",
                resource_type="artifact",
                resource_name=str(payload.get("name") or entity_id),
                resource_id=entity_id,
                action=lambda: ontology_artifact_service.update_artifact(
                    entity_id, payload
                ),
            )
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:artifact:write", operation_type="删除工作区工件",
            resource_type="artifact", resource_name=entity_id, resource_id=entity_id,
            action=lambda: ontology_artifact_service.delete_artifact(entity_id),
        )

    async def release_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        action: str, entity_id: str | None = None, payload: dict | None = None,
    ) -> dict:
        from ontology.services.workspace.release_service import ontology_release_service

        _require_action(
            action, ("create", "approve", "validate", "publish", "rollback", "delete")
        )
        payload = payload or {}

        if action == "create":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:release:write", operation_type="创建发布版本",
                resource_type="release",
                resource_name=str(payload.get("version") or ""), resource_id=None,
                action=lambda: ontology_release_service.create_release(payload),
            )
        if action == "approve":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:release:write", operation_type="审批发布版本",
                resource_type="release", resource_name=entity_id,
                resource_id=entity_id,
                action=lambda: ontology_release_service.approve_release(
                    entity_id, payload
                ),
            )
        if action == "validate":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:release:write", operation_type="校验发布",
                resource_type="release", resource_name=entity_id,
                resource_id=entity_id,
                action=lambda: ontology_release_service.validate_release(entity_id),
                audit=False,
            )
        if action == "publish":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:release:write", operation_type="发布版本",
                resource_type="release", resource_name=entity_id,
                resource_id=entity_id,
                action=lambda: ontology_release_service.publish_release(entity_id),
            )
        if action == "rollback":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:release:write", operation_type="回滚版本",
                resource_type="release", resource_name=entity_id,
                resource_id=entity_id,
                action=lambda: ontology_release_service.rollback_release(entity_id),
            )
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:release:write", operation_type="删除发布版本",
            resource_type="release", resource_name=entity_id, resource_id=entity_id,
            action=lambda: ontology_release_service.delete_release(entity_id),
        )

    async def shared_library_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        entry_id: str,
    ) -> dict:
        from ontology.services.workspace.shared_library_service import (
            ontology_shared_library_service,
        )

        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:shared-library:write", operation_type="导入共享库条目",
            resource_type="sharedLibraryEntry", resource_name=entry_id,
            resource_id=entry_id,
            action=lambda: ontology_shared_library_service.import_into(
                tenant_id, application, entry_id
            ),
        )

    async def job_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        action: str, job_type: str | None = None, params: dict | None = None,
        entity_id: str | None = None,
    ) -> dict:
        from ontology.services.workspace.job_service import ontology_job_service

        _require_action(action, ("submit", "cancel", "retry"))

        if action == "submit":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:job:write", operation_type="提交任务",
                resource_type="job", resource_name=job_type, resource_id=None,
                action=lambda: ontology_job_service.submit_job(
                    session, application, job_type, params or {}, user_id or ""
                ),
            )
        if action == "cancel":
            return await _run_write(
                session, application, tenant_id, user_id,
                permission="ontology:job:write", operation_type="取消任务",
                resource_type="job", resource_name=entity_id, resource_id=entity_id,
                action=lambda: ontology_job_service.cancel_job(
                    session, entity_id, application
                ),
            )
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:job:write", operation_type="重试任务",
            resource_type="job", resource_name=entity_id, resource_id=entity_id,
            action=lambda: ontology_job_service.retry_job(
                session, entity_id, user_id, application
            ),
        )

    async def shacl_write(
        self, session, *, tenant_id: str, user_id: str, application: str,
        payload: dict | None = None,
    ) -> dict:
        from ontology.services.workspace.shacl_service import ontology_shacl_service

        payload = payload or {}
        return await _run_write(
            session, application, tenant_id, user_id,
            permission="ontology:compliance:write", operation_type="SHACL 校验",
            resource_type="shaclValidation",
            resource_name=str(payload.get("targetGraph") or application),
            resource_id=None,
            action=lambda: ontology_shacl_service.validate_and_record(payload),
        )


tool_gateway = OntologyToolGateway()
