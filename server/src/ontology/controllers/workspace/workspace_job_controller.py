"""本体异步任务控制器（双中心批 E，fork OntologyResource jobs 段）

/ontology/applications/{name}/workspace/jobs：列表/详情 + 四类提交
（inference/individual-generation/shacl-validation/release-publish）+ cancel/retry。
读门控 ontology:job:read、写门控 ontology:job:write。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.workspace.deps import current_application
from ontology.schemas.workspace.job import (
    IndividualGenerationJobPayload,
    InferenceJobPayload,
    ReleasePublishJobPayload,
    ShaclValidationJobPayload,
)
from ontology.services.workspace.job_service import ontology_job_service

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
}


async def _run(action):
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/ontology/applications/{application_name}/workspace/jobs")
async def list_jobs(
    type: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    session: AsyncSession = Depends(get_db_session),
    application_name: str = Depends(current_application),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:job:read")),
):
    """当前应用的任务列表（审查发现⑤：按路径应用过滤；type/status 筛选）"""
    return await ontology_job_service.list_jobs(
        session, application_name=application_name, job_type=type, status=status, limit=limit
    )


@router.get("/ontology/applications/{application_name}/workspace/jobs/{job_id}")
async def get_job(
    job_id: str,
    session: AsyncSession = Depends(get_db_session),
    application_name: str = Depends(current_application),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:job:read")),
):
    return await _run(lambda: ontology_job_service.get_job(session, job_id, application_name))


@router.post("/ontology/applications/{application_name}/workspace/jobs/inference")
async def submit_inference(
    schema: InferenceJobPayload,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    application_name: str = Depends(current_application),
    _perm: None = Depends(require_permission("ontology:job:write")),
):
    if schema.content and schema.materialize:
        raise HTTPException(status_code=400, detail="外部 RDF 输入与物化互斥：物化仅面向当前工作区")
    if schema.inferenceLevel == "OWL_DL":
        raise HTTPException(status_code=400, detail="OWL_DL(HERMIT) 严格检查暂不支持，登记于长尾降级台账")
    return await _run(
        lambda: ontology_job_service.submit_job(
            session, application_name, "INFERENCE", schema.model_dump(), user_id
        )
    )


@router.post("/ontology/applications/{application_name}/workspace/jobs/individual-generation")
async def submit_individual_generation(
    schema: IndividualGenerationJobPayload,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    application_name: str = Depends(current_application),
    _perm: None = Depends(require_permission("ontology:job:write")),
):
    return await _run(
        lambda: ontology_job_service.submit_job(
            session, application_name, "INDIVIDUAL_GENERATION", schema.model_dump(by_alias=True), user_id
        )
    )


@router.post("/ontology/applications/{application_name}/workspace/jobs/shacl-validation")
async def submit_shacl_validation(
    schema: ShaclValidationJobPayload,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    application_name: str = Depends(current_application),
    _perm: None = Depends(require_permission("ontology:job:write")),
):
    return await _run(
        lambda: ontology_job_service.submit_job(
            session, application_name, "SHACL_VALIDATION", schema.model_dump(), user_id
        )
    )


@router.post("/ontology/applications/{application_name}/workspace/jobs/release-publish")
async def submit_release_publish(
    schema: ReleasePublishJobPayload,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    application_name: str = Depends(current_application),
    _perm: None = Depends(require_permission("ontology:job:write")),
):
    return await _run(
        lambda: ontology_job_service.submit_job(
            session, application_name, "RELEASE_PUBLISH", schema.model_dump(), user_id
        )
    )


@router.post("/ontology/applications/{application_name}/workspace/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    session: AsyncSession = Depends(get_db_session),
    application_name: str = Depends(current_application),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:job:write")),
):
    return await _run(lambda: ontology_job_service.cancel_job(session, job_id, application_name))


@router.post("/ontology/applications/{application_name}/workspace/jobs/{job_id}/retry")
async def retry_job(
    job_id: str,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    application_name: str = Depends(current_application),
    _perm: None = Depends(require_permission("ontology:job:write")),
):
    return await _run(lambda: ontology_job_service.retry_job(session, job_id, user_id, application_name))
