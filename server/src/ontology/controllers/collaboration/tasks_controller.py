"""任务域控制器（C10-B1 add-ontology-tasks-collaboration）

/tasks 契约对齐 OM TaskResource 形态（camelCase 裸体，无 code/data 包装）：
- 列表 → `{data, paging}`（前端读 `.data ?? []`）
- 计数 → `{"data": {状态桶}}`（信封形态，前端读 `.data`）
- 单对象/创建/resolve/close → 裸体

权限：读 `ontology:task:read`；创建 `ontology:task:write`；resolve/close 走
service 三通道（assignee ∪ creator ∪ ontology:task:write）；评论读写仅登录态。
挂载次序：本控制器必须置于 get_routers() 返回列表头部（域路由先于工厂铁律）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id, require_permission
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.schemas.collaboration.collaboration import (
    TaskClose,
    TaskCommentCreate,
    TaskCommentUpdate,
    TaskCreate,
    TaskFormFieldCreate,
    TaskFormFieldUpdate,
    TaskResolve,
)
from ontology.services.collaboration.task_service import (
    TASK_WRITE_PERMISSION,
    comment_to_om_dict,
    task_service,
    task_to_om_dict,
)

router = APIRouter()

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntitySpecNotFoundError: 404,
    EntityConflictError: 409,
    EntityValidationError: 400,
    TaskPermissionDeniedError: 403,
}


async def _run(action):
    """执行领域调用并映射领域异常为 HTTP 状态码（工厂 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


async def _has_task_write(session: AsyncSession, user_id: str) -> bool:
    """当前用户是否持有 ontology:task:write（resolve/close 第三通道）"""
    from iam.services import permission_check_service

    return bool(
        await permission_check_service.has_permission(session, user_id, TASK_WRITE_PERMISSION)
    )


@router.get("/tasks")
async def list_tasks(
    status: str | None = Query(None),
    task_type: str | None = Query(None, alias="type"),
    category: str | None = Query(None),
    assignee: str | None = Query(None),
    creator: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:task:read")),
):
    """任务列表：mine 视图由前端传 assignee/creator=当前用户实现"""
    return await task_service.list_tasks(
        session,
        status=status,
        task_type=task_type,
        category=category,
        assignee=assignee,
        creator=creator,
        limit=limit,
        offset=offset,
    )


@router.get("/tasks/count")
async def count_tasks(
    assignee: str | None = Query(None),
    creator: str | None = Query(None),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:task:read")),
):
    """按状态分桶计数（`{"data": {Open: n, ...}}` 五桶恒在）"""
    buckets = await task_service.count_tasks(session, assignee=assignee, creator=creator)
    return {"data": buckets}


# ========== 任务表单字段（C10 余项 B1 尾巴·IntakeForms 简化等价） ==========
# /tasks/form-fields 为单段路径，必须先于 /tasks/{task_id} 声明（贪婪单段路由吞并，
# /tasks/count 同律）；task_type 别名对齐前端语义。


@router.get("/tasks/form-fields")
async def list_task_form_fields(
    task_type: str | None = Query(None, alias="type"),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """按任务类型读取字段定义（读面登录态；type 缺省返回全部）"""
    from ontology.services.collaboration.task_form_service import field_to_om_dict, task_form_service

    if not task_type:
        return []
    fields = await _run(lambda: task_form_service.list_fields(session, task_type=task_type))
    return [field_to_om_dict(field) for field in fields]


@router.post("/tasks/form-fields")
async def create_task_form_field(
    schema: TaskFormFieldCreate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    from ontology.services.collaboration.task_form_service import field_to_om_dict, task_form_service

    field = await _run(
        lambda: task_form_service.create_field(session, schema, user_id=user_id)
    )
    return field_to_om_dict(field)


@router.put("/tasks/form-fields/{field_id}")
async def update_task_form_field(
    field_id: str,
    schema: TaskFormFieldUpdate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    from ontology.services.collaboration.task_form_service import field_to_om_dict, task_form_service

    changes = schema.model_dump(exclude_none=True)
    field = await _run(
        lambda: task_form_service.update_field(session, field_id, changes, user_id=user_id)
    )
    return field_to_om_dict(field)


@router.delete("/tasks/form-fields/{field_id}")
async def delete_task_form_field(
    field_id: str,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    from ontology.services.collaboration.task_form_service import task_form_service

    await _run(lambda: task_form_service.delete_field(session, field_id))
    return {"deleted": field_id}


@router.post("/tasks")
async def create_task(
    schema: TaskCreate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
    _perm: None = Depends(require_permission("ontology:task:write")),
):
    task = await _run(lambda: task_service.create_task(session, schema, user_id=user_id))
    return task_to_om_dict(task)


@router.get("/tasks/{task_id}")
async def get_task(
    task_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:task:read")),
):
    task = await _run(lambda: task_service.get_task(session, task_id))
    return task_to_om_dict(task)


@router.post("/tasks/{task_id}/resolve")
async def resolve_task(
    task_id: str,
    schema: TaskResolve,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    """resolve(Approved|Rejected)：权限三通道（不硬性要求 ontology:task:write）"""
    has_write = await _has_task_write(session, user_id)
    task = await _run(
        lambda: task_service.resolve_task(
            session, task_id, schema, user_id=user_id, has_write_permission=has_write
        )
    )
    return task_to_om_dict(task)


@router.post("/tasks/{task_id}/close")
async def close_task(
    task_id: str,
    schema: TaskClose,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    """close(Completed|Cancelled)：权限三通道，无实体副作用"""
    has_write = await _has_task_write(session, user_id)
    task = await _run(
        lambda: task_service.close_task(
            session,
            task_id,
            schema.status,
            user_id=user_id,
            comment=schema.comment,
            has_write_permission=has_write,
        )
    )
    return task_to_om_dict(task)


@router.get("/tasks/{task_id}/comments")
async def list_task_comments(
    task_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:task:read")),
):
    comments = await _run(lambda: task_service.list_comments(session, task_id))
    return [comment_to_om_dict(comment) for comment in comments]


@router.post("/tasks/{task_id}/comments")
async def add_task_comment(
    task_id: str,
    schema: TaskCommentCreate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    """任务评论：低门槛协作动作，仅登录态（OM 无独立权限码）"""
    comment = await _run(
        lambda: task_service.add_comment(session, task_id, schema.message, user_id=user_id)
    )
    return comment_to_om_dict(comment)


@router.put("/tasks/comments/{comment_id}")
async def update_task_comment(
    comment_id: str,
    schema: TaskCommentUpdate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    comment = await _run(
        lambda: task_service.update_comment(session, comment_id, schema.message, user_id=user_id)
    )
    return comment_to_om_dict(comment)


@router.delete("/tasks/comments/{comment_id}")
async def delete_task_comment(
    comment_id: str,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    await _run(lambda: task_service.delete_comment(session, comment_id, user_id=user_id))
    return {"deleted": comment_id}
