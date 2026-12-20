"""ontology inner 原语面（服务共用化批 A6；工作区预置原语 2026-11-19 扩展）

面向 framework client 的 provision 23 原语端点：X-Tenant-Id 必（缺失
400 fail-closed，X-User-Id 可省——原语面无用户权限门无审计，租户隔离
由原语级 TenantContext 压栈承载）；处理器薄壳调 provision_gateway；
spec_key 未知 400（EntitySpecNotFoundError）、领域异常 400/404/409、
工作区图存储不可用 503（OntologyWorkspaceUnavailableError）。
"""

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
    OntologyWorkspaceUnavailableError,
)
from ontology.controllers.inner.shared_controller import SharedIdentity

router = APIRouter()


def require_provision_identity():
    """原语面身份依赖：仅 X-Tenant-Id 必填（缺失 400），无用户权限门"""

    async def _dependency(
        x_tenant_id: str | None = Header(None, alias="X-Tenant-Id"),
    ) -> SharedIdentity:
        if not x_tenant_id or not x_tenant_id.strip():
            raise HTTPException(status_code=400, detail="缺少 X-Tenant-Id 请求头")
        return SharedIdentity(tenant_id=x_tenant_id.strip(), user_id=None)

    return _dependency


def _to_http(exc: Exception) -> HTTPException:
    if isinstance(exc, EntitySpecNotFoundError):
        # 400 而非 404：与直调模式 client 异常翻译归一（SpecNotFound→Validation），
        # 避免 HTTP 模式下 _request_tolerant 把未知 spec_key 吞成 None 走错分支
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, EntityValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, EntityNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, EntityConflictError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, OntologyWorkspaceUnavailableError):
        return HTTPException(status_code=503, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


async def _invoke(action):
    try:
        return await action()
    except (
        EntitySpecNotFoundError,
        EntityValidationError,
        EntityNotFoundError,
        EntityConflictError,
        OntologyWorkspaceUnavailableError,
    ) as exc:
        raise _to_http(exc) from exc


def _gateway():
    from ontology.services.gateway.provision_gateway import provision_gateway

    return provision_gateway


# ---------- 通用实体原语（spec_key 驱动） ----------


@router.get(
    "/entities/{spec_key}/by-fqn",
    tags=["ontology-provision"],
    summary="按 FQN 查实体（未找到 404）。",
)
async def entity_get_by_fqn(
    spec_key: str,
    fqn: str = Query(..., min_length=1, description="实体 FQN"),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    result = await _invoke(
        lambda: _gateway().entity_get_by_fqn(
            session, tenant_id=identity.tenant_id, spec_key=spec_key, fqn=fqn
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail=f"实体不存在: {fqn}")
    return result


@router.get(
    "/entities/{spec_key}/{entity_id}",
    tags=["ontology-provision"],
    summary="按 id 查实体（include_deleted 可查已删；未找到 404）。",
)
async def entity_get_by_id(
    spec_key: str,
    entity_id: str,
    include_deleted: bool = Query(False, description="是否包含已删除实体"),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    result = await _invoke(
        lambda: _gateway().entity_get_by_id(
            session,
            tenant_id=identity.tenant_id,
            spec_key=spec_key,
            entity_id=entity_id,
            include_deleted=include_deleted,
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail=f"实体不存在: {entity_id}")
    return result


@router.post(
    "/entities/{spec_key}/by-fqns",
    tags=["ontology-provision"],
    summary="批量 FQN 查实体（单次 IN，返回命中的 dict 列表）。",
)
async def entity_get_by_fqns(
    spec_key: str,
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict]:
    fqns = body.get("fqns")
    if not isinstance(fqns, list) or not all(isinstance(f, str) for f in fqns):
        raise HTTPException(status_code=400, detail="参数 fqns 必须为字符串数组")
    include_deleted = bool(body.get("include_deleted", False))
    return await _invoke(
        lambda: _gateway().entity_get_by_fqns(
            session, tenant_id=identity.tenant_id, spec_key=spec_key, fqns=fqns,
            include_deleted=include_deleted,
        )
    )


@router.post(
    "/entities/{spec_key}",
    tags=["ontology-provision"],
    summary="创建实体（name 必填；FQN 冲突 409）。",
)
async def entity_create(
    spec_key: str,
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    name = body.get("name")
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(status_code=400, detail="参数 name 必填")
    payload = body.get("payload")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="参数 payload 必须为 JSON 对象")
    return await _invoke(
        lambda: _gateway().entity_create(
            session,
            tenant_id=identity.tenant_id,
            spec_key=spec_key,
            name=name.strip(),
            payload=payload,
        )
    )


@router.put(
    "/entities/{spec_key}/{entity_id}/payload",
    tags=["ontology-provision"],
    summary="整体替换 payload（PUT 语义，版本递增）。",
)
async def entity_update_payload(
    spec_key: str,
    entity_id: str,
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    payload = body.get("payload")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="参数 payload 必须为 JSON 对象")
    return await _invoke(
        lambda: _gateway().entity_update_payload(
            session,
            tenant_id=identity.tenant_id,
            spec_key=spec_key,
            entity_id=entity_id,
            payload=payload,
        )
    )


@router.patch(
    "/entities/{spec_key}/{entity_id}",
    tags=["ontology-provision"],
    summary="JSON Patch 子集更新 payload（原子，任一操作非法实体保持原值）。",
)
async def entity_patch(
    spec_key: str,
    entity_id: str,
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    ops = body.get("ops")
    if not isinstance(ops, list):
        raise HTTPException(status_code=400, detail="参数 ops 必须为数组")
    return await _invoke(
        lambda: _gateway().entity_patch(
            session,
            tenant_id=identity.tenant_id,
            spec_key=spec_key,
            entity_id=entity_id,
            ops=ops,
        )
    )


# ---------- 六域服务原语 ----------


@router.post(
    "/services/{service_type}",
    tags=["ontology-provision"],
    summary="创建服务实体（databaseService/messagingService 等）。",
)
async def service_create(
    service_type: str,
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().service_create(
            session,
            tenant_id=identity.tenant_id,
            service_type=service_type,
            body=body,
        )
    )


@router.post(
    "/assets/{asset_type}",
    tags=["ontology-provision"],
    summary="创建资产实体（database/databaseSchema/table，父容器 FQN 派生）。",
)
async def asset_create(
    asset_type: str,
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().asset_create(
            session,
            tenant_id=identity.tenant_id,
            asset_type=asset_type,
            body=body,
        )
    )


@router.post(
    "/domains",
    tags=["ontology-provision"],
    summary="创建域（FQN 冲突 409）。",
)
async def domain_create(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().domain_create(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


@router.post(
    "/domains/{domain_name}/assets",
    tags=["ontology-provision"],
    summary="域批量挂载资产（内部按边存在性幂等）。",
)
async def domain_bulk_add_assets(
    domain_name: str,
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    assets = body.get("assets")
    if not isinstance(assets, list):
        raise HTTPException(status_code=400, detail="参数 assets 必须为数组")
    return await _invoke(
        lambda: _gateway().domain_bulk_add_assets(
            session,
            tenant_id=identity.tenant_id,
            domain_name=domain_name,
            assets=assets,
        )
    )


@router.post(
    "/terms",
    tags=["ontology-provision"],
    summary="创建术语（glossary 存在性校验 + parent 链 FQN 派生）。",
)
async def term_create(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().term_create(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


@router.get(
    "/units/{name}",
    tags=["ontology-provision"],
    summary="查自定义单位（未找到 404）。",
)
async def unit_get(
    name: str,
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    result = await _invoke(
        lambda: _gateway().unit_get(
            session, tenant_id=identity.tenant_id, name=name
        )
    )
    if result is None:
        raise HTTPException(status_code=404, detail=f"单位不存在: {name}")
    return result


@router.post(
    "/units",
    tags=["ontology-provision"],
    summary="创建自定义单位（租户内 name 唯一）。",
)
async def unit_create(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().unit_create(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


@router.post(
    "/metrics",
    tags=["ontology-provision"],
    summary="创建指标（unitOfMeasurement 引用校验）。",
)
async def metric_create(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().metric_create(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


# ---------- 分类挂载与数据产品原语 ----------


@router.post(
    "/{collection}/{entity_fqn}/tags",
    tags=["ontology-provision"],
    summary="挂载标签（tagFQN=标签或分类根；已挂载 409 / 实体或标签不存在 404 / 集合未注册 400）。",
)
async def tag_apply(
    collection: str,
    entity_fqn: str,
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    tag_fqn = body.get("tagFQN")
    if not isinstance(tag_fqn, str) or not tag_fqn.strip():
        raise HTTPException(status_code=400, detail="参数 tagFQN 必填")
    return await _invoke(
        lambda: _gateway().tag_apply(
            session,
            tenant_id=identity.tenant_id,
            collection=collection,
            entity_fqn=entity_fqn,
            tag_fqn=tag_fqn.strip(),
        )
    )


@router.delete(
    "/{collection}/{entity_fqn}/tags/{tag_fqn}",
    tags=["ontology-provision"],
    summary="摘除标签（未挂载 404）。",
)
async def tag_remove(
    collection: str,
    entity_fqn: str,
    tag_fqn: str,
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().tag_remove(
            session,
            tenant_id=identity.tenant_id,
            collection=collection,
            entity_fqn=entity_fqn,
            tag_fqn=tag_fqn,
        )
    )


@router.post(
    "/data-products",
    tags=["ontology-provision"],
    summary="创建数据产品（FQN={domain}.{name} 严格派生；域不存在 404 / 冲突 409）。",
)
async def data_product_create(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().data_product_create(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


# ---------- 本体应用与工作区预置原语 ----------


@router.post(
    "/applications",
    tags=["ontology-provision"],
    summary="幂等创建本体应用（name 已存在原样返回；纯 PG 不依赖图存储）。",
)
async def application_ensure(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    name = body.get("name")
    if not isinstance(name, str) or not name.strip():
        raise HTTPException(status_code=400, detail="参数 name 必填")
    return await _invoke(
        lambda: _gateway().application_ensure(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


@router.post(
    "/workspace/model",
    tags=["ontology-provision"],
    summary="幂等批量建模（类/属性按 name 判重跳过；图存储不可用 503）。",
)
async def model_ensure(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    _require_body_application(body)
    return await _invoke(
        lambda: _gateway().model_ensure(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


@router.post(
    "/workspace/skos",
    tags=["ontology-provision"],
    summary="幂等 SKOS 预置（薄壳术语库导入：确定性 id 删旧插新；图存储不可用 503）。",
)
async def skos_ensure(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    _require_body_application(body)
    return await _invoke(
        lambda: _gateway().skos_ensure(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


@router.post(
    "/workspace/mappings",
    tags=["ontology-provision"],
    summary="幂等批量映射（(sourceField,targetProperty) 判重；目标属性须已存在；图存储不可用 503）。",
)
async def mapping_ensure(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    _require_body_application(body)
    return await _invoke(
        lambda: _gateway().mapping_ensure(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


@router.post(
    "/workspace/individuals/generate",
    tags=["ontology-provision"],
    summary="实例批量生成（rows 请求体传入，业务键幂等内置；同步直调；图存储不可用 503）。",
)
async def individual_generate(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    _require_body_application(body)
    return await _invoke(
        lambda: _gateway().individual_generate(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


@router.post(
    "/workspace/rules",
    tags=["ontology-provision"],
    summary="幂等批量规则（按 name 判重只建不更；content 须全 CONSTRUCT；图存储不可用 503）。",
)
async def rule_ensure(
    body: dict = Body(...),
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    _require_body_application(body)
    return await _invoke(
        lambda: _gateway().rule_ensure(
            session, tenant_id=identity.tenant_id, body=body
        )
    )


def _require_body_application(body: dict) -> None:
    application = body.get("application")
    if not isinstance(application, str) or not application.strip():
        raise HTTPException(status_code=400, detail="参数 application 必填")

# ---------- 本体包原语（hr-open 初始化自动导入） ----------


@router.post(
    "/glossary-packs/{pack_name}/install",
    tags=["ontology-provision"],
    summary="安装内置本体包（同名 409 零写入）。",
)
async def glossary_pack_install(
    pack_name: str,
    identity: SharedIdentity = Depends(require_provision_identity()),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().glossary_pack_install(
            session, tenant_id=identity.tenant_id, pack_name=pack_name
        )
    )


@router.get(
    "/glossary-packs/{pack_name}",
    tags=["ontology-provision"],
    summary="内置包摘要（注册表 displayName/description 真源；未知包 404）。",
)
async def glossary_pack_summary(
    pack_name: str,
    identity: SharedIdentity = Depends(require_provision_identity()),
) -> dict:
    return await _invoke(lambda: _gateway().glossary_pack_summary(pack_name=pack_name))
