"""Agent 工具面写端点（PAT 写面薄壳，服务共用化批 A8）

写工具必须携带 bot PAT（require_tool_pat）+ X-Tenant-Id，按 IAM 权限码校验；
40 个写端点全部薄壳调 tool_gateway（编排、应用上下文与审计收口 gateway，
本文件不再持有 _run_write/_to_http）。路由、OpenAPI、PAT 鉴权契约不变；
audit=False 族（映射推荐/规则试运行/发布校验/RDF 即席校验）由 gateway 裁定。
"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.controllers.inner.shared_controller import _invoke
from ontology.controllers.inner.tool_auth import require_tool_pat

router = APIRouter()


def _gateway():
    from ontology.services.gateway.tool_gateway import tool_gateway

    return tool_gateway


def _write_kwargs(actor: dict, application: str) -> dict:
    return {
        "tenant_id": actor["tenant_id"],
        "user_id": actor["user_id"],
        "application": application,
    }


# ---------- 类 / 属性（ontology:model:write） ----------


@router.post(
    "/workspace/classes",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建工作区本体类：name/label 必填，parentClass 为父类引用列表；"
    "可绑定业务术语 glossaryTerms:[{id}]。",
)
async def create_class(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:model:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().model_write(
            session, **_write_kwargs(actor, application),
            action="class_create", payload=payload,
        )
    )


@router.put(
    "/workspace/classes/{class_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="更新工作区本体类（乐观版本 expectedVersion 必填）。",
)
async def update_class(
    class_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:model:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().model_write(
            session, **_write_kwargs(actor, application),
            action="class_update", entity_id=class_id, payload=payload,
        )
    )


@router.delete(
    "/workspace/classes/{class_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除工作区本体类（含父类引用双向清理）。",
)
async def delete_class(
    class_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:model:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().model_write(
            session, **_write_kwargs(actor, application),
            action="class_delete", entity_id=class_id,
        )
    )


@router.post(
    "/workspace/properties",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建工作区本体属性：propertyType 须 DATATYPE/OBJECT，domain/range 为类引用列表。",
)
async def create_property(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:model:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().model_write(
            session, **_write_kwargs(actor, application),
            action="property_create", payload=payload,
        )
    )


@router.put(
    "/workspace/properties/{property_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="更新工作区本体属性（乐观版本 expectedVersion 必填）。",
)
async def update_property(
    property_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:model:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().model_write(
            session, **_write_kwargs(actor, application),
            action="property_update", entity_id=property_id, payload=payload,
        )
    )


@router.delete(
    "/workspace/properties/{property_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除工作区本体属性。",
)
async def delete_property(
    property_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:model:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().model_write(
            session, **_write_kwargs(actor, application),
            action="property_delete", entity_id=property_id,
        )
    )


# ---------- 实例（ontology:individual:write） ----------


@router.post(
    "/workspace/individuals",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建工作区实例：class/businessKey/name 与属性字典；属性键可用属性名或属性 URI"
    "（URI 自动归一为属性名谓词）。",
)
async def create_individual(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:individual:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().individual_write(
            session, **_write_kwargs(actor, application),
            action="create", payload=payload,
        )
    )


@router.post(
    "/workspace/individuals/generate",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="批量生成实例：rows 对象数组 + businessKeyField 业务键列 + mappings 源列到属性映射；"
    "已存在业务键幂等跳过。",
)
async def generate_individuals(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:individual:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().individual_write(
            session, **_write_kwargs(actor, application),
            action="generate", payload=payload,
        )
    )


@router.put(
    "/workspace/individuals/{individual_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="更新工作区实例（乐观版本 expectedVersion 必填）。",
)
async def update_individual(
    individual_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:individual:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().individual_write(
            session, **_write_kwargs(actor, application),
            action="update", entity_id=individual_id, payload=payload,
        )
    )


@router.delete(
    "/workspace/individuals/{individual_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除工作区实例。",
)
async def delete_individual(
    individual_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:individual:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().individual_write(
            session, **_write_kwargs(actor, application),
            action="delete", entity_id=individual_id,
        )
    )


# ---------- SKOS 概念体系与概念（ontology:skos:write） ----------


@router.post(
    "/workspace/concept-schemes",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建 SKOS 概念体系（受控词表容器）。",
)
async def create_scheme(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:skos:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().concept_write(
            session, **_write_kwargs(actor, application),
            action="scheme_create", payload=payload,
        )
    )


@router.put(
    "/workspace/concept-schemes/{scheme_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="更新 SKOS 概念体系。",
)
async def update_scheme(
    scheme_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:skos:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().concept_write(
            session, **_write_kwargs(actor, application),
            action="scheme_update", entity_id=scheme_id, payload=payload,
        )
    )


@router.delete(
    "/workspace/concept-schemes/{scheme_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除 SKOS 概念体系。",
)
async def delete_scheme(
    scheme_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:skos:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().concept_write(
            session, **_write_kwargs(actor, application),
            action="scheme_delete", entity_id=scheme_id,
        )
    )


@router.post(
    "/workspace/concepts",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建 SKOS 概念：须挂载到概念体系（scheme）并可指定父概念。",
)
async def create_concept(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:skos:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().concept_write(
            session, **_write_kwargs(actor, application),
            action="concept_create", payload=payload,
        )
    )


@router.put(
    "/workspace/concepts/{concept_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="更新 SKOS 概念。",
)
async def update_concept(
    concept_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:skos:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().concept_write(
            session, **_write_kwargs(actor, application),
            action="concept_update", entity_id=concept_id, payload=payload,
        )
    )


@router.delete(
    "/workspace/concepts/{concept_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除 SKOS 概念。",
)
async def delete_concept(
    concept_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:skos:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().concept_write(
            session, **_write_kwargs(actor, application),
            action="concept_delete", entity_id=concept_id,
        )
    )


# ---------- 映射（ontology:mapping:write） ----------


@router.post(
    "/workspace/mappings",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建行级映射：源列/字段到本体属性的映射规则。",
)
async def create_mapping(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:mapping:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().mapping_write(
            session, **_write_kwargs(actor, application),
            action="create", payload=payload,
        )
    )


@router.put(
    "/workspace/mappings/{mapping_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="更新行级映射。",
)
async def update_mapping(
    mapping_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:mapping:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().mapping_write(
            session, **_write_kwargs(actor, application),
            action="update", entity_id=mapping_id, payload=payload,
        )
    )


@router.delete(
    "/workspace/mappings/{mapping_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除行级映射。",
)
async def delete_mapping(
    mapping_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:mapping:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().mapping_write(
            session, **_write_kwargs(actor, application),
            action="delete", entity_id=mapping_id,
        )
    )


@router.post(
    "/workspace/mapping-suggestions",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="映射推荐：基于样例值/术语相似度给出源列到本体属性的候选映射。",
)
async def suggest_mappings(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:mapping:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().mapping_write(
            session, **_write_kwargs(actor, application),
            action="suggest", payload=payload,
        )
    )


# ---------- 规则（ontology:rule:write） ----------


@router.post(
    "/workspace/rules",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建推理规则：language（SPARQL CONSTRUCT 等）+ content 规则体。",
)
async def create_rule(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:rule:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().rule_write(
            session, **_write_kwargs(actor, application),
            action="create", payload=payload,
        )
    )


@router.put(
    "/workspace/rules/{rule_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="更新推理规则。",
)
async def update_rule(
    rule_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:rule:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().rule_write(
            session, **_write_kwargs(actor, application),
            action="update", entity_id=rule_id, payload=payload,
        )
    )


@router.delete(
    "/workspace/rules/{rule_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除推理规则。",
)
async def delete_rule(
    rule_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:rule:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().rule_write(
            session, **_write_kwargs(actor, application),
            action="delete", entity_id=rule_id,
        )
    )


@router.post(
    "/workspace/rules/{rule_id}/dry-run",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="规则试运行：预览将推导出的三元组（不落图）。",
)
async def dry_run_rule(
    rule_id: str,
    application: str = Query("default", description="应用标识"),
    limit: int = Query(50, ge=1, le=500, description="预览条数上限"),
    actor: dict = Depends(require_tool_pat("ontology:rule:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().rule_write(
            session, **_write_kwargs(actor, application),
            action="dry_run", entity_id=rule_id, limit=limit,
        )
    )


@router.post(
    "/workspace/rules/{rule_id}/execute",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="执行推理规则：物化推导三元组到工作区图，返回新增计数。",
)
async def execute_rule(
    rule_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:rule:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().rule_write(
            session, **_write_kwargs(actor, application),
            action="execute", entity_id=rule_id,
        )
    )


# ---------- 工件（ontology:artifact:write） ----------


@router.post(
    "/workspace/artifacts",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建工作区工件（本体源文件：Turtle/JSON-LD 等文本内容）。",
)
async def create_artifact(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:artifact:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().artifact_write(
            session, **_write_kwargs(actor, application),
            action="create", payload=payload,
        )
    )


@router.put(
    "/workspace/artifacts/{artifact_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="更新工作区工件内容（版本自动递增）。",
)
async def update_artifact(
    artifact_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:artifact:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().artifact_write(
            session, **_write_kwargs(actor, application),
            action="update", entity_id=artifact_id, payload=payload,
        )
    )


@router.delete(
    "/workspace/artifacts/{artifact_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除工作区工件。",
)
async def delete_artifact(
    artifact_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:artifact:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().artifact_write(
            session, **_write_kwargs(actor, application),
            action="delete", entity_id=artifact_id,
        )
    )


# ---------- 发布（ontology:release:write） ----------


@router.post(
    "/workspace/releases",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="创建发布版本（快照当前工作区图，初始草稿/待审批状态）。",
)
async def create_release(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:release:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().release_write(
            session, **_write_kwargs(actor, application),
            action="create", payload=payload,
        )
    )


@router.post(
    "/workspace/releases/{release_id}/approve",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="审批发布版本（通过/驳回，附审批意见）。",
)
async def approve_release(
    release_id: str,
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:release:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().release_write(
            session, **_write_kwargs(actor, application),
            action="approve", entity_id=release_id, payload=payload,
        )
    )


@router.post(
    "/workspace/releases/{release_id}/validate",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="校验发布快照（一致性检查，不改变状态）。",
)
async def validate_release(
    release_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:release:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().release_write(
            session, **_write_kwargs(actor, application),
            action="validate", entity_id=release_id,
        )
    )


@router.post(
    "/workspace/releases/{release_id}/publish",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="发布版本：快照替换生产图并注册共享库条目。",
)
async def publish_release(
    release_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:release:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().release_write(
            session, **_write_kwargs(actor, application),
            action="publish", entity_id=release_id,
        )
    )


@router.post(
    "/workspace/releases/{release_id}/rollback",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="回滚到该发布版本（生产图恢复为该快照）。",
)
async def rollback_release(
    release_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:release:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().release_write(
            session, **_write_kwargs(actor, application),
            action="rollback", entity_id=release_id,
        )
    )


@router.delete(
    "/workspace/releases/{release_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="删除发布版本记录。",
)
async def delete_release(
    release_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:release:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().release_write(
            session, **_write_kwargs(actor, application),
            action="delete", entity_id=release_id,
        )
    )


# ---------- 共享库（ontology:shared-library:write） ----------


@router.post(
    "/workspace/shared-library/{entry_id}/import",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="导入共享库条目到当前应用工作区（同条目重复导入幂等跳过）。",
)
async def import_shared_entry(
    entry_id: str,
    application: str = Query(..., description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:shared-library:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().shared_library_write(
            session, **_write_kwargs(actor, application), entry_id=entry_id,
        )
    )


# ---------- 任务（ontology:job:write） ----------


@router.post(
    "/workspace/jobs/{job_id}/cancel",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取消异步任务（置取消旗标，运行中任务在下一检查点退出）。",
)
async def cancel_job(
    job_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:job:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().job_write(
            session, **_write_kwargs(actor, application),
            action="cancel", entity_id=job_id,
        )
    )


@router.post(
    "/workspace/jobs/{job_id}/retry",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="重试失败任务（重新入队）。",
)
async def retry_job(
    job_id: str,
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:job:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().job_write(
            session, **_write_kwargs(actor, application),
            action="retry", entity_id=job_id,
        )
    )


# ---------- SHACL 校验（ontology:compliance:write，校验落历史） ----------


@router.post(
    "/workspace/shacl-validate",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="执行 SHACL 校验并落历史：targetGraph 可选（缺省当前工作区图），"
    "返回符合度统计与违例摘要。",
)
async def shacl_validate(
    payload: dict = Body(default_factory=dict),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:compliance:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    return await _invoke(
        lambda: _gateway().shacl_write(
            session, **_write_kwargs(actor, application), payload=payload,
        )
    )


# ---------- OM 对齐补齐：任务提交 / RDF 即席校验 ----------


@router.post(
    "/workspace/jobs",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="提交本体异步任务：jobType 必填（INFERENCE/INDIVIDUAL_GENERATION/"
    "SHACL_VALIDATION/RELEASE_PUBLISH），params 为该类型的执行参数对象；"
    "受理制返回任务行，执行由任务消费者异步收口。",
)
async def submit_job(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:job:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    job_type = payload.get("jobType")
    if not isinstance(job_type, str) or not job_type.strip():
        raise HTTPException(status_code=400, detail="参数 jobType 必填")
    params = payload.get("params")
    if params is not None and not isinstance(params, dict):
        raise HTTPException(status_code=400, detail="参数 params 必须为对象")
    return await _invoke(
        lambda: _gateway().job_write(
            session, **_write_kwargs(actor, application),
            action="submit", job_type=job_type.strip(), params=params or {},
        )
    )


@router.post(
    "/workspace/validate-rdf",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="即席 RDF/OWL 结构校验：content/format 必填（Turtle/JSON-LD 等），"
    "只校验不落库不发布，返回结构化错误与警告报告。",
)
async def validate_rdf(
    payload: dict = Body(...),
    application: str = Query("default", description="应用标识"),
    actor: dict = Depends(require_tool_pat("ontology:compliance:write")),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    content = payload.get("content")
    if not isinstance(content, str) or not content.strip():
        raise HTTPException(status_code=400, detail="参数 content 必填（RDF 源文本）")
    return await _gateway().rdf_validate(
        content=content,
        format=payload.get("format"),
        require_ontology_declaration=bool(payload.get("requireOntologyDeclaration")),
    )
