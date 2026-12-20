"""标签挂载/摘除端点（任意实体集合，OM addTag/removeTag 形态）"""

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.classification.tag_application_service import tag_application_service

router = APIRouter()


@router.post("/{collection}/{entity_fqn}/tags", status_code=201, response_class=ORJSONResponse)
async def add_tag_to_entity(
    collection: str,
    entity_fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    tag_fqn = body.get("tagFQN")
    if not tag_fqn:
        raise HTTPException(status_code=400, detail="tagFQN 为必填字段")
    entity = await _run(
        lambda: tag_application_service.apply_tag(session, collection, entity_fqn, tag_fqn)
    )
    return entity_to_om_dict(entity)


@router.delete("/{collection}/{entity_fqn}/tags/{tag_fqn}", response_class=ORJSONResponse)
async def remove_tag_from_entity(
    collection: str,
    entity_fqn: str,
    tag_fqn: str,
    session: AsyncSession = Depends(get_db_session),
):
    entity = await _run(
        lambda: tag_application_service.remove_tag(session, collection, entity_fqn, tag_fqn)
    )
    return entity_to_om_dict(entity)
