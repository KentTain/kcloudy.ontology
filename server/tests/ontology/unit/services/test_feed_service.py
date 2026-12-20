"""会话线程域服务单元测试（C10-B1 任务 3.3）

线程/帖子 CRUD、posts_count 同事务维护、创建人删除权、按实体过滤。
mock 会话，真库行为由集成测试盯防。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import ontology.services.collaboration.feed_service as fds
from ontology.common.exceptions import (
    EntityNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.models.collaboration import OmTask, OmThread, OmThreadPost
from ontology.schemas.collaboration.collaboration import ThreadCreate
from ontology.services.collaboration.feed_service import feed_service, thread_to_om_dict

TABLE_LINK = "<#E::table::pg.crm.public.orders>"
TABLE_FQN = "pg.crm.public.orders"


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


def _patch_repo(monkeypatch, *, entity):
    async def fake_get_by_fqn(self, session, fqn, **kwargs):
        return entity

    monkeypatch.setattr(fds.EntityRepository, "get_by_fqn", fake_get_by_fqn)


def _entity() -> SimpleNamespace:
    return SimpleNamespace(id="e1", fully_qualified_name=TABLE_FQN)


def _thread(**overrides) -> OmThread:
    defaults = dict(
        type="Conversation",
        about=TABLE_LINK,
        entity_type="table",
        entity_id="e1",
        message="首帖",
        posts_count=0,
        resolved=False,
        created_by="u1",
        tenant_id="tenant-1",
    )
    defaults.update(overrides)
    return OmThread(**defaults)


@pytest.mark.unit
@pytest.mark.asyncio
class TestThreadCrud:
    async def test_create_thread_happy(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_entity())
        session = _session()
        schema = ThreadCreate(about=TABLE_LINK, message="讨论一下")
        thread = await feed_service.create_thread(session, schema, user_id="u1")
        assert thread.entity_id == "e1"
        assert thread.type == "Conversation"
        session.add.assert_called_once()

    async def test_create_thread_malformed_link_400(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_entity())
        schema = ThreadCreate(about="not-a-link", message="x")
        with pytest.raises(EntityValidationError):
            await feed_service.create_thread(_session(), schema, user_id="u1")

    async def test_create_thread_entity_missing_404(self, monkeypatch):
        _patch_repo(monkeypatch, entity=None)
        schema = ThreadCreate(about=TABLE_LINK, message="x")
        with pytest.raises(EntityNotFoundError):
            await feed_service.create_thread(_session(), schema, user_id="u1")

    async def test_list_threads_about_filter_envelope(self, monkeypatch):
        threads = [_thread(), _thread(about="<#E::table::other>")]
        session = _session()
        session.execute = AsyncMock(return_value=_result(all_=threads))
        session.scalar = AsyncMock(return_value=2)

        async def fake_created_by_names(_session, rows):
            return {}

        monkeypatch.setattr(fds, "_created_by_names", fake_created_by_names)
        result = await feed_service.list_threads(session, about=TABLE_LINK, limit=10)
        assert len(result["data"]) == 2
        assert result["paging"]["total"] == 2

    async def test_delete_thread_only_creator(self):
        thread = _thread()
        session = _session()
        session.get = AsyncMock(return_value=thread)
        with pytest.raises(TaskPermissionDeniedError):
            await feed_service.delete_thread(session, "th1", user_id="stranger")
        # 创建人删除：帖子级联 + 线程删除均被调用
        await feed_service.delete_thread(session, "th1", user_id="u1")
        session.delete.assert_called_once_with(thread)
        assert session.execute.await_count >= 1

    async def test_thread_to_om_dict_shape(self):
        data = thread_to_om_dict(_thread(posts_count=4))
        assert data["postsCount"] == 4
        assert data["entityType"] == "table"


@pytest.mark.unit
@pytest.mark.asyncio
class TestPostCrud:
    async def test_add_post_increments_count(self):
        thread = _thread(posts_count=1)
        session = _session()
        session.get = AsyncMock(return_value=thread)
        post = await feed_service.add_post(session, "th1", "回帖", user_id="u2")
        assert post.message == "回帖"
        assert thread.posts_count == 2

    async def test_delete_post_decrements_and_guards_creator(self):
        thread = _thread(posts_count=2)
        post = OmThreadPost(thread_id="th1", message="p", created_by="u2", tenant_id="t")
        session = _session()
        session.get = AsyncMock(side_effect=[post, thread])
        with pytest.raises(TaskPermissionDeniedError):
            await feed_service.delete_post(session, "p1", user_id="stranger")
        session.get = AsyncMock(side_effect=[post, thread])
        await feed_service.delete_post(session, "p1", user_id="u2")
        assert thread.posts_count == 1
        session.delete.assert_called_once_with(post)

    async def test_update_post_guards_creator(self):
        post = OmThreadPost(thread_id="th1", message="p", created_by="u2", tenant_id="t")
        session = _session()
        session.get = AsyncMock(return_value=post)
        with pytest.raises(TaskPermissionDeniedError):
            await feed_service.update_post(session, "p1", "改", user_id="stranger")
        updated = await feed_service.update_post(session, "p1", "改", user_id="u2")
        assert updated.message == "改"

    async def test_list_posts_requires_thread(self):
        session = _session()
        session.get = AsyncMock(return_value=None)
        with pytest.raises(EntityNotFoundError):
            await feed_service.list_posts(session, "missing")


@pytest.mark.unit
@pytest.mark.asyncio
class TestReactions:
    """reactions 切换语义（C10 余项 B1 尾巴）：同 user 同型再点取消、8 型枚举外 400、jsonb 整列读改写"""

    def _post(self, reactions=None) -> OmThreadPost:
        return OmThreadPost(
            thread_id="th1", message="p", reactions=reactions or [], created_by="u2", tenant_id="t"
        )

    async def test_toggle_post_reaction_add_then_toggle_off(self):
        post = self._post()
        session = _session()
        session.get = AsyncMock(return_value=post)
        await feed_service.toggle_post_reaction(
            session, "th1", "p1", "heart", user_id="u1"
        )
        assert len(post.reactions) == 1
        entry = post.reactions[0]
        assert entry["reactionType"] == "heart"
        assert entry["user"] == {"id": "u1"}
        assert entry.get("reactedAt")
        # 同 user 同型再点 → 切换取消
        await feed_service.toggle_post_reaction(
            session, "th1", "p1", "heart", user_id="u1"
        )
        assert post.reactions == []

    async def test_toggle_post_reaction_multi_user_and_multi_type(self):
        post = self._post(
            reactions=[{"reactionType": "heart", "user": {"id": "u2"}, "reactedAt": "x"}]
        )
        session = _session()
        session.get = AsyncMock(return_value=post)
        await feed_service.toggle_post_reaction(
            session, "th1", "p1", "heart", user_id="u1"
        )
        await feed_service.toggle_post_reaction(
            session, "th1", "p1", "rocket", user_id="u1"
        )
        assert {e["reactionType"] for e in post.reactions} == {"heart", "rocket"}
        assert len(post.reactions) == 3

    async def test_toggle_post_reaction_invalid_type_400(self):
        post = self._post()
        session = _session()
        session.get = AsyncMock(return_value=post)
        with pytest.raises(EntityValidationError):
            await feed_service.toggle_post_reaction(
                session, "th1", "p1", "sparkles", user_id="u1"
            )

    async def test_toggle_post_reaction_wrong_thread_404(self):
        post = OmThreadPost(thread_id="other", message="p", created_by="u2", tenant_id="t")
        session = _session()
        session.get = AsyncMock(return_value=post)
        with pytest.raises(EntityNotFoundError):
            await feed_service.toggle_post_reaction(
                session, "th1", "p1", "heart", user_id="u1"
            )

    async def test_toggle_thread_reaction_semantics_and_read_shape(self):
        thread = _thread()
        session = _session()
        session.get = AsyncMock(return_value=thread)
        await feed_service.toggle_thread_reaction(session, "th1", "thumbsUp", user_id="u1")
        assert thread.reactions[0]["reactionType"] == "thumbsUp"
        data = thread_to_om_dict(thread)
        assert data["reactions"] == thread.reactions
        # 同型再点取消
        await feed_service.toggle_thread_reaction(session, "th1", "thumbsUp", user_id="u1")
        assert thread.reactions == []
        with pytest.raises(EntityValidationError):
            await feed_service.toggle_thread_reaction(
                session, "th1", "sparkles", user_id="u1"
            )


@pytest.mark.unit
@pytest.mark.asyncio
class TestFeedCountsAndTaskThreads:
    """feed_counts 聚合形态 + type=Task 分型（OmTask 映射线程形态）"""

    async def test_feed_counts_dto_shape(self, monkeypatch):
        session = _session()
        # scalar 依次返回：会话数 / 任务总数 / 打开任务数
        session.scalar = AsyncMock(side_effect=[2, 5, 1])
        counts = await feed_service.feed_counts(session, about=TABLE_LINK)
        assert counts == {
            "totalCount": 7,
            "conversationCount": 2,
            "totalTasksCount": 5,
            "openTaskCount": 1,
            "closedTaskCount": 4,
            "mentionCount": 0,
        }

    async def test_feed_counts_no_about(self, monkeypatch):
        session = _session()
        session.scalar = AsyncMock(side_effect=[0, 0, 0])
        counts = await feed_service.feed_counts(session)
        assert counts["totalCount"] == 0
        assert counts["conversationCount"] == 0

    async def test_list_task_threads_maps_thread_shape(self, monkeypatch):
        session = _session()

        async def fake_created_by_names(_session, rows):
            return {r.created_by: "系统管理员" for r in rows}

        monkeypatch.setattr(fds, "_created_by_names", fake_created_by_names)
        task = OmTask(
            name="orders--description-task",
            display_name="补全 orders 描述",
            status="Open",
            about=TABLE_LINK,
            entity_type="table",
            entity_id="e1",
            entity_fqn=TABLE_FQN,
            created_by="u1",
            comment_count=3,
            tenant_id="t",
        )
        session.scalar = AsyncMock(return_value=1)
        session.execute = AsyncMock(return_value=_result(all_=[task]))
        result = await feed_service.list_threads(
            session, about=TABLE_LINK, type="Task", task_status="Open"
        )
        assert result["paging"]["total"] == 1
        row = result["data"][0]
        assert row["type"] == "Task"
        assert row["message"] == "补全 orders 描述"
        assert row["resolved"] is False
        assert row["postsCount"] == 3
        assert row["createdByName"] == "系统管理员"
        assert row["about"] == TABLE_LINK

    async def test_list_threads_conversation_type_filter_passthrough(self, monkeypatch):
        threads = [_thread(), _thread(about="<#E::table::other>")]
        session = _session()
        session.execute = AsyncMock(return_value=_result(all_=threads))
        session.scalar = AsyncMock(return_value=2)

        async def fake_created_by_names(_session, rows):
            return {}

        monkeypatch.setattr(fds, "_created_by_names", fake_created_by_names)
        result = await feed_service.list_threads(session, about=TABLE_LINK, type="Conversation")
        assert len(result["data"]) == 2
