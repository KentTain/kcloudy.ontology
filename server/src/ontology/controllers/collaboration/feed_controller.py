"""会话线程域控制器（C10-B1 add-ontology-tasks-collaboration）

/feed 契约对齐 OM FeedResource 形态（camelCase 裸体）：
- 列表 → `{data, paging}`（about 过滤目标实体 entityLink）
- count → 裸整数
- 线程/帖子 CRUD → 裸体

线程与帖子读写仅要求登录态（评论是低门槛协作动作，OM 亦无独立权限码），
删除权（创建人）在 service 层校验。
挂载次序：本控制器必须置于 get_routers() 返回列表头部（域路由先于工厂铁律）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from iam.dependencies import get_current_user_id
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.schemas.collaboration.collaboration import (
    ReactionToggle,
    ThreadCreate,
    ThreadPostCreate,
    ThreadPostUpdate,
)
from ontology.services.collaboration.feed_service import feed_service, post_to_om_dict, thread_to_om_dict

router = APIRouter()

_ERROR_STATUS: dict[type, int] = {
    EntityNotFoundError: 404,
    EntitySpecNotFoundError: 404,
    EntityValidationError: 400,
    TaskPermissionDeniedError: 403,
}


async def _run(action):
    """执行领域调用并映射领域异常为 HTTP 状态码（工厂 _run 同律）"""
    try:
        return await action()
    except tuple(_ERROR_STATUS) as error:
        raise HTTPException(status_code=_ERROR_STATUS[type(error)], detail=str(error)) from error


@router.post("/feed")
async def create_thread(
    schema: ThreadCreate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    thread = await _run(lambda: feed_service.create_thread(session, schema, user_id=user_id))
    return thread_to_om_dict(thread)


@router.get("/feed")
async def list_threads(
    # OM 契约参数名 entityLink（vendor ometa getThreads）；about 为本域早期形态，兜底兼容
    about: str | None = Query(None),
    entityLink: str | None = Query(None),
    type: str | None = Query(None),
    taskStatus: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """线程列表：about/entityLink 过滤目标实体，type 分型（Conversation/Task）"""
    return await feed_service.list_threads(
        session,
        about=entityLink or about,
        limit=limit,
        offset=offset,
        type=type,
        task_status=taskStatus,
    )


# count 为单段路径，须先于 /feed/{thread_id} 声明（贪婪单段路由吞并）
@router.get("/feed/count")
async def count_threads(
    about: str | None = Query(None),
    entityLink: str | None = Query(None),
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    """OM FeedCountDTO 聚合形态（会话 + 任务域按 about 计数）"""
    return await feed_service.feed_counts(session, about=entityLink or about)


@router.get("/feed/{thread_id}")
async def get_thread(
    thread_id: str,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    thread = await _run(lambda: feed_service.get_thread(session, thread_id))
    return thread_to_om_dict(thread)


@router.delete("/feed/{thread_id}")
async def delete_thread(
    thread_id: str,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    await _run(lambda: feed_service.delete_thread(session, thread_id, user_id=user_id))
    return {"deleted": thread_id}


@router.get("/feed/{thread_id}/posts")
async def list_thread_posts(
    thread_id: str,
    session: AsyncSession = Depends(get_db_session),
    _user: str = Depends(get_current_user_id),
):
    posts = await _run(lambda: feed_service.list_posts(session, thread_id))
    return [post_to_om_dict(post) for post in posts]


@router.post("/feed/{thread_id}/posts")
async def add_thread_post(
    thread_id: str,
    schema: ThreadPostCreate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    post = await _run(
        lambda: feed_service.add_post(session, thread_id, schema.message, user_id=user_id)
    )
    return post_to_om_dict(post)


@router.put("/feed/posts/{post_id}")
async def update_thread_post(
    post_id: str,
    schema: ThreadPostUpdate,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    post = await _run(
        lambda: feed_service.update_post(session, post_id, schema.message, user_id=user_id)
    )
    return post_to_om_dict(post)


@router.delete("/feed/posts/{post_id}")
async def delete_thread_post(
    post_id: str,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    await _run(lambda: feed_service.delete_post(session, post_id, user_id=user_id))
    return {"deleted": post_id}


# ========== reactions 切换（C10 余项 B1 尾巴：OM 2.0 ActivityResource 等价端点） ==========
# 路径为多段字面量（threads/...），与 /feed/{thread_id} 单段贪婪路由无交集


@router.put("/feed/threads/{thread_id}/reactions")
async def toggle_thread_reactions(
    thread_id: str,
    schema: ReactionToggle,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    """线程级 reactions 切换：body {reactionType}，返回更新后的线程（含 reactions）"""
    thread = await _run(
        lambda: feed_service.toggle_thread_reaction(
            session, thread_id, schema.reactionType, user_id=user_id
        )
    )
    return thread_to_om_dict(thread)


@router.put("/feed/threads/{thread_id}/posts/{post_id}/reactions")
async def toggle_thread_post_reactions(
    thread_id: str,
    post_id: str,
    schema: ReactionToggle,
    session: AsyncSession = Depends(get_db_session),
    user_id: str = Depends(get_current_user_id),
):
    """帖子级 reactions 切换（post 须属于 thread，404 归属校验在 service）"""
    post = await _run(
        lambda: feed_service.toggle_post_reaction(
            session, thread_id, post_id, schema.reactionType, user_id=user_id
        )
    )
    return post_to_om_dict(post)
