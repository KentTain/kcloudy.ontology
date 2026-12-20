"""公告域服务（C10 余项 B1 尾巴，add-ontology-c10-remaining 组 3）

OM 2.0 Announcement 一等实体裁剪为域表（无逐版本回溯诉求，design §0）：
- status Active/Expired 读时派生（startTime <= now < endTime），不落库
- create：entityLink 复用 task 域解析律（非法 400 / 目标不存在 404）+ endTime>startTime
- delete：仅创建人（403）
- list：entityLink 精确过滤 + active 时间窗过滤（SQL 层），`{data, paging}` 契约
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import (
    EntityNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.common.paging import build_paging
from ontology.models.collaboration import OmAnnouncement
from ontology.registry import get_entity_spec
from ontology.schemas.collaboration.collaboration import AnnouncementCreate
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.quality.quality_service import parse_entity_link


def _epoch_ms_to_datetime(value: int) -> datetime:
    """OM epoch 毫秒 → 带时区 datetime"""
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc)


def _derive_status(announcement: OmAnnouncement, now: datetime | None = None) -> str:
    """Active/Expired 读时派生（startTime <= now < endTime）"""
    moment = now or datetime.now(timezone.utc)
    return "Active" if announcement.start_time <= moment < announcement.end_time else "Expired"


def announcement_to_om_dict(announcement: OmAnnouncement) -> dict:
    """公告出站契约（camelCase，epoch ms 回转 + status 派生）"""
    return {
        "id": announcement.id,
        "name": announcement.name,
        "displayName": announcement.display_name,
        "description": announcement.description,
        "entityLink": announcement.entity_link,
        "entityType": announcement.entity_type,
        "entityId": announcement.entity_id,
        "startTime": int(announcement.start_time.timestamp() * 1000),
        "endTime": int(announcement.end_time.timestamp() * 1000),
        "status": _derive_status(announcement),
        "createdBy": announcement.created_by,
        "createdAt": announcement.created_at.isoformat() if announcement.created_at else None,
    }


class AnnouncementService:
    """实体公告"""

    async def create_announcement(
        self, session: AsyncSession, schema: AnnouncementCreate, *, user_id: str
    ) -> OmAnnouncement:
        """建公告：entityLink 解析 + 目标实体存在性校验 + 时间窗校验

        Raises:
            EntityValidationError: entityLink 非法（400）或 endTime <= startTime（400）
            EntityNotFoundError: 目标实体不存在或跨租户不可见（404）
        """
        try:
            entity_type, fqn = parse_entity_link(schema.entityLink)
        except EntityNotFoundError as error:
            raise EntityValidationError(str(error)) from error
        repository = EntityRepository(get_entity_spec(entity_type))
        entity = await repository.get_by_fqn(session, fqn)
        if entity is None:
            raise EntityNotFoundError(f"{entity_type} 不存在: {fqn}")
        if schema.endTime <= schema.startTime:
            raise EntityValidationError("endTime 必须晚于 startTime")
        announcement = OmAnnouncement(
            name=schema.name,
            display_name=schema.displayName,
            description=schema.description,
            entity_link=schema.entityLink,
            entity_type=entity_type,
            entity_id=entity.id,
            start_time=_epoch_ms_to_datetime(schema.startTime),
            end_time=_epoch_ms_to_datetime(schema.endTime),
            created_by=user_id,
        )
        session.add(announcement)
        await session.flush([announcement])
        return announcement

    async def list_announcements(
        self,
        session: AsyncSession,
        *,
        entity_link: str | None = None,
        active: bool | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> dict:
        """公告列表（`{data, paging}`；active=True 仅返回时间窗内的公告）

        计数走 ``func.count(OmAnnouncement.id)`` 保实体描述——子查询包装形态
        会丢 column_descriptions，ORM 自动租户过滤不介入（task_service 同律）。
        """
        conditions = []
        if entity_link:
            conditions.append(OmAnnouncement.entity_link == entity_link)
        if active:
            now = datetime.now(timezone.utc)
            conditions.extend(
                [OmAnnouncement.start_time <= now, OmAnnouncement.end_time > now]
            )
        total = await session.scalar(
            select(func.count(OmAnnouncement.id)).where(*conditions)
        )
        rows = (
            (
                await session.execute(
                    select(OmAnnouncement)
                    .where(*conditions)
                    .order_by(
                        OmAnnouncement.start_time.desc(), OmAnnouncement.id.desc()
                    )
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return {
            "data": [announcement_to_om_dict(row) for row in rows],
            "paging": build_paging(offset=offset, limit=limit, total=total or 0),
        }

    async def delete_announcement(
        self, session: AsyncSession, announcement_id: str, *, user_id: str
    ) -> None:
        """公告删除（仅创建人）"""
        announcement = await session.get(OmAnnouncement, announcement_id)
        if announcement is None:
            raise EntityNotFoundError(f"公告不存在: {announcement_id}")
        if announcement.created_by != user_id:
            raise TaskPermissionDeniedError(f"仅公告发布人可删除: {announcement_id}")
        await session.delete(announcement)
        await session.flush()


announcement_service = AnnouncementService()
