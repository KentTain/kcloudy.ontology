"""公告域服务单元测试（C10 余项 B1 尾巴，add-ontology-c10-remaining 组 3）

契约（camelCase）：create body {name, displayName?, description, entityLink,
startTime/endTime(epoch ms)}；status Active/Expired 读时派生
（startTime <= now < endTime）；list entityLink/active 过滤；删除仅创建人 403。
mock 会话，真库行为由集成测试盯防。
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import ontology.services.collaboration.announcement_service as ans
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.models.collaboration import OmAnnouncement
from ontology.schemas.collaboration.collaboration import AnnouncementCreate
from ontology.services.collaboration.announcement_service import announcement_service, announcement_to_om_dict

TABLE_LINK = "<#E::table::pg.crm.public.orders>"


def _result(first=None, all_=None) -> MagicMock:
    result = MagicMock()
    result.scalars.return_value.first.return_value = first
    result.scalars.return_value.all.return_value = all_ or []
    return result


def _session() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.delete = AsyncMock()
    session.info = {}
    return session


def _patch_repo(monkeypatch, *, entity) -> None:
    async def fake_get_by_fqn(self, session, fqn, **kwargs):
        return entity

    monkeypatch.setattr(ans.EntityRepository, "get_by_fqn", fake_get_by_fqn)


def _entity() -> SimpleNamespace:
    return SimpleNamespace(id="e1", fully_qualified_name="pg.crm.public.orders")


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def _announcement(**overrides) -> OmAnnouncement:
    now = datetime.now(timezone.utc)
    defaults = dict(
        name="maint-notice",
        display_name="维护公告",
        description="**今晚停机**",
        entity_link=TABLE_LINK,
        entity_type="table",
        entity_id="e1",
        start_time=now - timedelta(hours=1),
        end_time=now + timedelta(hours=1),
        created_by="u1",
        tenant_id="tenant-1",
    )
    defaults.update(overrides)
    return OmAnnouncement(**defaults)


@pytest.mark.unit
@pytest.mark.asyncio
class TestAnnouncementCreate:
    async def test_create_happy_epoch_ms_to_datetime(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_entity())
        session = _session()
        now = _now_ms()
        schema = AnnouncementCreate(
            name="maint-notice",
            entityLink=TABLE_LINK,
            startTime=now - 3_600_000,
            endTime=now + 3_600_000,
            description="停机",
        )
        announcement = await announcement_service.create_announcement(
            session, schema, user_id="u1"
        )
        assert announcement.entity_type == "table"
        assert announcement.entity_id == "e1"
        assert announcement.start_time.timestamp() * 1000 == now - 3_600_000
        session.add.assert_called_once()

    async def test_create_malformed_link_400(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_entity())
        now = _now_ms()
        schema = AnnouncementCreate(
            name="x", entityLink="bad", startTime=now, endTime=now + 1
        )
        with pytest.raises(EntityValidationError):
            await announcement_service.create_announcement(_session(), schema, user_id="u1")

    async def test_create_entity_missing_404(self, monkeypatch):
        _patch_repo(monkeypatch, entity=None)
        now = _now_ms()
        schema = AnnouncementCreate(
            name="x", entityLink=TABLE_LINK, startTime=now, endTime=now + 1
        )
        with pytest.raises(EntityNotFoundError):
            await announcement_service.create_announcement(_session(), schema, user_id="u1")

    async def test_create_end_before_start_400(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_entity())
        now = _now_ms()
        schema = AnnouncementCreate(
            name="x", entityLink=TABLE_LINK, startTime=now + 10_000, endTime=now
        )
        with pytest.raises(EntityValidationError):
            await announcement_service.create_announcement(_session(), schema, user_id="u1")


@pytest.mark.unit
@pytest.mark.asyncio
class TestAnnouncementList:
    async def test_list_active_filter_and_envelope(self):
        active = _announcement()
        expired = _announcement(
            name="old",
            start_time=datetime.now(timezone.utc) - timedelta(days=2),
            end_time=datetime.now(timezone.utc) - timedelta(days=1),
        )
        session = _session()
        session.execute = AsyncMock(return_value=_result(all_=[active, expired]))
        session.scalar = AsyncMock(return_value=2)
        result = await announcement_service.list_announcements(session, active=True)
        # active 过滤在 SQL 层（where 子句携带时间窗参数），mock 直通两行后由读面派生 status
        assert result["paging"]["total"] == 2
        statuses = {row["name"]: row["status"] for row in result["data"]}
        assert statuses["maint-notice"] == "Active"
        assert statuses["old"] == "Expired"

    async def test_to_om_dict_shape_epoch_ms_roundtrip(self):
        now = datetime.now(timezone.utc)
        data = announcement_to_om_dict(
            _announcement(start_time=now - timedelta(hours=1), end_time=now + timedelta(hours=1))
        )
        assert data["entityLink"] == TABLE_LINK
        assert data["createdBy"] == "u1"
        assert data["status"] == "Active"
        assert isinstance(data["startTime"], int)
        assert data["endTime"] > data["startTime"]

    async def test_delete_only_creator(self):
        announcement = _announcement()
        session = _session()
        session.get = AsyncMock(return_value=announcement)
        with pytest.raises(TaskPermissionDeniedError):
            await announcement_service.delete_announcement(session, "a1", user_id="stranger")
        await announcement_service.delete_announcement(session, "a1", user_id="u1")
        session.delete.assert_called_once_with(announcement)
