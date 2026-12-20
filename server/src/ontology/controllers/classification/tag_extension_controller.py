"""tag 扩展端点（识别器反馈闭环 + 识别器配置，design.md D4/D5）

挂载铁律：本路由必须先于 tag 工厂路由挂载——GET /name/{fqn:path} 子
路径会被工厂贪婪路由 `GET /name/{fqn:path}` 吞掉。
"""

from fastapi import APIRouter, Depends
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.schemas.classification.classification import TagFeedbackCreate, TagFeedbackReview
from ontology.services.classification.tag_feedback_service import tag_feedback_service

router = APIRouter()


@router.post("/name/{tag_fqn:path}/feedback", status_code=201, response_class=ORJSONResponse)
async def submit_feedback(
    tag_fqn: str,
    body: TagFeedbackCreate,
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(lambda: tag_feedback_service.submit(session, tag_fqn, body.model_dump()))


@router.get("/name/{tag_fqn:path}/feedback", response_class=ORJSONResponse)
async def list_feedback(
    tag_fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    return {"data": await _run(lambda: tag_feedback_service.list_by_tag(session, tag_fqn))}


@router.put("/feedback/{feedback_id}", response_class=ORJSONResponse)
async def review_feedback(
    feedback_id: str,
    body: TagFeedbackReview,
    session: AsyncSession = Depends(get_db_session),
):
    return await _run(
        lambda: tag_feedback_service.review(session, feedback_id, body.model_dump())
    )


@router.get("/feedback/pending", response_class=ORJSONResponse)
async def pending_feedback(
    session: AsyncSession = Depends(get_db_session),
):
    return {"data": await _run(lambda: tag_feedback_service.pending_list(session))}


@router.get("/name/{tag_fqn:path}/recognizers", response_class=ORJSONResponse)
async def get_recognizers(
    tag_fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    recognizers = await _run(lambda: tag_feedback_service.get_recognizers(session, tag_fqn))
    return {"recognizers": recognizers}


@router.put("/name/{tag_fqn:path}/recognizers", response_class=ORJSONResponse)
async def put_recognizers(
    tag_fqn: str,
    recognizers: list[dict],
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(
        lambda: tag_feedback_service.set_recognizers(session, tag_fqn, recognizers)
    )
    return {"recognizers": (entity.payload or {}).get("recognizers", [])}
