"""通知模板能力端点（三期 2.5）

CRUD 14 端点由实体引擎工厂承载（notificationTemplates collection）；本路由
承载 reset 恢复默认与 validate/render/send/helpers 四能力端点（Jinja2 沙箱）。
挂载先于 notificationTemplates 工厂路由。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.response import ApiResponse
from framework.database.dependencies import get_db_session
from ontology.services.alerts import notification_template_service as nts

router = APIRouter()


@router.get("/notificationTemplates/helpers")
async def helpers():
    """可用变量清单与语法说明"""
    return ApiResponse.success(data=nts.template_helpers())


@router.post("/notificationTemplates/validate")
async def validate(body: dict):
    """模板校验：语法 + 沙箱编译"""
    body_text = body.get("templateBody")
    if body_text is None:
        raise HTTPException(status_code=400, detail="缺少 templateBody")
    return ApiResponse.success(data=nts.validate_template(str(body_text)))


@router.post("/notificationTemplates/render")
async def render(body: dict):
    """以样例变更事件上下文渲染预览"""
    body_text = body.get("templateBody")
    if body_text is None:
        raise HTTPException(status_code=400, detail="缺少 templateBody")
    validation = nts.validate_template(str(body_text))
    if not validation["valid"]:
        raise HTTPException(status_code=400, detail="；".join(validation["errors"]))
    rendered = nts.render_template(str(body_text), body.get("sampleEvent") or {})
    return ApiResponse.success(data={"rendered": rendered})


@router.post("/notificationTemplates/send")
async def send(body: dict, session: AsyncSession = Depends(get_db_session)):
    """以指定模板渲染并投递 webhook（destination/sampleEvent 入参）"""
    template_id = body.get("templateId")
    destination = body.get("destination") or {}
    if not template_id or not destination.get("url"):
        raise HTTPException(status_code=400, detail="缺少 templateId 或 destination.url")
    try:
        result = await nts.send_notification(
            session, str(template_id), destination, body.get("sampleEvent") or {}
        )
    except nts.EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return ApiResponse.success(data=result)


@router.post("/notificationTemplates/{entity_id}/reset")
async def reset(entity_id: str, session: AsyncSession = Depends(get_db_session)):
    """恢复默认模板正文"""
    try:
        entity = await nts.reset_template(session, entity_id)
    except nts.EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return ApiResponse.success(
        data={"id": str(entity.id), "templateBody": (entity.payload or {}).get("templateBody")}
    )
