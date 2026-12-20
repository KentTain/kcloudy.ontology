"""会话线程域服务（C10-B1 add-ontology-tasks-collaboration）

实体会话线程与帖子：posts_count 同事务维护（不读时聚合——列表高频）；
线程与帖子仅创建人可删；reactions 切换（C10 余项 B1 尾巴，8 型枚举 toggle）。
about entityLink 解析与目标实体存在性校验复用 task 域同律（404）。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import (
    EntityNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.common.paging import build_paging
from ontology.models.collaboration import OmTask, OmThread, OmThreadPost
from ontology.registry import get_entity_spec
from ontology.schemas.collaboration.collaboration import ThreadCreate
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.quality.quality_service import parse_entity_link

# OM reaction.json reactionType 枚举照抄（8 型）
REACTION_TYPES = frozenset(
    {"thumbsUp", "thumbsDown", "hooray", "laugh", "confused", "heart", "rocket", "eyes"}
)


def _toggle_reaction_entries(
    entries: list, reaction_type: str, user_id: str
) -> list:
    """jsonb 整列读改写：同 user 同型 → 移除（toggle off）；否则追加条目"""
    kept = [
        entry
        for entry in (entries or [])
        if not (
            entry.get("reactionType") == reaction_type
            and (entry.get("user") or {}).get("id") == user_id
        )
    ]
    if len(kept) == len(entries or []):
        kept.append(
            {
                "reactionType": reaction_type,
                "user": {"id": user_id},
                "reactedAt": datetime.now(timezone.utc).isoformat(),
            }
        )
    return kept


def thread_to_om_dict(thread: OmThread, created_by_name: str | None = None) -> dict:
    """线程出站契约（camelCase，对齐 OM FeedResource 形态）"""
    return {
        "id": thread.id,
        "type": thread.type,
        "about": thread.about,
        "entityType": thread.entity_type,
        "entityId": thread.entity_id,
        "message": thread.message,
        "postsCount": thread.posts_count or 0,
        "resolved": thread.resolved,
        "reactions": thread.reactions or [],
        "createdBy": thread.created_by,
        "createdByName": created_by_name,
        "createdAt": thread.created_at.isoformat() if thread.created_at else None,
        "updatedAt": thread.updated_at.isoformat() if thread.updated_at else None,
    }


async def _created_by_names(session: AsyncSession, threads: list[OmThread]) -> dict[str, str]:
    """iam 用户批量解析（昵称/用户名 → createdByName，活动卡片署名显示）"""
    ids = sorted({thread.created_by for thread in threads if thread.created_by})
    if not ids:
        return {}
    from iam.services.user_service import user_service

    users = await user_service.get_users_by_ids(session, ids)
    return {user.id: (user.nickname or user.username) for user in users}


def post_to_om_dict(post: OmThreadPost) -> dict:
    """帖子出站契约"""
    return {
        "id": post.id,
        "threadId": post.thread_id,
        "message": post.message,
        "reactions": post.reactions or [],
        "createdBy": post.created_by,
        "createdAt": post.created_at.isoformat() if post.created_at else None,
    }


def task_to_thread_dict(task: OmTask, created_by_name: str | None = None) -> dict:
    """任务域映射线程出站形态（type=Task；OM 任务即线程）"""
    return {
        "id": task.id,
        "type": "Task",
        "about": task.about,
        "entityType": task.entity_type,
        "entityId": task.entity_id,
        "message": task.display_name or task.name,
        "postsCount": task.comment_count or 0,
        "resolved": task.status != "Open",
        "reactions": [],
        "createdBy": task.created_by,
        "createdByName": created_by_name,
        "createdAt": task.created_at.isoformat() if task.created_at else None,
        "updatedAt": task.updated_at.isoformat() if task.updated_at else None,
    }


class FeedService:
    """会话线程与帖子"""

    # ------------------------------------------------------------------
    # 线程
    # ------------------------------------------------------------------

    async def create_thread(
        self, session: AsyncSession, schema: ThreadCreate, *, user_id: str
    ) -> OmThread:
        """建线程：about entityLink 解析 + 目标实体存在性校验（404）

        Raises:
            EntityValidationError: entityLink 非法（400）
            EntityNotFoundError: 目标实体不存在或跨租户不可见（404）
        """
        try:
            entity_type, fqn = parse_entity_link(schema.about)
        except EntityNotFoundError as error:
            raise EntityValidationError(str(error)) from error
        repository = EntityRepository(get_entity_spec(entity_type))
        entity = await repository.get_by_fqn(session, fqn)
        if entity is None:
            raise EntityNotFoundError(f"{entity_type} 不存在: {fqn}")
        thread = OmThread(
            type=schema.type,
            about=schema.about,
            entity_type=entity_type,
            entity_id=entity.id,
            message=schema.message,
            created_by=user_id,
        )
        session.add(thread)
        await session.flush([thread])
        return thread

    async def list_threads(
        self,
        session: AsyncSession,
        *,
        about: str | None = None,
        limit: int = 10,
        offset: int = 0,
        type: str | None = None,
        task_status: str | None = None,
    ) -> dict:
        """线程列表（`{data, paging}` 契约，created_at 倒序；about 过滤实体）

        type 分型：Task 走任务域（OmTask）映射线程形态；Conversation/缺省查
        OmThread（缺省不过滤 type，兼容既有调用）。计数走
        ``func.count(OmThread.id)`` 保实体描述——子查询包装会丢
        column_descriptions，SELECT 自动租户过滤不介入。
        """
        if type == "Task":
            return await self.list_task_threads(
                session, about=about, task_status=task_status, limit=limit, offset=offset
            )
        conditions = [OmThread.about == about] if about else []
        if type:
            conditions.append(OmThread.type == type)
        total = await session.scalar(select(func.count(OmThread.id)).where(*conditions))
        query = select(OmThread).where(*conditions)
        rows = (
            (
                await session.execute(
                    query.order_by(OmThread.created_at.desc(), OmThread.id.desc())
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        names = await _created_by_names(session, list(rows))
        return {
            "data": [
                thread_to_om_dict(thread, names.get(thread.created_by)) for thread in rows
            ],
            "paging": build_paging(offset=offset, limit=limit, total=total or 0),
        }

    async def list_task_threads(
        self,
        session: AsyncSession,
        *,
        about: str | None = None,
        task_status: str | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> dict:
        """任务域（OmTask）映射线程形态（type=Task 列表；OM 任务即线程）"""
        conditions = [OmTask.about == about] if about else []
        if task_status == "Open":
            conditions.append(OmTask.status == "Open")
        elif task_status == "Closed":
            conditions.append(OmTask.status != "Open")
        total = await session.scalar(select(func.count(OmTask.id)).where(*conditions))
        rows = (
            (
                await session.execute(
                    select(OmTask)
                    .where(*conditions)
                    .order_by(OmTask.created_at.desc(), OmTask.id.desc())
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        names = await _created_by_names(session, rows)
        return {
            "data": [task_to_thread_dict(task, names.get(task.created_by)) for task in rows],
            "paging": build_paging(offset=offset, limit=limit, total=total or 0),
        }

    async def count_threads(self, session: AsyncSession, *, about: str | None = None) -> int:
        # count(实体列)：column_descriptions 暴露 ORM 实体，SELECT 自动租户过滤才介入
        query = select(func.count(OmThread.id))
        if about:
            query = query.where(OmThread.about == about)
        total = await session.scalar(query)
        return total or 0

    async def feed_counts(self, session: AsyncSession, *, about: str | None = None) -> dict:
        """OM FeedCountDTO 聚合形态（裸对象）：会话线程 + 任务域按 about 计数

        conversationCount 只计 OmThread type=Conversation（变更记录/评论）；
        任务计数走 OmTask（Open 即打开任务，余态归关闭）。mentionCount 未实现恒 0。
        """
        thread_conditions = [OmThread.type == "Conversation"]
        if about:
            thread_conditions.append(OmThread.about == about)
        conversation_count = (
            await session.scalar(select(func.count(OmThread.id)).where(*thread_conditions))
        ) or 0

        task_conditions = [OmTask.about == about] if about else []
        tasks_total = (
            await session.scalar(select(func.count(OmTask.id)).where(*task_conditions))
        ) or 0
        open_conditions = [*task_conditions, OmTask.status == "Open"]
        open_tasks = (
            await session.scalar(select(func.count(OmTask.id)).where(*open_conditions))
        ) or 0

        return {
            "totalCount": conversation_count + tasks_total,
            "conversationCount": conversation_count,
            "totalTasksCount": tasks_total,
            "openTaskCount": open_tasks,
            "closedTaskCount": tasks_total - open_tasks,
            "mentionCount": 0,
        }

    async def get_thread(self, session: AsyncSession, thread_id: str) -> OmThread:
        return await self.require_thread(session, thread_id)

    async def require_thread(self, session: AsyncSession, thread_id: str) -> OmThread:
        thread = await session.get(OmThread, thread_id)
        if thread is None:
            raise EntityNotFoundError(f"线程不存在: {thread_id}")
        return thread

    async def delete_thread(self, session: AsyncSession, thread_id: str, *, user_id: str) -> None:
        """线程删除（仅创建人；帖子级联同事务清理）"""
        thread = await self.require_thread(session, thread_id)
        if thread.created_by != user_id:
            raise TaskPermissionDeniedError(f"仅线程创建人可删除: {thread_id}")
        await session.execute(
            delete(OmThreadPost).where(OmThreadPost.thread_id == thread_id)
        )
        await session.delete(thread)
        await session.flush()

    # ------------------------------------------------------------------
    # 帖子（posts_count 同事务维护）
    # ------------------------------------------------------------------

    async def list_posts(self, session: AsyncSession, thread_id: str) -> list[OmThreadPost]:
        await self.require_thread(session, thread_id)
        result = await session.execute(
            select(OmThreadPost)
            .where(OmThreadPost.thread_id == thread_id)
            .order_by(OmThreadPost.created_at.asc(), OmThreadPost.id.asc())
        )
        return list(result.scalars().all())

    async def add_post(
        self, session: AsyncSession, thread_id: str, message: str, *, user_id: str
    ) -> OmThreadPost:
        thread = await self.require_thread(session, thread_id)
        post = OmThreadPost(thread_id=thread.id, message=message, created_by=user_id)
        session.add(post)
        thread.posts_count = (thread.posts_count or 0) + 1
        await session.flush([post, thread])
        return post

    async def update_post(
        self, session: AsyncSession, post_id: str, message: str, *, user_id: str
    ) -> OmThreadPost:
        """帖子编辑（仅创建人）"""
        post = await self.require_post(session, post_id)
        if post.created_by != user_id:
            raise TaskPermissionDeniedError(f"仅帖子创建人可编辑: {post_id}")
        post.message = message
        await session.flush([post])
        return post

    async def delete_post(self, session: AsyncSession, post_id: str, *, user_id: str) -> None:
        """帖子删除（仅创建人；posts_count 同事务回减）"""
        post = await self.require_post(session, post_id)
        if post.created_by != user_id:
            raise TaskPermissionDeniedError(f"仅帖子创建人可删除: {post_id}")
        thread = await self.require_thread(session, post.thread_id)
        thread.posts_count = max((thread.posts_count or 0) - 1, 0)
        await session.delete(post)
        await session.flush([thread])

    async def require_post(self, session: AsyncSession, post_id: str) -> OmThreadPost:
        post = await session.get(OmThreadPost, post_id)
        if post is None:
            raise EntityNotFoundError(f"帖子不存在: {post_id}")
        return post

    # ------------------------------------------------------------------
    # reactions 切换（C10 余项 B1 尾巴：8 型枚举 toggle，登录态即可）
    # ------------------------------------------------------------------

    def _require_reaction_type(self, reaction_type: str) -> None:
        if reaction_type not in REACTION_TYPES:
            raise EntityValidationError(
                f"reactionType 枚举外: {reaction_type}（合法 {sorted(REACTION_TYPES)}）"
            )

    async def toggle_thread_reaction(
        self, session: AsyncSession, thread_id: str, reaction_type: str, *, user_id: str
    ) -> OmThread:
        """线程级 reactions 切换（jsonb 整列读改写，同 user 同型再点取消）"""
        self._require_reaction_type(reaction_type)
        thread = await self.require_thread(session, thread_id)
        thread.reactions = _toggle_reaction_entries(
            list(thread.reactions or []), reaction_type, user_id
        )
        await session.flush([thread])
        return thread

    async def toggle_post_reaction(
        self,
        session: AsyncSession,
        thread_id: str,
        post_id: str,
        reaction_type: str,
        *,
        user_id: str,
    ) -> OmThreadPost:
        """帖子级 reactions 切换（post 须属于 thread，嵌套端点归属校验）"""
        self._require_reaction_type(reaction_type)
        post = await self.require_post(session, post_id)
        if post.thread_id != thread_id:
            raise EntityNotFoundError(f"帖子不属于线程: {post_id} != {thread_id}")
        post.reactions = _toggle_reaction_entries(
            list(post.reactions or []), reaction_type, user_id
        )
        await session.flush([post])
        return post


feed_service = FeedService()
