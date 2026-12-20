"""自定义属性定义控制器（C10 余项 B3，add-ontology-c10-remaining 组 4）

/types 契约对齐 OM 挂在 metadata Type 实体上的 customProperty 定义面
（等价裁剪为独立域表 + 顶级单段路由，design §5 记档）：
- 列表 → 裸数组（camelCase，propertyType 为 {name, config} 形态）
- create / update → 裸体；delete → `{"deleted": id}`

权限：写（POST/PUT/DELETE）门控 ontology:task:write（治理写近似，零新权限码，
design §3 记档）；读登录态。挂载次序：本控制器必须置于 get_routers() 返回列表
头部（域路由先于工厂铁律；design §10 顺序 announcements → types → tasks → feed）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.schemas.collaboration.collaboration import CustomPropertyCreate, CustomPropertyUpdate
from ontology.services.entity.custom_property_service import (
    custom_property_service,
    custom_property_to_om_dict,
)

router = APIRouter()

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntityValidationError: 400,
    EntityConflictError: 409,
}


async def _run(action):
    """执行领域调用并映射领域异常为 HTTP 状态码（工厂 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.get("/types")
async def list_types(
    entityType: str | None = Query(None),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """自定义属性定义列表：entityType 过滤适用实体类型"""
    definitions = await custom_property_service.list_definitions(
        session, entity_type=entityType
    )
    return [custom_property_to_om_dict(definition) for definition in definitions]


@router.post("/types")
async def create_type(
    schema: CustomPropertyCreate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    definition = await _run(
        lambda: custom_property_service.create_definition(session, schema, user_id=user_id)
    )
    return custom_property_to_om_dict(definition)


@router.put("/types/{property_id}")
async def update_type(
    property_id: str,
    schema: CustomPropertyUpdate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    changes = schema.model_dump(exclude_unset=True)
    definition = await _run(
        lambda: custom_property_service.update_definition(
            session, property_id, changes, user_id=user_id
        )
    )
    return custom_property_to_om_dict(definition)


@router.delete("/types/{property_id}")
async def delete_type(
    property_id: str,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    await _run(lambda: custom_property_service.delete_definition(session, property_id))
    return {"deleted": property_id}


# ------------------------------------------------------------------
# St2（批7）：Alon /metadata/types 形态别名（治理设置页消费面）
# 读面网关：分组读/按类型读/类型列表；写面近似（PUT 追加语义→整体更新）
# ------------------------------------------------------------------


@router.get("/metadata/types")
async def list_types_om(
    category: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """类型列表（category=entity|field 近似忽略——本项目按适用实体建模，登记）"""
    definitions = await custom_property_service.list_definitions(session)
    return [custom_property_to_om_dict(d) for d in definitions][:limit]


@router.get("/metadata/types/customProperties")
async def grouped_custom_properties(
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """分组读：{entityType: CustomProperty[]}"""
    definitions = await custom_property_service.list_definitions(session)
    grouped: dict[str, list] = {}
    for definition in definitions:
        om_dict = custom_property_to_om_dict(definition)
        for entity_type in om_dict.get("entityType") or []:
            grouped.setdefault(entity_type, []).append(om_dict)
    return grouped


@router.get("/metadata/types/name/{entity_type}/customProperties")
async def custom_properties_by_entity_type(
    entity_type: str,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    definitions = await custom_property_service.list_definitions(
        session, entity_type=entity_type
    )
    return [custom_property_to_om_dict(d) for d in definitions]


@router.get("/metadata/types/name/{type_fqn:path}")
async def get_type_by_fqn(
    type_fqn: str,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """按类型名读（返回 {name, customProperties} 近似形态）"""
    definitions = await custom_property_service.list_definitions(
        session, entity_type=type_fqn
    )
    return {
        "name": type_fqn,
        "fullyQualifiedName": type_fqn,
        "customProperties": [custom_property_to_om_dict(d) for d in definitions],
    }


@router.patch("/metadata/types/{property_id}")
async def patch_type_om(
    property_id: str,
    body: list,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    """json-patch 近似：取 replace/add 的 value 合成更新（删除操作忽略，登记）"""
    from ontology.schemas.collaboration.collaboration import CustomPropertyUpdate

    changes: dict = {}
    for operation in body or []:
        path = str(operation.get("path", "")).lstrip("/")
        if operation.get("op") in {"add", "replace"} and path and "value" in operation:
            changes[path] = operation["value"]
    schema = CustomPropertyUpdate(**changes)
    definition = await _run(
        lambda: custom_property_service.update_definition(
            session, property_id, schema.model_dump(exclude_unset=True), user_id=user_id
        )
    )
    return custom_property_to_om_dict(definition)
