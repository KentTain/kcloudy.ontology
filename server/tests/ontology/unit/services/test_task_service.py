"""任务域服务单元测试（C10-B1 任务 2.6）

状态机（终态 409）、resolve 应用矩阵（描述/标签/术语审批）、
权限三通道、评论计数同事务维护。mock 会话，真库行为由集成测试盯防。
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import ontology.services.collaboration.task_service as tds
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
    TaskPermissionDeniedError,
)
from ontology.models.collaboration import OmTask
from ontology.schemas.collaboration.collaboration import TaskCreate, TaskResolve
from ontology.services.collaboration.task_service import (
    merge_tag_labels,
    normalize_assignees,
    task_service,
    task_to_om_dict,
)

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


def _fake_entity(payload=None) -> SimpleNamespace:
    return SimpleNamespace(
        id="e1",
        name="orders",
        fully_qualified_name=TABLE_FQN,
        payload=dict(payload or {}),
    )


def _patch_repo(monkeypatch, *, entity=None, updated=None):
    """按 quality 契约测试同法 patch 仓储方法（fqn/id 分派）"""
    holder = SimpleNamespace(entity=entity, updated=updated)

    async def fake_get_by_fqn(self, session, fqn, **kwargs):
        return holder.entity

    async def fake_require_by_id(self, session, entity_id, **kwargs):
        if holder.entity is None:
            raise EntityNotFoundError(f"table 不存在: {entity_id}")
        return holder.entity

    async def fake_update_entity(self, session, entity_id, *, payload=None):
        holder.entity.payload = dict(payload or {})
        if holder.updated is not None:
            holder.updated.append(dict(payload or {}))
        return holder.entity

    monkeypatch.setattr(tds.EntityRepository, "get_by_fqn", fake_get_by_fqn)
    monkeypatch.setattr(tds.EntityRepository, "require_by_id", fake_require_by_id)
    monkeypatch.setattr(tds.EntityRepository, "update_entity", fake_update_entity)
    return holder


def _task(**overrides) -> OmTask:
    defaults = dict(
        id="task-1",
        name="t1",
        category="MetadataUpdate",
        type="DescriptionUpdate",
        status="Open",
        priority="Medium",
        about=TABLE_LINK,
        entity_type="table",
        entity_id="e1",
        entity_fqn=TABLE_FQN,
        assignees=[{"id": "u1", "name": "alice"}],
        assignee_ids=["u1"],
        payload={"newValue": "旧建议值"},
        tenant_id="tenant-1",
        created_by="creator-1",
    )
    defaults.update(overrides)
    return OmTask(**defaults)


@pytest.mark.unit
@pytest.mark.asyncio
class TestCreateTask:
    async def test_create_happy_path(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_fake_entity())
        session = _session()
        schema = TaskCreate(
            type="DescriptionUpdate",
            about=TABLE_LINK,
            assignees=[{"id": "u1", "name": "alice"}, {"id": "u1"}],
            payload={"newValue": "新描述"},
        )
        task = await task_service.create_task(session, schema, user_id="creator-1")
        assert task.status == "Open"
        assert task.entity_type == "table"
        assert task.entity_fqn == TABLE_FQN
        # 受派人去重 + name 缺省自动生成
        assert task.assignee_ids == ["u1"]
        assert TABLE_FQN in task.name
        session.add.assert_called_once()

    async def test_create_rejects_malformed_link(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_fake_entity())
        schema = TaskCreate(type="Generic", about="pg.crm.public.orders")
        with pytest.raises(EntityValidationError):
            await task_service.create_task(_session(), schema, user_id="u1")

    async def test_create_entity_missing_404(self, monkeypatch):
        _patch_repo(monkeypatch, entity=None)
        schema = TaskCreate(type="Generic", about=TABLE_LINK)
        with pytest.raises(EntityNotFoundError):
            await task_service.create_task(_session(), schema, user_id="u1")


@pytest.mark.unit
@pytest.mark.asyncio
class TestResolveStateMachine:
    async def test_resolve_approved_applies_description(self, monkeypatch):
        holder = _patch_repo(
            monkeypatch, entity=_fake_entity({"description": "旧"}), updated=[]
        )
        task = _task()
        session = _session()
        session.get = AsyncMock(return_value=task)
        schema = TaskResolve(resolutionType="Approved", newValue="新描述")
        resolved = await task_service.resolve_task(
            session, "task-1", schema, user_id="u1"
        )
        assert resolved.status == "Approved"
        assert resolved.resolution["type"] == "Approved"
        assert resolved.resolution["resolvedBy"] == "u1"
        assert holder.entity.payload["description"] == "新描述"
        assert holder.updated, "Approved 必须经 update_entity 落实体（版本递增通道）"

    async def test_resolve_new_value_fallback_to_payload(self, monkeypatch):
        """resolve 不带 newValue 时回退创建时建议值"""
        holder = _patch_repo(monkeypatch, entity=_fake_entity(), updated=[])
        task = _task(payload={"newValue": "创建时建议"})
        session = _session()
        session.get = AsyncMock(return_value=task)
        schema = TaskResolve(resolutionType="Approved")
        await task_service.resolve_task(session, "task-1", schema, user_id="u1")
        assert holder.entity.payload["description"] == "创建时建议"

    async def test_resolve_rejected_no_side_effect(self, monkeypatch):
        holder = _patch_repo(monkeypatch, entity=_fake_entity({"description": "旧"}), updated=[])
        task = _task()
        session = _session()
        session.get = AsyncMock(return_value=task)
        schema = TaskResolve(resolutionType="Rejected", newValue="不应生效")
        resolved = await task_service.resolve_task(session, "task-1", schema, user_id="u1")
        assert resolved.status == "Rejected"
        assert holder.entity.payload["description"] == "旧"
        assert not holder.updated

    async def test_resolve_terminal_conflict(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_fake_entity())
        task = _task(status="Approved")
        session = _session()
        session.get = AsyncMock(return_value=task)
        with pytest.raises(EntityConflictError):
            await task_service.resolve_task(
                session, "task-1", TaskResolve(resolutionType="Rejected"), user_id="u1"
            )

    async def test_resolve_permission_three_channels(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_fake_entity())
        session = _session()
        # 非相关人且无权限码 → 403
        session.get = AsyncMock(return_value=_task())
        with pytest.raises(TaskPermissionDeniedError):
            await task_service.resolve_task(
                session, "task-1", TaskResolve(resolutionType="Approved"), user_id="stranger"
            )
        # creator 通道
        session.get = AsyncMock(return_value=_task())
        resolved = await task_service.resolve_task(
            session, "task-1", TaskResolve(resolutionType="Rejected"), user_id="creator-1"
        )
        assert resolved.status == "Rejected"
        # 权限码通道
        session.get = AsyncMock(return_value=_task())
        resolved = await task_service.resolve_task(
            session,
            "task-1",
            TaskResolve(resolutionType="Rejected"),
            user_id="stranger",
            has_write_permission=True,
        )
        assert resolved.status == "Rejected"

    async def test_close_completed_no_side_effect(self, monkeypatch):
        holder = _patch_repo(monkeypatch, entity=_fake_entity({"description": "旧"}), updated=[])
        task = _task()
        session = _session()
        session.get = AsyncMock(return_value=task)
        closed = await task_service.close_task(
            session, "task-1", "Completed", user_id="u1", comment="完结"
        )
        assert closed.status == "Completed"
        assert closed.resolution["comment"] == "完结"
        assert not holder.updated

    async def test_close_rejects_invalid_status(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_fake_entity())
        session = _session()
        session.get = AsyncMock(return_value=_task())
        with pytest.raises(EntityValidationError):
            await task_service.close_task(session, "task-1", "Approved", user_id="u1")

    async def test_close_terminal_conflict(self, monkeypatch):
        _patch_repo(monkeypatch, entity=_fake_entity())
        session = _session()
        session.get = AsyncMock(return_value=_task(status="Cancelled"))
        with pytest.raises(EntityConflictError):
            await task_service.close_task(session, "task-1", "Completed", user_id="u1")


@pytest.mark.unit
@pytest.mark.asyncio
class TestApplyMatrix:
    async def test_tag_update_merges_top_level_tags(self, monkeypatch):
        holder = _patch_repo(
            monkeypatch,
            entity=_fake_entity({"tags": [{"tagFqn": "pii", "state": "Suggested"}]}),
            updated=[],
        )
        task = _task(type="TagUpdate", payload={"newValue": {"pii": "Confirmed", "geo": "Suggested"}})
        session = _session()
        session.get = AsyncMock(return_value=task)
        await task_service.resolve_task(
            session, "task-1", TaskResolve(resolutionType="Approved"), user_id="u1"
        )
        tags = {t["tagFqn"]: t["state"] for t in holder.entity.payload["tags"]}
        assert tags == {"pii": "Confirmed", "geo": "Suggested"}

    async def test_glossary_approval_flows_term_status(self, monkeypatch):
        holder = _patch_repo(monkeypatch, entity=_fake_entity({"status": "Draft"}), updated=[])
        session = _session()
        task = _task(type="GlossaryApproval", entity_type="glossaryTerm")
        session.get = AsyncMock(return_value=task)
        await task_service.resolve_task(
            session, "task-1", TaskResolve(resolutionType="Approved"), user_id="u1"
        )
        assert holder.entity.payload["status"] == "Approved"
        # Rejected 同样流转（design D2：双向）
        task2 = _task(type="GlossaryApproval", entity_type="glossaryTerm")
        session.get = AsyncMock(return_value=task2)
        await task_service.resolve_task(
            session, "task-1", TaskResolve(resolutionType="Rejected"), user_id="u1"
        )
        assert holder.entity.payload["status"] == "Rejected"

    async def test_generic_records_only(self, monkeypatch):
        holder = _patch_repo(monkeypatch, entity=_fake_entity(), updated=[])
        task = _task(type="Generic", payload={})
        session = _session()
        session.get = AsyncMock(return_value=task)
        resolved = await task_service.resolve_task(
            session, "task-1", TaskResolve(resolutionType="Approved"), user_id="u1"
        )
        assert resolved.status == "Approved"
        assert not holder.updated


@pytest.mark.unit
class TestPureHelpers:
    def test_merge_tag_labels_add_and_replace(self):
        existing = [{"tagFqn": "pii", "state": "Suggested", "source": "Classification"}]
        merged = merge_tag_labels(existing, {"pii": "Confirmed", "geo": "Suggested"})
        by_fqn = {t["tagFqn"]: t for t in merged}
        assert by_fqn["pii"]["state"] == "Confirmed"
        assert by_fqn["pii"]["source"] == "Classification"  # 已有键保留
        assert by_fqn["geo"]["name"] == "geo"

    def test_normalize_assignees_dedup_and_default_name(self):
        refs, ids = normalize_assignees([{"id": "u1"}, {"id": "u1", "name": "a"}, {"name": "no-id"}])
        assert ids == ["u1"]
        assert refs == [{"id": "u1", "name": "u1"}]  # 先到者胜出，name 缺省补 id

    def test_task_to_om_dict_camelcase(self):
        data = task_to_om_dict(_task())
        assert data["entityFqn"] == TABLE_FQN
        assert data["commentCount"] == 0
        assert data["createdAt"] is None


@pytest.mark.unit
@pytest.mark.asyncio
class TestTaskComments:
    async def test_add_comment_increments_count(self):
        task = _task(comment_count=2)
        session = _session()
        session.get = AsyncMock(return_value=task)
        comment = await task_service.add_comment(session, "task-1", "第一条", user_id="u1")
        assert comment.message == "第一条"
        assert task.comment_count == 3

    async def test_delete_comment_decrements_and_guards_creator(self):
        task = _task(comment_count=1)
        comment = tds.OmTaskComment(task_id=task.id, message="c", created_by="u1", tenant_id="t")
        session = _session()
        session.get = AsyncMock(side_effect=[comment, task])
        with pytest.raises(TaskPermissionDeniedError):
            await task_service.delete_comment(session, "c1", user_id="stranger")
        session.get = AsyncMock(side_effect=[comment, task])
        await task_service.delete_comment(session, "c1", user_id="u1")
        assert task.comment_count == 0
        session.delete.assert_called_once()

    async def test_update_comment_guards_creator(self):
        comment = tds.OmTaskComment(task_id="t1", message="c", created_by="u1", tenant_id="t")
        session = _session()
        session.get = AsyncMock(return_value=comment)
        with pytest.raises(TaskPermissionDeniedError):
            await task_service.update_comment(session, "c1", "x", user_id="stranger")
        updated = await task_service.update_comment(session, "c1", "改", user_id="u1")
        assert updated.message == "改"


@pytest.mark.unit
@pytest.mark.asyncio
class TestListAndCount:
    async def test_list_tasks_envelope(self):
        rows = [_task(name="a"), _task(name="b")]
        session = _session()
        session.execute = AsyncMock(return_value=_result(all_=rows))
        session.scalar = AsyncMock(return_value=2)
        result = await task_service.list_tasks(session, assignee="u1", limit=10)
        assert [item["name"] for item in result["data"]] == ["a", "b"]
        assert result["paging"]["total"] == 2

    async def test_count_tasks_zero_fills_buckets(self):
        session = _session()
        session.execute = AsyncMock(return_value=MagicMock(all=lambda: [("Open", 3)]))
        buckets = await task_service.count_tasks(session)
        assert buckets["Open"] == 3
        assert buckets["Approved"] == 0
        assert set(buckets) == {"Open", "Approved", "Rejected", "Completed", "Cancelled"}
