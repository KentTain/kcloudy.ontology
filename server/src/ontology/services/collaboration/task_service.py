"""任务域服务（C10-B1 add-ontology-tasks-collaboration）

状态机 `Open → resolve(Approved|Rejected) | close(Completed|Cancelled)`，
终态不可逆（409）。resolve Approved 按 design D2 应用矩阵把建议值落到
目标实体，副作用统一经实体引擎（repository.update_entity，版本随写递增），
禁止绕过引擎直改 payload。

assignee 过滤走 assignee_ids ARRAY 列（jsonb assignees 的反规范化，
规避 JSONB containment 参数二次 dumps 陷阱，实施记录 §19 记档）。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntitySpecNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.common.paging import build_paging
from ontology.models.collaboration import OmTask, OmTaskComment
from ontology.registry import get_entity_spec
from ontology.schemas.collaboration.collaboration import TaskCreate
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.quality.quality_service import parse_entity_link

TASK_OPEN = "Open"
RESOLVE_TYPES = ("Approved", "Rejected")
CLOSE_TYPES = ("Completed", "Cancelled")
TERMINAL_STATUSES = frozenset((*RESOLVE_TYPES, *CLOSE_TYPES))
# count 端点分桶（Open + 四终态）
STATUS_BUCKETS = (TASK_OPEN, *RESOLVE_TYPES, *CLOSE_TYPES)

# name String(256) 长度上限（自动命名截断）
_MAX_NAME_LENGTH = 256

# resolve/close 权限第三通道的权限码
TASK_WRITE_PERMISSION = "ontology:task:write"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_assignees(assignees: list[dict] | None) -> tuple[list[dict], list[str]]:
    """受派人引用 [{id, name?}] 归一化：去重、补 name 缺省，同时产出 ID 列"""
    refs: list[dict] = []
    ids: list[str] = []
    for item in assignees or []:
        if isinstance(item, dict) and item.get("id"):
            if item["id"] in ids:
                continue
            refs.append({"id": item["id"], "name": item.get("name") or item["id"]})
            ids.append(item["id"])
    return refs, ids


def merge_tag_labels(existing: list, suggestions) -> list:
    """TagUpdate 顶层 tags 键值写（C2 customProperties 同路）

    建议值两种形态：{tagFqn: state} 映射或 TagLabel 列表；
    同 tagFqn 替换（含 state）、缺失追加（design「missing→add / exists→replace」）。
    """
    if isinstance(suggestions, dict):
        incoming = [
            {
                "tagFqn": fqn,
                "name": fqn.rsplit(".", 1)[-1],
                "source": "Classification",
                "labelType": "Manual",
                "state": state,
            }
            for fqn, state in suggestions.items()
        ]
    else:
        incoming = [dict(item) for item in suggestions or []]
    by_fqn = {label.get("tagFqn"): label for label in existing or []}
    for label in incoming:
        fqn = label.get("tagFqn")
        if not fqn:
            continue
        if fqn in by_fqn:
            merged = dict(by_fqn[fqn])
            merged.update({k: v for k, v in label.items() if v is not None})
            by_fqn[fqn] = merged
        else:
            by_fqn[fqn] = label
    return list(by_fqn.values())


def task_to_om_dict(task: OmTask) -> dict:
    """任务出站契约（camelCase，与 OM TaskResource 字段名对齐）"""
    return {
        "id": task.id,
        "name": task.name,
        "displayName": task.display_name,
        "description": task.description,
        "category": task.category,
        "type": task.type,
        "status": task.status,
        "priority": task.priority,
        "about": task.about,
        "entityType": task.entity_type,
        "entityId": task.entity_id,
        "entityFqn": task.entity_fqn,
        "assignees": task.assignees or [],
        "payload": task.payload or {},
        "resolution": task.resolution,
        "dueDate": task.due_date.isoformat() if task.due_date else None,
        "commentCount": task.comment_count or 0,
        "createdBy": task.created_by,
        "updatedBy": task.updated_by,
        "createdAt": task.created_at.isoformat() if task.created_at else None,
        "updatedAt": task.updated_at.isoformat() if task.updated_at else None,
    }


def comment_to_om_dict(comment: OmTaskComment) -> dict:
    """任务评论出站契约"""
    return {
        "id": comment.id,
        "taskId": comment.task_id,
        "message": comment.message,
        "createdBy": comment.created_by,
        "createdAt": comment.created_at.isoformat() if comment.created_at else None,
    }


class TaskService:
    """任务域：创建/列表/状态机/应用矩阵/评论"""

    # ------------------------------------------------------------------
    # 创建
    # ------------------------------------------------------------------

    async def create_task(
        self, session: AsyncSession, schema: TaskCreate, *, user_id: str
    ) -> OmTask:
        """创建任务：about entityLink 解析 + 目标实体存在性校验（404）

        Raises:
            EntityValidationError: entityLink 非法（400）
            EntitySpecNotFoundError: 实体类型未注册（404）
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

        refs, ids = normalize_assignees(schema.assignees)
        task = OmTask(
            name=(schema.name or f"{schema.type}-{fqn}")[:_MAX_NAME_LENGTH],
            display_name=schema.displayName,
            description=schema.description,
            category=schema.category,
            type=schema.type,
            status=TASK_OPEN,
            priority=schema.priority,
            about=schema.about,
            entity_type=entity_type,
            entity_id=entity.id,
            entity_fqn=entity.fully_qualified_name,
            assignees=refs,
            assignee_ids=ids,
            payload=schema.payload or {},
            due_date=schema.dueDate,
            created_by=user_id,
            updated_by=user_id,
        )
        session.add(task)
        await session.flush([task])
        # server_default 列（created_at/updated_at）flush 后过期；出站序列化
        # 在控制器同步上下文执行，惰性刷新触发 MissingGreenlet——此处回读补齐
        await session.refresh(task)
        return task

    # ------------------------------------------------------------------
    # 列表与计数
    # ------------------------------------------------------------------

    async def list_tasks(
        self,
        session: AsyncSession,
        *,
        status: str | None = None,
        task_type: str | None = None,
        category: str | None = None,
        assignee: str | None = None,
        creator: str | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> dict:
        """任务列表（`{data, paging}` 契约，created_at 倒序）"""
        query = self._filtered_query(
            status=status, task_type=task_type, category=category, assignee=assignee, creator=creator
        )
        # count(实体列) 而非 select_from 子查询：column_descriptions 须暴露
        # ORM 实体，SELECT 自动租户过滤（with_loader_criteria）才会介入
        count_query = select(func.count(OmTask.id))
        for condition in self._filter_conditions(
            status=status, task_type=task_type, category=category, assignee=assignee, creator=creator
        ):
            count_query = count_query.where(condition)
        total = await session.scalar(count_query)
        rows = (
            (
                await session.execute(
                    query.order_by(OmTask.created_at.desc(), OmTask.id.desc())
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return {
            "data": [task_to_om_dict(task) for task in rows],
            "paging": build_paging(offset=offset, limit=limit, total=total or 0),
        }

    async def count_tasks(
        self,
        session: AsyncSession,
        *,
        assignee: str | None = None,
        creator: str | None = None,
    ) -> dict:
        """按状态分桶计数（五桶恒在，缺桶补零）"""
        query = select(OmTask.status, func.count(OmTask.id)).group_by(OmTask.status)
        for condition in self._filter_conditions(assignee=assignee, creator=creator):
            query = query.where(condition)
        rows = (await session.execute(query)).all()
        counts = {status: count for status, count in rows}
        return {bucket: counts.get(bucket, 0) for bucket in STATUS_BUCKETS}

    def _filter_conditions(
        self,
        *,
        status: str | None = None,
        task_type: str | None = None,
        category: str | None = None,
        assignee: str | None = None,
        creator: str | None = None,
    ) -> list:
        conditions = []
        if status:
            conditions.append(OmTask.status == status)
        if task_type:
            conditions.append(OmTask.type == task_type)
        if category:
            conditions.append(OmTask.category == category)
        if assignee:
            # ARRAY 列 any 过滤（GIN 索引可命中），不走 jsonb containment
            conditions.append(OmTask.assignee_ids.any(assignee))
        if creator:
            conditions.append(OmTask.created_by == creator)
        return conditions

    def _filtered_query(
        self,
        *,
        status: str | None = None,
        task_type: str | None = None,
        category: str | None = None,
        assignee: str | None = None,
        creator: str | None = None,
    ):
        query = select(OmTask)
        for condition in self._filter_conditions(
            status=status,
            task_type=task_type,
            category=category,
            assignee=assignee,
            creator=creator,
        ):
            query = query.where(condition)
        return query

    async def get_task(self, session: AsyncSession, task_id: str) -> OmTask:
        return await self.require_task(session, task_id)

    async def require_task(self, session: AsyncSession, task_id: str) -> OmTask:
        task = await session.get(OmTask, task_id)
        if task is None:
            raise EntityNotFoundError(f"任务不存在: {task_id}")
        return task

    # ------------------------------------------------------------------
    # 状态机：resolve / close
    # ------------------------------------------------------------------

    async def resolve_task(
        self,
        session: AsyncSession,
        task_id: str,
        schema,
        *,
        user_id: str,
        has_write_permission: bool = False,
    ) -> OmTask:
        """resolve(Approved|Rejected)：权限三通道 + 终态 409 + 应用矩阵

        Raises:
            EntityNotFoundError: 任务不存在（404）
            TaskPermissionDeniedError: 非 assignee/creator/权限码持有者（403）
            EntityConflictError: 已终态（409）
        """
        task = await self.require_task(session, task_id)
        self._ensure_operator(task, user_id, has_write_permission)
        self._ensure_open(task)
        # newValue 覆盖链：resolve 请求携带 > 创建时建议值（design D2）
        new_value = schema.newValue
        if new_value is None:
            new_value = (task.payload or {}).get("newValue")
        # 副作用先于任务状态落库（quality put_result 同律：副作用内 select
        # 触发 autoflush 时任务行不携带未完成的终态）
        await self._apply_resolution(session, task, schema.resolutionType, new_value)
        task.status = schema.resolutionType
        task.resolution = {
            "type": schema.resolutionType,
            "resolvedBy": user_id,
            "resolvedAt": _utcnow().isoformat(),
            "comment": schema.comment,
        }
        task.updated_by = user_id
        await session.flush([task])
        # updated_at 为 server_default，flush 后过期；同 create_task 回读补齐
        await session.refresh(task)
        return task

    async def close_task(
        self,
        session: AsyncSession,
        task_id: str,
        status: str,
        *,
        user_id: str,
        comment: str | None = None,
        has_write_permission: bool = False,
    ) -> OmTask:
        """close(Completed|Cancelled)：无实体副作用，仅记录 resolution

        Raises:
            EntityNotFoundError: 任务不存在（404）
            TaskPermissionDeniedError: 权限不足（403）
            EntityConflictError: 已终态（409）
            EntityValidationError: status 不在 close 值域（400）
        """
        if status not in CLOSE_TYPES:
            raise EntityValidationError(f"非法 close 状态: {status}（须为 {'/'.join(CLOSE_TYPES)}）")
        task = await self.require_task(session, task_id)
        self._ensure_operator(task, user_id, has_write_permission)
        self._ensure_open(task)
        task.status = status
        task.resolution = {
            "type": status,
            "resolvedBy": user_id,
            "resolvedAt": _utcnow().isoformat(),
            "comment": comment,
        }
        task.updated_by = user_id
        await session.flush([task])
        await session.refresh(task)
        return task

    def _ensure_operator(self, task: OmTask, user_id: str, has_write_permission: bool) -> None:
        """resolve/close 权限三通道：assignee ∪ creator ∪ ontology:task:write"""
        if (
            user_id != task.created_by
            and user_id not in (task.assignee_ids or [])
            and not has_write_permission
        ):
            raise TaskPermissionDeniedError(
                f"仅 assignee/创建人/ontology:task:write 持有者可操作任务: {task.id}"
            )

    def _ensure_open(self, task: OmTask) -> None:
        if task.status != TASK_OPEN:
            raise EntityConflictError(f"任务已处于终态 {task.status}: {task.id}")

    async def _apply_resolution(
        self,
        session: AsyncSession,
        task: OmTask,
        resolution_type: str,
        new_value,
    ) -> None:
        """resolve 应用矩阵（design D2）

        Rejected 对 DescriptionUpdate/TagUpdate 无副作用；GlossaryApproval
        双向流转 term.status（Approved→Approved / Rejected→Rejected）。
        """
        if task.type not in ("DescriptionUpdate", "TagUpdate", "GlossaryApproval"):
            return  # RequestApproval / Generic 仅记录 resolution
        if task.type in ("DescriptionUpdate", "TagUpdate") and (
            resolution_type == "Rejected" or new_value is None
        ):
            return  # 拒绝或无建议值：仅记录
        repository = EntityRepository(get_entity_spec(task.entity_type))
        entity = await repository.require_by_id(session, task.entity_id)
        payload = dict(entity.payload or {})
        if task.type == "DescriptionUpdate":
            payload["description"] = new_value
        elif task.type == "TagUpdate":
            payload["tags"] = merge_tag_labels(payload.get("tags") or [], new_value)
        else:  # GlossaryApproval：状态随 resolutionType 流转（Approved/Rejected）
            payload["status"] = resolution_type
        await repository.update_entity(session, entity.id, payload=payload)

    # ------------------------------------------------------------------
    # 任务评论（comment_count 同事务维护）
    # ------------------------------------------------------------------

    async def add_comment(
        self, session: AsyncSession, task_id: str, message: str, *, user_id: str
    ) -> OmTaskComment:
        task = await self.require_task(session, task_id)
        comment = OmTaskComment(task_id=task.id, message=message, created_by=user_id)
        session.add(comment)
        task.comment_count = (task.comment_count or 0) + 1
        await session.flush([comment, task])
        await session.refresh(comment)
        return comment

    async def list_comments(self, session: AsyncSession, task_id: str) -> list[OmTaskComment]:
        await self.require_task(session, task_id)
        result = await session.execute(
            select(OmTaskComment)
            .where(OmTaskComment.task_id == task_id)
            .order_by(OmTaskComment.created_at.asc(), OmTaskComment.id.asc())
        )
        return list(result.scalars().all())

    async def update_comment(
        self, session: AsyncSession, comment_id: str, message: str, *, user_id: str
    ) -> OmTaskComment:
        """评论编辑（仅创建人）"""
        comment = await self.require_comment(session, comment_id)
        if comment.created_by != user_id:
            raise TaskPermissionDeniedError(f"仅评论创建人可编辑: {comment_id}")
        comment.message = message
        await session.flush([comment])
        return comment

    async def delete_comment(self, session: AsyncSession, comment_id: str, *, user_id: str) -> None:
        """评论删除（仅创建人；comment_count 同事务回减）"""
        comment = await self.require_comment(session, comment_id)
        if comment.created_by != user_id:
            raise TaskPermissionDeniedError(f"仅评论创建人可删除: {comment_id}")
        task = await self.require_task(session, comment.task_id)
        task.comment_count = max((task.comment_count or 0) - 1, 0)
        await session.delete(comment)
        await session.flush([task])

    async def require_comment(self, session: AsyncSession, comment_id: str) -> OmTaskComment:
        comment = await session.get(OmTaskComment, comment_id)
        if comment is None:
            raise EntityNotFoundError(f"任务评论不存在: {comment_id}")
        return comment


task_service = TaskService()
