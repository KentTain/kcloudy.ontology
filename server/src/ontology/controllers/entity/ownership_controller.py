"""责任人端点（owner 设置 / 我的数据视图）"""

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.ctx import get_user_id
from framework.database.dependencies import get_db_session
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.entity.ownership_service import ownership_service

router = APIRouter()


@router.put("/{collection}/{entity_fqn}/owner", response_class=ORJSONResponse)
async def set_entity_owner(
    collection: str,
    entity_fqn: str,
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
):
    owner = body.get("owner") or body
    if not owner.get("id"):
        raise HTTPException(status_code=400, detail="owner.id 为必填字段")
    entity = await _run(
        lambda: ownership_service.set_owner(session, collection, entity_fqn, owner)
    )
    return entity_to_om_dict(entity, fields={"owner"})


@router.get("/myData", response_class=ORJSONResponse)
async def my_data(
    session: AsyncSession = Depends(get_db_session),
    user_id: str | None = Query(None, description="默认取当前登录用户"),
    follows: bool = Query(False, description="叠加关注维度（followerOf 边，与 owner 并集）"),
):
    resolved = user_id or get_user_id()
    if not resolved:
        raise HTTPException(status_code=401, detail="未登录")
    return {"data": await ownership_service.my_data(session, resolved, follows=follows)}
