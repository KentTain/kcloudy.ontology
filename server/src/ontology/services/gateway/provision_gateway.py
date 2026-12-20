"""provision 原语网关（批 A2：hr/mi 资产投放统一原语面）

hr provision 与 mi 采集编排的实体/服务/资产/域/术语/单位/指标读写
原语收口：spec_key 字符串键解析（消费方契约不暴露 SPEC 对象）、
TenantContext 压栈（原语自洽，不依赖调用链上游压栈）、OM camelCase
dict 返回契约（entity_to_om_dict）。领域异常透传，由 client/消费方归一。
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from ontology.common.exceptions import (
    EntitySpecNotFoundError,
    EntityValidationError,
    OntologyWorkspaceUnavailableError,
)
from ontology.registry import EntitySpec


@asynccontextmanager
async def _tenant_scope(tenant_id: str) -> AsyncIterator[None]:
    """原语级租户压栈：finally 恢复（上游已压同值则恢复为等价态）"""
    from framework.tenant.context import TenantContext

    previous = TenantContext.get_tenant_id()
    TenantContext.set_tenant_id(tenant_id)
    try:
        yield
    finally:
        if previous is None:
            TenantContext.clear()
        else:
            TenantContext.set_tenant_id(previous)


@asynccontextmanager
async def _application_scope(application: str):
    """原语级应用压栈：工作区图按「租户+应用」派生（token 复位）"""
    from ontology.services.workspace.graph_naming import CURRENT_APPLICATION

    token = CURRENT_APPLICATION.set(application)
    try:
        yield
    finally:
        CURRENT_APPLICATION.reset(token)


def _require_application(body: dict) -> str:
    """工作区原语 body.application 校验（应用名先验，缺省 default 不适用预置语义）"""
    application = str(body.get("application") or "").strip()
    if not application:
        raise EntityValidationError("参数 application 必填：工作区预置须指定目标本体应用")
    return application


async def _workspace_call(factory):
    """工作区原语统一执行：Fuseki 连接失败翻译为 OntologyWorkspaceUnavailableError"""
    import httpx

    try:
        return await factory()
    except httpx.HTTPError as exc:
        raise OntologyWorkspaceUnavailableError(f"工作区图存储不可用: {exc}") from exc


def _resolve_spec(spec_key: str) -> EntitySpec:
    """entities 注册表键字符串 → EntitySpec（未知键 fail-loud → 404）"""
    from framework.entity.registry import ENTITY_REGISTRY

    spec = ENTITY_REGISTRY.get(spec_key)
    if spec is None:
        raise EntitySpecNotFoundError(f"未知实体类型: {spec_key}")
    return spec


def _to_om_dict(entity) -> dict:
    from ontology.services.entity.entity_serializer import entity_to_om_dict

    return entity_to_om_dict(entity)


def _unit_to_dict(unit) -> dict:
    """单位轻量投影（OmCustomUnit 非 OntologyEntityBase，无 version/deleted）"""
    return {
        "id": unit.id,
        "name": unit.name,
        "displayName": unit.display_name,
        "payload": unit.payload or {},
    }


class OntologyProvisionGateway:
    """供应面 23 原语（与 framework client / inner 原语面同名同参）"""

    # ── 通用实体原语（spec_key 驱动）───────────────────────────────

    async def entity_get_by_fqn(
        self, session, *, tenant_id: str, spec_key: str, fqn: str
    ) -> dict | None:
        from ontology.services.entity.entity_repository import EntityRepository

        async with _tenant_scope(tenant_id):
            entity = await EntityRepository(_resolve_spec(spec_key)).get_by_fqn(
                session, fqn
            )
        return _to_om_dict(entity) if entity is not None else None

    async def entity_get_by_fqns(
        self, session, *, tenant_id: str, spec_key: str, fqns: list[str],
        include_deleted: bool = False,
    ) -> list[dict]:
        from ontology.services.entity.entity_repository import EntityRepository

        async with _tenant_scope(tenant_id):
            entities = await EntityRepository(_resolve_spec(spec_key)).get_by_fqns(
                session, fqns, include_deleted=include_deleted
            )
        return [_to_om_dict(entity) for entity in entities]

    async def entity_get_by_id(
        self, session, *, tenant_id: str, spec_key: str, entity_id: str,
        include_deleted: bool = False,
    ) -> dict | None:
        from ontology.services.entity.entity_repository import EntityRepository

        async with _tenant_scope(tenant_id):
            entity = await EntityRepository(_resolve_spec(spec_key)).get_by_id(
                session, entity_id, include_deleted=include_deleted
            )
        return _to_om_dict(entity) if entity is not None else None

    async def entity_create(
        self, session, *, tenant_id: str, spec_key: str, name: str, payload: dict
    ) -> dict:
        from ontology.services.entity.entity_repository import EntityRepository

        async with _tenant_scope(tenant_id):
            entity = await EntityRepository(_resolve_spec(spec_key)).create(
                session, name=name, payload=payload
            )
        return _to_om_dict(entity)

    async def entity_patch(
        self, session, *, tenant_id: str, spec_key: str, entity_id: str,
        ops: list[dict],
    ) -> dict:
        from ontology.services.entity.entity_repository import EntityRepository

        async with _tenant_scope(tenant_id):
            entity = await EntityRepository(_resolve_spec(spec_key)).patch_entity(
                session, entity_id, ops
            )
        return _to_om_dict(entity)

    async def entity_update_payload(
        self, session, *, tenant_id: str, spec_key: str, entity_id: str,
        payload: dict,
    ) -> dict:
        from ontology.services.entity.entity_repository import EntityRepository

        async with _tenant_scope(tenant_id):
            entity = await EntityRepository(_resolve_spec(spec_key)).update_entity(
                session, entity_id, payload=payload
            )
        return _to_om_dict(entity)

    # ── 六域服务原语 ──────────────────────────────────────────────

    async def service_create(
        self, session, *, tenant_id: str, service_type: str, body: dict
    ) -> dict:
        from framework.clients.metadata_ingestion_client import (
            get_metadata_ingestion_client,
        )

        async with _tenant_scope(tenant_id):
            entity = await get_metadata_ingestion_client().service_create(
                session, service_type=service_type, body=body
            )
        return _to_om_dict(entity)

    async def asset_create(
        self, session, *, tenant_id: str, asset_type: str, body: dict
    ) -> dict:
        from ontology.services.asset.asset_service import asset_service

        async with _tenant_scope(tenant_id):
            entity = await asset_service.create_asset(asset_type, session, body)
        return _to_om_dict(entity)

    async def domain_create(
        self, session, *, tenant_id: str, body: dict
    ) -> dict:
        from ontology.services.domain.domain_service import domain_service

        async with _tenant_scope(tenant_id):
            entity = await domain_service.create_domain(session, body)
        return _to_om_dict(entity)

    async def domain_bulk_add_assets(
        self, session, *, tenant_id: str, domain_name: str, assets: list[dict]
    ) -> dict:
        from ontology.services.domain.domain_service import domain_service

        async with _tenant_scope(tenant_id):
            return await domain_service.bulk_add_assets(
                session, "domain", domain_name, assets
            )

    async def term_create(
        self, session, *, tenant_id: str, body: dict
    ) -> dict:
        from ontology.services.glossary.glossary_service import glossary_term_service

        async with _tenant_scope(tenant_id):
            entity = await glossary_term_service.create_term(session, body)
        return _to_om_dict(entity)

    async def unit_get(
        self, session, *, tenant_id: str, name: str
    ) -> dict | None:
        from ontology.services.metric.custom_unit_service import custom_unit_service

        async with _tenant_scope(tenant_id):
            unit = await custom_unit_service.get_unit(session, name)
        return _unit_to_dict(unit) if unit is not None else None

    async def unit_create(
        self, session, *, tenant_id: str, body: dict
    ) -> dict:
        from ontology.services.metric.custom_unit_service import custom_unit_service

        async with _tenant_scope(tenant_id):
            unit = await custom_unit_service.create_unit(session, body)
        return _unit_to_dict(unit)

    async def metric_create(
        self, session, *, tenant_id: str, body: dict
    ) -> dict:
        from ontology.services.metric.metric_service import metric_service

        async with _tenant_scope(tenant_id):
            entity = await metric_service.create_metric(session, body)
        return _to_om_dict(entity)

    # ── 分类挂载与数据产品原语 ────────────────────────────────────

    async def tag_apply(
        self, session, *, tenant_id: str, collection: str,
        entity_fqn: str, tag_fqn: str,
    ) -> dict:
        from ontology.services.classification.tag_application_service import (
            tag_application_service,
        )

        async with _tenant_scope(tenant_id):
            entity = await tag_application_service.apply_tag(
                session, collection, entity_fqn, tag_fqn
            )
        return _to_om_dict(entity)

    async def tag_remove(
        self, session, *, tenant_id: str, collection: str,
        entity_fqn: str, tag_fqn: str,
    ) -> dict:
        from ontology.services.classification.tag_application_service import (
            tag_application_service,
        )

        async with _tenant_scope(tenant_id):
            entity = await tag_application_service.remove_tag(
                session, collection, entity_fqn, tag_fqn
            )
        return _to_om_dict(entity)

    async def data_product_create(
        self, session, *, tenant_id: str, body: dict
    ) -> dict:
        from ontology.services.domain.domain_service import domain_service

        async with _tenant_scope(tenant_id):
            entity = await domain_service.create_data_product(session, body)
        return _to_om_dict(entity)

    # ── 本体应用与工作区预置原语 ──────────────────────────────────

    async def application_ensure(self, session, *, tenant_id: str, body: dict) -> dict:
        """幂等创建本体应用（name 已存在原样返回，config 不覆盖）；纯 PG 不依赖 Fuseki"""
        from ontology.common.exceptions import EntityNotFoundError
        from ontology.services.workspace.application_service import (
            ontology_application_service,
        )

        name = str(body.get("name") or "").strip()
        if not name:
            raise EntityValidationError("参数 name 必填")
        async with _tenant_scope(tenant_id):
            try:
                return await ontology_application_service.get_application(session, name)
            except EntityNotFoundError:
                return await ontology_application_service.create_application(
                    session, body, user_id=None
                )

    async def model_ensure(self, session, *, tenant_id: str, body: dict) -> dict:
        """幂等批量建模：类/属性按 om:name 判重跳过（只建不更），返回 name→URI 映射供引用链构造"""
        from ontology.services.workspace.model_service import ontology_model_service

        application = _require_application(body)
        classes = body.get("classes") or []
        properties = body.get("properties") or []
        if not isinstance(classes, list) or not isinstance(properties, list):
            raise EntityValidationError("参数 classes/properties 必须为数组")
        async with _tenant_scope(tenant_id), _application_scope(application):
            result = await _workspace_call(
                lambda: self._model_ensure(ontology_model_service, session, classes, properties)
            )
        return result

    async def _model_ensure(self, model_service, session, classes: list, properties: list) -> dict:
        """类/属性 om:name → 主体 URI 映射随结果返回：类资源 URI 为 UUID4 生成，
        引用方（domain/range、映射目标、实例 class、规则 SPARQL）必须持真实 URI 才能成链"""
        from ontology.services.workspace.model_service import RESOURCE_BASE

        class_uris = {
            c["name"]: c["uri"] for c in await model_service.list_classes()
        }
        property_uris = {
            p["name"]: p["uri"] for p in await model_service.list_properties()
        }
        classes_created = classes_skipped = properties_created = properties_skipped = 0
        for item in classes:
            name = str(item.get("name") or "").strip()
            if name in class_uris:
                classes_skipped += 1
                continue
            created = await model_service.create_class(item, session=session)
            class_uris[name] = RESOURCE_BASE + created["id"]
            classes_created += 1
        for item in properties:
            name = str(item.get("name") or "").strip()
            if name in property_uris:
                properties_skipped += 1
                continue
            created = await model_service.create_property(item, session=session)
            property_uris[name] = RESOURCE_BASE + created["id"]
            properties_created += 1
        return {
            "classesCreated": classes_created,
            "classesSkipped": classes_skipped,
            "propertiesCreated": properties_created,
            "propertiesSkipped": properties_skipped,
            "classUris": class_uris,
            "propertyUris": property_uris,
        }

    async def skos_ensure(self, session, *, tenant_id: str, body: dict) -> dict:
        """幂等 SKOS 预置：薄壳 import_from_glossary（确定性 id 删旧插新）"""
        from ontology.services.workspace.concept_service import ontology_concept_service

        application = _require_application(body)
        async with _tenant_scope(tenant_id), _application_scope(application):
            return await _workspace_call(
                lambda: ontology_concept_service.import_from_glossary(body)
            )

    async def mapping_ensure(self, session, *, tenant_id: str, body: dict) -> dict:
        """幂等批量映射：按 (sourceField, targetProperty) 判重；属性须已由 model_ensure 建好"""
        from ontology.services.workspace.mapping_service import ontology_mapping_service
        from ontology.services.workspace.model_service import to_reference

        application = _require_application(body)
        mappings = body.get("mappings") or []
        if not isinstance(mappings, list):
            raise EntityValidationError("参数 mappings 必须为数组")
        async with _tenant_scope(tenant_id), _application_scope(application):
            result = await _workspace_call(
                lambda: self._mapping_ensure(
                    ontology_mapping_service, to_reference, mappings
                )
            )
        return result

    async def _mapping_ensure(self, mapping_service, to_reference, mappings: list) -> dict:
        existing = {
            (str(m.get("sourceField") or ""), str(m.get("targetProperty") or ""))
            for m in await mapping_service.list_mappings(limit=1000)
        }
        created = skipped = 0
        for item in mappings:
            source = str(item.get("sourceField") or "").strip()
            target = str(item.get("targetProperty") or "").strip()
            if source and target and (source, to_reference(target)) in existing:
                skipped += 1
                continue
            await mapping_service.create_mapping(item)
            created += 1
        return {"created": created, "skipped": skipped, "total": len(mappings)}

    async def individual_generate(self, session, *, tenant_id: str, body: dict) -> dict:
        """实例批量生成：rows 请求体传入，业务键幂等内置（同步直调，不经异步任务）"""
        from ontology.services.workspace.individual_service import (
            ontology_individual_service,
        )

        application = _require_application(body)
        async with _tenant_scope(tenant_id), _application_scope(application):
            return await _workspace_call(
                lambda: ontology_individual_service.generate_individuals(body)
            )

    async def rule_ensure(self, session, *, tenant_id: str, body: dict) -> dict:
        """幂等批量规则：按 om:name 判重（只建不更保版本稳定）"""
        from ontology.services.workspace.rule_service import ontology_rule_service

        application = _require_application(body)
        rules = body.get("rules") or []
        if not isinstance(rules, list):
            raise EntityValidationError("参数 rules 必须为数组")
        async with _tenant_scope(tenant_id), _application_scope(application):
            result = await _workspace_call(
                lambda: self._rule_ensure(ontology_rule_service, rules)
            )
        return result

    async def _rule_ensure(self, rule_service, rules: list) -> dict:
        existing = {r["name"] for r in await rule_service.list_rules(limit=200)}
        created = skipped = 0
        for item in rules:
            if str(item.get("name") or "").strip() in existing:
                skipped += 1
                continue
            await rule_service.create_rule(item)
            created += 1
        return {"created": created, "skipped": skipped, "total": len(rules)}


    async def glossary_pack_install(self, session, *, tenant_id: str, pack_name: str) -> dict:
        """安装内置本体包（hr-open 初始化自动导入原语；同名 409 零写入）"""
        from ontology.services.glossary.glossary_pack_service import glossary_pack_service

        async with _tenant_scope(tenant_id):
            return await glossary_pack_service.install(session, pack_name)

    async def glossary_pack_summary(self, *, pack_name: str) -> dict:
        """内置包摘要（注册表真源：displayName/description 计数；未知包 404）"""
        from ontology.common.exceptions import EntityNotFoundError
        from ontology.glossary_pack_registry import BUILTIN_PACKS, pack_summary

        pack = BUILTIN_PACKS.get(pack_name)
        if pack is None:
            raise EntityNotFoundError(f"内置本体包不存在: {pack_name}")
        return pack_summary(pack)


provision_gateway = OntologyProvisionGateway()
