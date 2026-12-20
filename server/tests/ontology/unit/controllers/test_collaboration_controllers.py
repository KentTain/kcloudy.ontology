"""协作域控制器单元测试（C10-B1 任务 2.6/3.3）

契约形态（camelCase 裸体/`{data,paging}`/count 信封）、领域异常→HTTP
状态码映射（404/409/400/403）、resolve 权限第三通道计算。直接调用
handler（quality 契约测试同法），mock service 层。
"""

from unittest.mock import ANY, AsyncMock

import pytest
from fastapi import HTTPException

from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.controllers.collaboration import feed_controller, tasks_controller
from ontology.models.collaboration import OmAnnouncement, OmTask, OmThread
from ontology.schemas.collaboration.collaboration import (
    TaskCreate,
    TaskResolve,
    ThreadCreate,
)


def _session() -> AsyncMock:
    session = AsyncMock()
    session.info = {}
    return session


def _task() -> OmTask:
    return OmTask(
        id="task-1",
        name="DescriptionUpdate-pg.crm.public.orders",
        category="MetadataUpdate",
        type="DescriptionUpdate",
        status="Open",
        priority="Medium",
        about="<#E::table::pg.crm.public.orders>",
        entity_type="table",
        entity_id="e1",
        entity_fqn="pg.crm.public.orders",
        assignees=[{"id": "u1", "name": "alice"}],
        assignee_ids=["u1"],
        payload={"newValue": "v"},
        tenant_id="tenant-1",
        created_by="creator-1",
    )


def _thread() -> OmThread:
    return OmThread(
        id="th-1",
        type="Conversation",
        about="<#E::table::pg.crm.public.orders>",
        entity_type="table",
        entity_id="e1",
        message="首帖",
        posts_count=0,
        tenant_id="tenant-1",
        created_by="u1",
    )


@pytest.mark.unit
@pytest.mark.asyncio
class TestTasksControllerContract:
    async def test_create_returns_bare_camelcase(self, monkeypatch):
        task = _task()
        monkeypatch.setattr(
            tasks_controller.task_service, "create_task", AsyncMock(return_value=task)
        )
        schema = TaskCreate(type="DescriptionUpdate", about=task.about)
        body = await tasks_controller.create_task(schema, _session(), user_id="creator-1")
        assert body["entityFqn"] == "pg.crm.public.orders"
        assert body["commentCount"] == 0
        assert body["resolution"] is None

    async def test_create_missing_entity_maps_404(self, monkeypatch):
        async def raise_not_found(session, schema, *, user_id):
            raise EntityNotFoundError("table 不存在")

        monkeypatch.setattr(tasks_controller.task_service, "create_task", raise_not_found)
        schema = TaskCreate(type="Generic", about="<#E::table::none>")
        with pytest.raises(HTTPException) as exc:
            await tasks_controller.create_task(schema, _session(), user_id="u1")
        assert exc.value.status_code == 404

    async def test_list_passthrough_envelope(self, monkeypatch):
        payload = {"data": [{"id": "task-1"}], "paging": {"total": 1}}
        monkeypatch.setattr(
            tasks_controller.task_service,
            "list_tasks",
            AsyncMock(return_value=payload),
        )
        body = await tasks_controller.list_tasks(
            status="Open", task_type="Generic", session=_session()
        )
        assert body is payload

    async def test_count_envelope_shape(self, monkeypatch):
        buckets = {"Open": 2, "Approved": 1, "Rejected": 0, "Completed": 0, "Cancelled": 0}
        monkeypatch.setattr(
            tasks_controller.task_service,
            "count_tasks",
            AsyncMock(return_value=buckets),
        )
        body = await tasks_controller.count_tasks(session=_session())
        assert body == {"data": buckets}

    async def test_resolve_terminal_maps_409(self, monkeypatch):
        async def raise_conflict(*args, **kwargs):
            raise EntityConflictError("任务已处于终态")

        monkeypatch.setattr(tasks_controller.task_service, "resolve_task", raise_conflict)
        monkeypatch.setattr(
            tasks_controller, "_has_task_write", AsyncMock(return_value=True)
        )
        schema = TaskResolve(resolutionType="Rejected")
        with pytest.raises(HTTPException) as exc:
            await tasks_controller.resolve_task("task-1", schema, _session(), user_id="u1")
        assert exc.value.status_code == 409

    async def test_resolve_denied_maps_403(self, monkeypatch):
        async def raise_denied(*args, **kwargs):
            raise TaskPermissionDeniedError("权限不足")

        monkeypatch.setattr(tasks_controller.task_service, "resolve_task", raise_denied)
        monkeypatch.setattr(
            tasks_controller, "_has_task_write", AsyncMock(return_value=False)
        )
        with pytest.raises(HTTPException) as exc:
            await tasks_controller.resolve_task(
                "task-1", TaskResolve(resolutionType="Approved"), _session(), user_id="x"
            )
        assert exc.value.status_code == 403

    async def test_resolve_passes_write_channel(self, monkeypatch):
        """权限码持有者：has_write_permission=True 透传 service"""
        captured = {}

        async def fake_resolve(session, task_id, schema, *, user_id, has_write_permission):
            captured["has_write"] = has_write_permission
            return _task()

        monkeypatch.setattr(tasks_controller.task_service, "resolve_task", fake_resolve)
        monkeypatch.setattr(
            tasks_controller, "_has_task_write", AsyncMock(return_value=True)
        )
        await tasks_controller.resolve_task(
            "task-1", TaskResolve(resolutionType="Approved"), _session(), user_id="x"
        )
        assert captured["has_write"] is True


@pytest.mark.unit
@pytest.mark.asyncio
class TestFeedControllerContract:
    async def test_create_thread_bare_shape(self, monkeypatch):
        monkeypatch.setattr(
            feed_controller.feed_service, "create_thread", AsyncMock(return_value=_thread())
        )
        schema = ThreadCreate(about=_thread().about, message="hi")
        body = await feed_controller.create_thread(schema, _session(), user_id="u1")
        assert body["postsCount"] == 0
        assert body["createdBy"] == "u1"

    async def test_create_thread_malformed_maps_400(self, monkeypatch):
        async def raise_invalid(session, schema, *, user_id):
            raise EntityValidationError("非法 entityLink")

        monkeypatch.setattr(feed_controller.feed_service, "create_thread", raise_invalid)
        schema = ThreadCreate(about="bad", message="x")
        with pytest.raises(HTTPException) as exc:
            await feed_controller.create_thread(schema, _session(), user_id="u1")
        assert exc.value.status_code == 400

    async def test_delete_thread_denied_maps_403(self, monkeypatch):
        async def raise_denied(session, thread_id, *, user_id):
            raise TaskPermissionDeniedError("仅线程创建人可删除")

        monkeypatch.setattr(feed_controller.feed_service, "delete_thread", raise_denied)
        with pytest.raises(HTTPException) as exc:
            await feed_controller.delete_thread("th-1", _session(), user_id="x")
        assert exc.value.status_code == 403

    async def test_count_returns_feed_count_dto(self, monkeypatch):
        """OM FeedCountDTO 聚合形态：会话+任务域计数透传，about/entityLink 入参透传"""
        dto = {
            "totalCount": 7,
            "conversationCount": 3,
            "totalTasksCount": 4,
            "openTaskCount": 2,
            "closedTaskCount": 2,
            "mentionCount": 0,
        }
        counts_mock = AsyncMock(return_value=dto)
        monkeypatch.setattr(feed_controller.feed_service, "feed_counts", counts_mock)
        result = await feed_controller.count_threads(about="x", session=_session())
        assert result == dto
        # Controller 测试规范：不验证 service 调用参数，只断言 DTO 透传

    async def test_add_post_shape(self, monkeypatch):
        from ontology.models.collaboration import OmThreadPost

        post = OmThreadPost(
            id="p-1", thread_id="th-1", message="回帖", tenant_id="t", created_by="u2"
        )
        monkeypatch.setattr(
            feed_controller.feed_service, "add_post", AsyncMock(return_value=post)
        )
        from ontology.schemas.collaboration.collaboration import ThreadPostCreate

        body = await feed_controller.add_thread_post(
            "th-1", ThreadPostCreate(message="回帖"), _session(), user_id="u2"
        )
        assert body["threadId"] == "th-1"
        assert body["reactions"] == []

    async def test_toggle_thread_reactions_bare_shape(self, monkeypatch):
        thread = _thread()
        thread.reactions = [{"reactionType": "heart", "user": {"id": "u1"}, "reactedAt": "t"}]
        mock = AsyncMock(return_value=thread)
        monkeypatch.setattr(feed_controller.feed_service, "toggle_thread_reaction", mock)
        from ontology.schemas.collaboration.collaboration import ReactionToggle

        body = await feed_controller.toggle_thread_reactions(
            "th-1", ReactionToggle(reactionType="heart"), _session(), user_id="u1"
        )
        mock.assert_awaited_once_with(ANY, "th-1", "heart", user_id="u1")
        assert body["reactions"] == thread.reactions

    async def test_toggle_post_reactions_invalid_maps_400(self, monkeypatch):
        async def raise_invalid(session, thread_id, post_id, reaction_type, *, user_id):
            raise EntityValidationError("reactionType 枚举外")

        monkeypatch.setattr(
            feed_controller.feed_service, "toggle_post_reaction", raise_invalid
        )
        from ontology.schemas.collaboration.collaboration import ReactionToggle

        with pytest.raises(HTTPException) as exc:
            await feed_controller.toggle_thread_post_reactions(
                "th-1", "p-1", ReactionToggle(reactionType="sparkles"), _session(), user_id="u1"
            )
        assert exc.value.status_code == 400

    async def test_form_fields_list_by_type(self, monkeypatch):
        from ontology.models.collaboration import OmTaskFormField
        from ontology.services.collaboration.task_form_service import task_form_service as svc

        field = OmTaskFormField(
            id="f-1", task_type="RequestApproval", name="reason", label="申请理由",
            control="textarea", required=True, options=[], sort_order=0,
            tenant_id="t", created_by="u1",
        )
        monkeypatch.setattr(svc, "list_fields", AsyncMock(return_value=[field]))
        body = await tasks_controller.list_task_form_fields("RequestApproval", _session())
        assert body[0]["taskType"] == "RequestApproval"
        assert body[0]["required"] is True

    async def test_form_fields_create_conflict_maps_409(self, monkeypatch):
        from ontology.common.exceptions import EntityConflictError
        from ontology.services.collaboration.task_form_service import task_form_service as svc

        async def raise_conflict(session, schema, *, user_id=None):
            raise EntityConflictError("字段已存在")

        monkeypatch.setattr(svc, "create_field", raise_conflict)
        from ontology.schemas.collaboration.collaboration import TaskFormFieldCreate

        schema = TaskFormFieldCreate(taskType="Generic", name="x", label="x")
        with pytest.raises(HTTPException) as exc:
            await tasks_controller.create_task_form_field(schema, _session(), user_id="u1")
        assert exc.value.status_code == 409


@pytest.mark.unit
@pytest.mark.asyncio
class TestAnnouncementControllerContract:
    def _announcement(self):
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        return OmAnnouncement(
            id="a-1", name="notice", display_name="公告", description="md",
            entity_link="<#E::table::t>", entity_type="table", entity_id="e1",
            start_time=now - timedelta(hours=1), end_time=now + timedelta(hours=1),
            created_by="u1", tenant_id="tenant-1",
        )

    async def test_list_envelope_shape(self, monkeypatch):
        from ontology.controllers.collaboration import announcement_controller
        from ontology.services.collaboration.announcement_service import announcement_service as svc

        monkeypatch.setattr(
            svc, "list_announcements",
            AsyncMock(return_value={"data": [{"id": "a-1"}], "paging": {"total": 1}}),
        )
        body = await announcement_controller.list_announcements(
            entityLink="<#E::table::t>", active=True, session=_session()
        )
        assert body["paging"]["total"] == 1
        svc.list_announcements.assert_awaited_once()

    async def test_create_bare_camelcase_with_derived_status(self, monkeypatch):
        from ontology.controllers.collaboration import announcement_controller
        from ontology.services.collaboration.announcement_service import announcement_service as svc

        monkeypatch.setattr(
            svc, "create_announcement", AsyncMock(return_value=self._announcement())
        )
        from ontology.schemas.collaboration.collaboration import AnnouncementCreate

        schema = AnnouncementCreate(
            name="notice", entityLink="<#E::table::t>", startTime=1, endTime=2
        )
        body = await announcement_controller.create_announcement(schema, _session(), user_id="u1")
        assert body["status"] == "Active"
        assert isinstance(body["startTime"], int)

    async def test_delete_denied_maps_403(self, monkeypatch):
        from ontology.controllers.collaboration import announcement_controller
        from ontology.services.collaboration.announcement_service import announcement_service as svc

        async def raise_denied(session, announcement_id, *, user_id):
            raise TaskPermissionDeniedError("仅公告发布人可删除")

        monkeypatch.setattr(svc, "delete_announcement", raise_denied)
        with pytest.raises(HTTPException) as exc:
            await announcement_controller.delete_announcement("a-1", _session(), user_id="x")
        assert exc.value.status_code == 403
