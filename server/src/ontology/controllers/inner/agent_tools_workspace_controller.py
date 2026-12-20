"""Agent 工具面工作区只读补齐（差异补齐批 F2）

对齐 Alon 21 组能力中只读面：应用/工件/类/属性/模型汇总/实例/概念体系与概念/
映射/规则/发布/共享库/图投影/任务/SHACL 历史。inner 无认证（GET + X-Tenant-Id
贯通），application 为查询参数压 CURRENT_APPLICATION 上下文。
路径前缀 /workspace/*（与既有语义三端点同 tag=agent-tools，路由零交集）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.controllers.inner.tool_auth import app_scope

router = APIRouter()


def _to_http(exc: Exception) -> HTTPException:
    if isinstance(exc, EntityValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=404, detail=str(exc))


async def _run(application: str, action):
    async with app_scope(application):
        try:
            return await action()
        except (EntityNotFoundError, EntityValidationError) as exc:
            raise _to_http(exc) from exc


@router.get(
    "/workspace/applications",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出当前租户的本体应用（工作区业务边界）：返回应用标识、显示名与配置。",
)
async def list_applications(
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    from ontology.services.workspace.application_service import ontology_application_service

    return await ontology_application_service.list_applications(session)


@router.get(
    "/workspace/model-summary",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="工作区模型汇总：当前应用的类与属性全量清单（名称/显示名/父类或域范围），"
    "适合先汇总建模面再深入细节。",
)
async def model_summary(
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.model_service import ontology_model_service

    async def action() -> dict:
        classes = await ontology_model_service.list_classes()
        properties = await ontology_model_service.list_properties()
        return {"classes": classes, "properties": properties}

    return await _run(application, action)


@router.get(
    "/workspace/classes",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出工作区本体类（OWL Class）：名称、显示名、注释、父类继承与版本。",
)
async def list_classes(
    application: str = Query("default", description="应用标识"),
    search: str | None = Query(None, description="按显示名模糊过滤"),
) -> list[dict]:
    from ontology.services.workspace.model_service import ontology_model_service

    return await _run(application, lambda: ontology_model_service.list_classes(search))


@router.get(
    "/workspace/classes/{class_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取工作区本体类详情：单类完整定义（含父类与术语绑定）。",
)
async def get_class(
    class_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.model_service import ontology_model_service

    return await _run(application, lambda: ontology_model_service.get_class(class_id))


@router.get(
    "/workspace/properties",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出工作区本体属性：数据属性/对象属性、域（作用类）与范围（取值类型或目标类）。",
)
async def list_properties(
    application: str = Query("default", description="应用标识"),
    search: str | None = Query(None, description="按显示名模糊过滤"),
) -> list[dict]:
    from ontology.services.workspace.model_service import ontology_model_service

    return await _run(application, lambda: ontology_model_service.list_properties(search))


@router.get(
    "/workspace/properties/{property_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取工作区本体属性详情。",
)
async def get_property(
    property_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.model_service import ontology_model_service

    return await _run(application, lambda: ontology_model_service.get_property(property_id))


@router.get(
    "/workspace/individuals",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出工作区实例（ABox）：实例名、所属类、业务键与数据来源。",
)
async def list_individuals(
    application: str = Query("default", description="应用标识"),
    search: str | None = Query(None, description="按实例名模糊过滤"),
    limit: int = Query(100, ge=1, le=1000, description="返回条数上限"),
) -> list[dict]:
    from ontology.services.workspace.individual_service import ontology_individual_service

    return await _run(
        application, lambda: ontology_individual_service.list_individuals(search, limit)
    )


@router.get(
    "/workspace/individuals/{individual_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取工作区实例详情：含全部属性字面量（om:prop.* 谓词）。",
)
async def get_individual(
    individual_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.individual_service import ontology_individual_service

    return await _run(application, lambda: ontology_individual_service.get_individual(individual_id))


@router.get(
    "/workspace/concept-schemes",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出 SKOS 概念体系：受控词表的顶层容器。",
)
async def list_concept_schemes(
    application: str = Query("default", description="应用标识"),
    search: str | None = Query(None, description="按显示名模糊过滤"),
) -> list[dict]:
    from ontology.services.workspace.concept_service import ontology_concept_scheme_service

    return await _run(application, lambda: ontology_concept_scheme_service.list_schemes(search))


@router.get(
    "/workspace/concepts",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出 SKOS 概念：名称、显示名、所属体系与层级关系。",
)
async def list_concepts(
    application: str = Query("default", description="应用标识"),
    search: str | None = Query(None, description="按显示名模糊过滤"),
    limit: int = Query(100, ge=1, le=1000, description="返回条数上限"),
) -> list[dict]:
    from ontology.services.workspace.concept_service import ontology_concept_service

    return await _run(application, lambda: ontology_concept_service.list_concepts(search, limit))


@router.get(
    "/workspace/mappings",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出行级映射：源列/字段到本体属性的映射规则与置信度。",
)
async def list_mappings(
    application: str = Query("default", description="应用标识"),
    search: str | None = Query(None, description="按显示名模糊过滤"),
) -> list[dict]:
    from ontology.services.workspace.mapping_service import ontology_mapping_service

    return await _run(application, lambda: ontology_mapping_service.list_mappings(search))


@router.get(
    "/workspace/rules",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出推理规则：规则语言（SPARQL CONSTRUCT 等）与内容摘要。",
)
async def list_rules(
    application: str = Query("default", description="应用标识"),
    search: str | None = Query(None, description="按显示名模糊过滤"),
) -> list[dict]:
    from ontology.services.workspace.rule_service import ontology_rule_service

    return await _run(application, lambda: ontology_rule_service.list_rules(search))


@router.get(
    "/workspace/releases",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出发布版本：状态（草稿/待审批/已发布等）、版本号与快照信息。",
)
async def list_releases(
    application: str = Query("default", description="应用标识"),
) -> list[dict]:
    from ontology.services.workspace.release_service import ontology_release_service

    return await _run(application, lambda: ontology_release_service.list_releases())


@router.get(
    "/workspace/releases/{release_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取发布版本详情（含事件历史与校验摘要）。",
)
async def get_release(
    release_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.release_service import ontology_release_service

    return await _run(application, lambda: ontology_release_service.get_release(release_id))


@router.get(
    "/workspace/releases/{release_id}/diff",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="对比发布快照与当前生产图的差异（新增/删除三元组摘要）。",
)
async def diff_release(
    release_id: str,
    application: str = Query("default", description="应用标识"),
    limit: int = Query(200, ge=1, le=2000, description="差异条数上限"),
) -> dict:
    from ontology.services.workspace.release_service import ontology_release_service

    return await _run(application, lambda: ontology_release_service.diff_release(release_id, limit))


@router.get(
    "/workspace/shared-library",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出租户共享库条目：其他应用已发布的本体快照（三元组数与导入状态）。",
)
async def list_shared_entries(
    application: str = Query("default", description="应用标识"),
) -> dict:
    from framework.tenant.context import TenantContext

    from ontology.services.workspace.shared_library_service import ontology_shared_library_service

    tenant_id = TenantContext.get_tenant_id() or ""
    return {"data": await ontology_shared_library_service.list_entries(tenant_id=tenant_id)}


@router.get(
    "/workspace/artifacts",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出工作区工件（源文件）：Turtle/JSON 等本体源文件清单与版本。",
)
async def list_artifacts(
    application: str = Query("default", description="应用标识"),
) -> list[dict]:
    from ontology.services.workspace.artifact_service import ontology_artifact_service

    return await _run(application, lambda: ontology_artifact_service.list_artifacts())


@router.get(
    "/workspace/artifacts/{artifact_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取工作区工件详情（当前版本内容）。",
)
async def get_artifact(
    artifact_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.artifact_service import ontology_artifact_service

    return await _run(application, lambda: ontology_artifact_service.get_artifact(artifact_id))


@router.get(
    "/workspace/artifacts/{artifact_id}/history",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取工件版本历史（每次保存的版本清单）。",
)
async def artifact_history(
    artifact_id: str,
    application: str = Query("default", description="应用标识"),
) -> list[dict]:
    from ontology.services.workspace.artifact_service import ontology_artifact_service

    return await _run(application, lambda: ontology_artifact_service.list_history(artifact_id))


@router.get(
    "/workspace/graph",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="应用图投影：类/属性（data 模式含实例）节点与继承/域/范围/实例关系边；"
    "scope=application 按引用闭包纳入共享词表类/属性。",
    response_model=None,
)
async def application_graph(
    application: str = Query(..., description="应用标识"),
    scope: str = Query("application", pattern="^(workspace|application|all)$", description="投影范围"),
    mode: str = Query("model", pattern="^(model|data)$", description="模型/数据模式"),
    limit: int = Query(1000, ge=1, le=10000, description="节点数上限"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    from ontology.services.workspace.application_service import ontology_application_service

    return await _run(
        application,
        lambda: ontology_application_service.application_graph(
            session, application, scope=scope, mode=mode, limit=limit
        ),
    )


@router.get(
    "/workspace/jobs",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出异步任务（批量生成/推理/发布等任务中心）：状态、类型与进度。",
    response_model=None,
)
async def list_jobs(
    application: str = Query("default", description="应用标识"),
    status: str | None = Query(None, description="按状态过滤（PENDING/RUNNING/SUCCESS/FAILED 等）"),
    limit: int = Query(50, ge=1, le=200, description="返回条数上限"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    from ontology.services.workspace.job_service import ontology_job_service

    return await _run(
        application,
        lambda: ontology_job_service.list_jobs(
            session, application_name=application, status=status, limit=limit
        ),
    )


@router.get(
    "/workspace/shacl-history",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="列出 SHACL 校验历史：每次校验的符合度统计与违例摘要。",
)
async def shacl_history(
    application: str = Query("default", description="应用标识"),
    limit: int = Query(50, ge=1, le=200, description="返回条数上限"),
) -> list[dict]:
    from ontology.services.workspace.shacl_service import ontology_shacl_service

    return await _run(application, lambda: ontology_shacl_service.history_list(limit))


# ---------- OM 对齐补齐：单条 get / 版本 / 任务详情 / 校验历史详情 / 质量报告 ----------


@router.get(
    "/workspace/mappings/{mapping_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取单条行级映射详情（含源列/目标属性/置信度/状态）。",
)
async def get_mapping(
    mapping_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.mapping_service import ontology_mapping_service

    return await _run(application, lambda: ontology_mapping_service.get_mapping(mapping_id))


@router.get(
    "/workspace/rules/{rule_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取单条推理规则详情（语言与规则体全文）。",
)
async def get_rule(
    rule_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.rule_service import ontology_rule_service

    return await _run(application, lambda: ontology_rule_service.get_rule(rule_id))


@router.get(
    "/workspace/concepts/{concept_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取单条 SKOS 概念详情（层级关系与定义）。",
)
async def get_concept(
    concept_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.concept_service import ontology_concept_service

    return await _run(application, lambda: ontology_concept_service.get_concept(concept_id))


@router.get(
    "/workspace/concept-schemes/{scheme_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取单条 SKOS 概念体系详情。",
)
async def get_concept_scheme(
    scheme_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.concept_service import ontology_concept_scheme_service

    return await _run(application, lambda: ontology_concept_scheme_service.get_scheme(scheme_id))


@router.get(
    "/workspace/artifacts/{artifact_id}/versions/{version}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="读取工件历史版本内容（版本号取自 history 清单）。",
)
async def get_artifact_version(
    artifact_id: str,
    version: int,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.artifact_service import ontology_artifact_service

    return await _run(
        application,
        lambda: ontology_artifact_service.get_version(artifact_id, version),
    )


@router.get(
    "/workspace/jobs/{job_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取异步任务详情（状态/进度/结果摘要）。",
    response_model=None,
)
async def get_job(
    job_id: str,
    application: str = Query("default", description="应用标识"),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    from ontology.services.workspace.job_service import ontology_job_service

    return await _run(
        application,
        lambda: ontology_job_service.get_job(session, job_id, application),
    )


@router.get(
    "/workspace/shacl-history/{history_id}",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取单条 SHACL 校验历史详情（违例清单）。",
)
async def get_shacl_history(
    history_id: str,
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.shacl_service import ontology_shacl_service

    return await _run(application, lambda: ontology_shacl_service.history_get(history_id))


@router.get(
    "/workspace/quality-report",
    response_class=ORJSONResponse,
    tags=["agent-tools"],
    summary="取应用工作区质量报告：SHACL 符合度统计与违例分布汇总。",
)
async def quality_report(
    application: str = Query("default", description="应用标识"),
) -> dict:
    from ontology.services.workspace.shacl_service import ontology_shacl_service

    return await _run(application, ontology_shacl_service.quality_report)
