"""能力问题（CQ）控制器（双中心批 G，fork OntologyResource competency 段）

/ontology/applications/{name}/workspace/competency-questions CRUD + runs +
competency-context。读门控 ontology:cq:read、写门控 ontology:cq:write。
"""

from fastapi import APIRouter, Depends, HTTPException

from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.controllers.workspace.deps import current_application
from ontology.schemas.workspace.competency import CompetencyQuestionSave
from ontology.services.workspace.competency_service import ontology_competency_service

router = APIRouter(dependencies=[Depends(current_application)])

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


async def _run(action):
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/ontology/applications/{application_name}/workspace/competency-questions")
async def list_questions(
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:cq:read")),
):
    return await ontology_competency_service.list_questions()


@router.post("/ontology/applications/{application_name}/workspace/competency-questions")
async def create_question(
    schema: CompetencyQuestionSave,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:cq:write")),
):
    return await _run(lambda: ontology_competency_service.save_question(schema.model_dump()))


@router.get("/ontology/applications/{application_name}/workspace/competency-questions/{question_id}")
async def get_question(
    question_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:cq:read")),
):
    return await _run(lambda: ontology_competency_service.get_question(question_id))


@router.put("/ontology/applications/{application_name}/workspace/competency-questions/{question_id}")
async def update_question(
    question_id: str,
    schema: CompetencyQuestionSave,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:cq:write")),
):
    return await _run(
        lambda: ontology_competency_service.save_question(schema.model_dump(), question_id)
    )


@router.delete("/ontology/applications/{application_name}/workspace/competency-questions/{question_id}")
async def delete_question(
    question_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:cq:write")),
):
    await _run(lambda: ontology_competency_service.delete_question(question_id))
    return {"deleted": question_id}


@router.post("/ontology/applications/{application_name}/workspace/competency-questions/{question_id}/runs")
async def run_question(
    question_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:cq:write")),
):
    return await _run(lambda: ontology_competency_service.run_question(question_id))


@router.get("/ontology/applications/{application_name}/workspace/competency-questions/{question_id}/runs/history")
async def run_history(
    question_id: str,
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:cq:read")),
):
    return await _run(lambda: ontology_competency_service.history(question_id))


@router.get("/ontology/applications/{application_name}/workspace/competency-context")
async def competency_context(
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:cq:read")),
):
    return await ontology_competency_service.context()
