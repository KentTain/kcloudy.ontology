"""协作域集成测试（真库，C10-B1 任务 6.3）

resolve 应用矩阵真副作用（描述 PATCH 版本递增 / 术语审批状态流转）、
线程/帖子 CRUD + posts_count 同事务、任务评论计数、终态 409、
公告活跃窗/租户隔离、任务表单字段 CRUD、
reactions 切换、租户隔离、itest 租户用后零残留（含七张协作域表）。
"""

from decimal import Decimal

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy import text

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from ontology.entities import ASSET_SPECS, GLOSSARY_SPEC, GLOSSARY_TERM_SPEC
from ontology.models.collaboration import OmTask, OmThread
from ontology.schemas.collaboration.collaboration import (
    AnnouncementCreate,
    TaskCreate,
    TaskFormFieldCreate,
    TaskResolve,
    ThreadCreate,
    ThreadPostCreate,
)
from ontology.services.asset.asset_service import asset_service
from framework.entity.repository import EntityRepository
from ontology.services.collaboration.feed_service import feed_service
from ontology.services.glossary.glossary_service import glossary_term_service
from ontology.services.collaboration.announcement_service import announcement_service, announcement_to_om_dict
from metadata_ingestion.services.service.service_service import service_service
from ontology.services.collaboration.task_form_service import task_form_service
from ontology.services.collaboration.task_service import task_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-collab-a"
TENANT_B = "itest-collab-b"

_SQL_TABLES = (
    "om_task_form_field",
    "om_custom_property",
    "om_announcement",
    "om_task_comment",
    "om_task",
    "om_thread_post",
    "om_thread",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
    "om_asset_entity_version",
    "om_asset_entity",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)


@pytest_asyncio.fixture()
async def collab_engine(postgres_engine):
    register_tenant_auto_filter()
    # 生产由 engine_pool 注册；测试引擎直建需补注册 before_insert 租户自动填充
    register_tenant_events()
    for tenant in (TENANT_A, TENANT_B):
        await _cleanup(postgres_engine, tenant)
    yield postgres_engine
    for tenant in (TENANT_A, TENANT_B):
        await _cleanup(postgres_engine, tenant)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    class _Stub:
        async def publish(self, *args, **kwargs):
            return None

    monkeypatch.setattr(er, "event_publisher", _Stub())


def _session(engine):
    from sqlalchemy.ext.asyncio import AsyncSession

    return AsyncSession(engine, expire_on_commit=False)


async def _cleanup(engine, tenant: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(engine) as session:
        for table in _SQL_TABLES:
            await session.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{tenant}'")
            )
        await session.commit()


async def _seed_table(engine) -> str:
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService", session, {"name": "pg-collab", "serviceType": "Postgres"}
        )
        await session.commit()
    async with _session(engine) as session:
        database = await asset_service.create_asset(
            "database", session, {"name": "crm", "parent": "pg-collab"}
        )
        await session.commit()
    async with _session(engine) as session:
        schema = await asset_service.create_asset(
            "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
        )
        await session.commit()
    async with _session(engine) as session:
        table = await asset_service.create_asset(
            "table",
            session,
            {"name": "orders", "parent": schema.fully_qualified_name, "columns": [{"name": "id"}]},
        )
        await session.commit()
        return table.fully_qualified_name


async def _seed_term(engine) -> tuple[str, str]:
    """建术语表 + Draft 术语，返回 (term_fqn, term_id)"""
    repository = EntityRepository(GLOSSARY_SPEC)
    async with _session(engine) as session:
        glossary = await repository.create(session, name="collab-glossary", payload={})
        await session.commit()
    async with _session(engine) as session:
        term = await glossary_term_service.create_term(
            session, {"name": "term-draft", "glossary": glossary.fully_qualified_name}
        )
        await session.commit()
        return term.fully_qualified_name, term.id


@pytest.mark.integration
@pytest.mark.asyncio
class TestResolveApplyMatrix:
    async def test_description_update_approved_patches_entity_and_bumps_version(
        self, collab_engine
    ):
        table_fqn = await _seed_table(collab_engine)
        repository = EntityRepository(ASSET_SPECS["table"])
        async with _session(collab_engine) as session:
            before = await repository.get_by_fqn(session, table_fqn)
            version_before = Decimal(before.version)

        link = f"<#E::table::{table_fqn}>"
        async with _session(collab_engine) as session:
            task = await task_service.create_task(
                _session_placeholder(session),
                TaskCreate(
                    type="DescriptionUpdate",
                    about=link,
                    assignees=[{"id": "u1", "name": "alice"}],
                    payload={"newValue": "经审批的新描述"},
                ),
                user_id="creator-1",
            )
            await session.commit()
            task_id = task.id

        async with _session(collab_engine) as session:
            resolved = await task_service.resolve_task(
                session,
                task_id,
                TaskResolve(resolutionType="Approved", newValue="处理时修正值"),
                user_id="u1",
            )
            await session.commit()
            assert resolved.status == "Approved"

        async with _session(collab_engine) as session:
            after = await repository.get_by_fqn(session, table_fqn)
            assert after.payload["description"] == "处理时修正值"
            assert Decimal(after.version) == version_before + Decimal("0.1")

    async def test_rejected_keeps_entity_intact(self, collab_engine):
        table_fqn = await _seed_table(collab_engine)
        repository = EntityRepository(ASSET_SPECS["table"])
        async with _session(collab_engine) as session:
            before = await repository.get_by_fqn(session, table_fqn)
            version_before = Decimal(before.version)

        async with _session(collab_engine) as session:
            task = await task_service.create_task(
                session,
                TaskCreate(
                    type="DescriptionUpdate",
                    about=f"<#E::table::{table_fqn}>",
                    payload={"newValue": "不应生效"},
                ),
                user_id="creator-1",
            )
            await session.commit()
        async with _session(collab_engine) as session:
            resolved = await task_service.resolve_task(
                session, task.id, TaskResolve(resolutionType="Rejected"), user_id="creator-1"
            )
            await session.commit()
            assert resolved.status == "Rejected"

        async with _session(collab_engine) as session:
            after = await repository.get_by_fqn(session, table_fqn)
            assert "description" not in (after.payload or {})
            assert Decimal(after.version) == version_before

    async def test_glossary_approval_flows_term_status(self, collab_engine):
        term_fqn, term_id = await _seed_term(collab_engine)
        repository = EntityRepository(GLOSSARY_TERM_SPEC)
        async with _session(collab_engine) as session:
            task = await task_service.create_task(
                session,
                TaskCreate(type="GlossaryApproval", about=f"<#E::glossaryTerm::{term_fqn}>"),
                user_id="creator-1",
            )
            await session.commit()
        async with _session(collab_engine) as session:
            resolved = await task_service.resolve_task(
                session, task.id, TaskResolve(resolutionType="Approved"), user_id="creator-1"
            )
            await session.commit()
            assert resolved.status == "Approved"
        async with _session(collab_engine) as session:
            term = await repository.require_by_id(session, term_id)
            assert term.payload["status"] == "Approved"

    async def test_terminal_state_is_irreversible(self, collab_engine):
        table_fqn = await _seed_table(collab_engine)
        async with _session(collab_engine) as session:
            task = await task_service.create_task(
                session,
                TaskCreate(type="Generic", about=f"<#E::table::{table_fqn}>"),
                user_id="creator-1",
            )
            await session.commit()
        async with _session(collab_engine) as session:
            await task_service.close_task(session, task.id, "Cancelled", user_id="creator-1")
            await session.commit()
        async with _session(collab_engine) as session:
            with pytest.raises(EntityConflictError):
                await task_service.resolve_task(
                    session, task.id, TaskResolve(resolutionType="Approved"), user_id="creator-1"
                )


def _session_placeholder(session):
    """占位：直接返回传入 session（保持与其它用例一致的调用形态）"""
    return session


@pytest.mark.integration
@pytest.mark.asyncio
class TestTaskListAndComments:
    async def test_list_mine_view_and_comment_count(self, collab_engine):
        table_fqn = await _seed_table(collab_engine)
        link = f"<#E::table::{table_fqn}>"
        async with _session(collab_engine) as session:
            await task_service.create_task(
                session,
                TaskCreate(
                    type="RequestApproval",
                    about=link,
                    assignees=[{"id": "u1", "name": "alice"}],
                ),
                user_id="creator-1",
            )
            await task_service.create_task(
                session, TaskCreate(type="Generic", about=link), user_id="creator-2"
            )
            await session.commit()

        async with _session(collab_engine) as session:
            assigned = await task_service.list_tasks(session, assignee="u1")
            assert assigned["paging"]["total"] == 1
            assert assigned["data"][0]["type"] == "RequestApproval"
            mine = await task_service.list_tasks(session, creator="creator-2")
            assert mine["paging"]["total"] == 1
            buckets = await task_service.count_tasks(session, assignee="u1")
            assert buckets["Open"] == 1

            task_id = assigned["data"][0]["id"]
            await task_service.add_comment(session, task_id, "看一下", user_id="u1")
            await task_service.add_comment(session, task_id, "同意", user_id="u2")
            await session.commit()
        async with _session(collab_engine) as session:
            comments = await task_service.list_comments(session, task_id)
            assert len(comments) == 2
            refreshed = await task_service.get_task(session, task_id)
            assert refreshed.comment_count == 2
            # 同事务插入的 created_at 相同（now() 事务级时间戳），按创建人定位
            mine = next(c for c in comments if c.created_by == "u1")
            await task_service.delete_comment(session, mine.id, user_id="u1")
            await session.commit()
        async with _session(collab_engine) as session:
            refreshed = await task_service.get_task(session, task_id)
            assert refreshed.comment_count == 1

    async def test_tenant_isolation_on_lists(self, collab_engine):
        table_fqn = await _seed_table(collab_engine)
        async with _session(collab_engine) as session:
            await task_service.create_task(
                session,
                TaskCreate(type="Generic", about=f"<#E::table::{table_fqn}>"),
                user_id="creator-1",
            )
            await session.commit()
        TenantContext.set_tenant_id(TENANT_B)
        try:
            async with _session(collab_engine) as session:
                other = await task_service.list_tasks(session)
                assert other["paging"]["total"] == 0
                # 跨租户实体不可见：about 指向他租户实体 → 404
                with pytest.raises(EntityNotFoundError):
                    await task_service.create_task(
                        session,
                        TaskCreate(type="Generic", about=f"<#E::table::{table_fqn}>"),
                        user_id="b-1",
                    )
        finally:
            TenantContext.set_tenant_id(TENANT_A)


@pytest.mark.integration
@pytest.mark.asyncio
class TestFeedThreads:
    async def test_thread_post_crud_and_counts(self, collab_engine):
        table_fqn = await _seed_table(collab_engine)
        link = f"<#E::table::{table_fqn}>"
        async with _session(collab_engine) as session:
            thread = await feed_service.create_thread(
                session, ThreadCreate(about=link, message="首帖内容"), user_id="u1"
            )
            await session.commit()
        async with _session(collab_engine) as session:
            post = await feed_service.add_post(
                session, thread.id, ThreadPostCreate(message="回帖一").message, user_id="u2"
            )
            await feed_service.add_post(session, thread.id, "回帖二", user_id="u3")
            await session.commit()
        async with _session(collab_engine) as session:
            listing = await feed_service.list_threads(session, about=link)
            assert listing["paging"]["total"] == 1
            assert listing["data"][0]["postsCount"] == 2
            assert await feed_service.count_threads(session, about=link) == 1
        async with _session(collab_engine) as session:
            await feed_service.delete_post(session, post.id, user_id="u2")
            await session.commit()
        async with _session(collab_engine) as session:
            refreshed = await feed_service.get_thread(session, thread.id)
            assert refreshed.posts_count == 1
            # 非创建人删除线程 → 403 形态（TaskPermissionDeniedError）
            from ontology.common.exceptions import TaskPermissionDeniedError

            with pytest.raises(TaskPermissionDeniedError):
                await feed_service.delete_thread(session, thread.id, user_id="u9")
            await feed_service.delete_thread(session, thread.id, user_id="u1")
            await session.commit()
        async with _session(collab_engine) as session:
            listing = await feed_service.list_threads(session, about=link)
            assert listing["paging"]["total"] == 0

    async def test_reactions_toggle_thread_and_post_jsonb_roundtrip(self, collab_engine):
        """reactions 切换真库往返（C10 余项 B1 尾巴）：追加/取消/多用户共存/读面输出"""
        table_fqn = await _seed_table(collab_engine)
        link = f"<#E::table::{table_fqn}>"
        async with _session(collab_engine) as session:
            thread = await feed_service.create_thread(
                session, ThreadCreate(about=link, message="首帖"), user_id="u1"
            )
            post = await feed_service.add_post(session, thread.id, "回帖", user_id="u2")
            await session.commit()
        async with _session(collab_engine) as session:
            await feed_service.toggle_thread_reaction(session, thread.id, "heart", user_id="u1")
            await feed_service.toggle_thread_reaction(session, thread.id, "heart", user_id="u2")
            await feed_service.toggle_post_reaction(session, thread.id, post.id, "rocket", user_id="u3")
            await session.commit()
        async with _session(collab_engine) as session:
            listing = await feed_service.list_threads(session, about=link)
            thread_reactions = listing["data"][0]["reactions"]
            assert {e["user"]["id"] for e in thread_reactions} == {"u1", "u2"}
            posts = await feed_service.list_posts(session, thread.id)
            assert posts[0].reactions[0]["reactionType"] == "rocket"
        async with _session(collab_engine) as session:
            # 同 user 同型再点 → 取消（幂等切换）
            await feed_service.toggle_thread_reaction(session, thread.id, "heart", user_id="u1")
            await session.commit()
        async with _session(collab_engine) as session:
            refreshed = await feed_service.get_thread(session, thread.id)
            assert {e["user"]["id"] for e in refreshed.reactions} == {"u2"}
            await feed_service.delete_thread(session, thread.id, user_id="u1")
            await session.commit()

@pytest.mark.integration
@pytest.mark.asyncio
class TestAnnouncementsAndFormFields:
    async def test_announcement_active_window_and_tenant_isolation(self, collab_engine):
        """公告（C10 余项 B1 尾巴）：epoch ms 往返、active 窗口过滤、租户隔离、删除权限"""
        from datetime import datetime, timezone

        from ontology.common.exceptions import TaskPermissionDeniedError

        table_fqn = await _seed_table(collab_engine)
        link = f"<#E::table::{table_fqn}>"
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        active = AnnouncementCreate(
            name="ann-active",
            entityLink=link,
            startTime=now_ms - 3600_000,
            endTime=now_ms + 3600_000,
        )
        expired = AnnouncementCreate(
            name="ann-expired",
            entityLink=link,
            startTime=now_ms - 7200_000,
            endTime=now_ms - 3600_000,
        )
        async with _session(collab_engine) as session:
            row = await announcement_service.create_announcement(
                session, active, user_id="u1"
            )
            await announcement_service.create_announcement(session, expired, user_id="u1")
            await session.commit()
            om = announcement_to_om_dict(row)
            assert om["status"] == "Active"
            assert om["startTime"] == active.startTime  # epoch ms 整数往返

        async with _session(collab_engine) as session:
            all_rows = await announcement_service.list_announcements(
                session, entity_link=link
            )
            assert {a["name"] for a in all_rows["data"]} == {"ann-active", "ann-expired"}
            actives = await announcement_service.list_announcements(
                session, entity_link=link, active=True
            )
            assert [a["name"] for a in actives["data"]] == ["ann-active"]
            assert actives["data"][0]["status"] == "Active"

            # 租户隔离：B 租户读不到 A 租户公告
            TenantContext.set_tenant_id(TENANT_B)
            other = await announcement_service.list_announcements(
                session, entity_link=link, active=True
            )
            assert other["paging"]["total"] == 0
            TenantContext.set_tenant_id(TENANT_A)

            # 非创建人删除 → 403；创建人删除 → 无残留
            with pytest.raises(TaskPermissionDeniedError):
                await announcement_service.delete_announcement(session, row.id, user_id="u9")
            await announcement_service.delete_announcement(session, row.id, user_id="u1")
            await session.commit()
        async with _session(collab_engine) as session:
            left = await announcement_service.list_announcements(session, entity_link=link)
            assert {a["name"] for a in left["data"]} == {"ann-expired"}

    async def test_task_form_field_crud_roundtrip(self, collab_engine):
        """任务表单字段（IntakeForms 简化等价）：排序读取、重复 409、更新、删除"""
        async with _session(collab_engine) as session:
            first = await task_form_service.create_field(
                session,
                TaskFormFieldCreate(
                    taskType="Generic", name="priority", label="优先级", control="select",
                    required=True, options=[{"label": "高", "value": "high"}], sortOrder=2,
                ),
                user_id="u1",
            )
            await task_form_service.create_field(
                session,
                TaskFormFieldCreate(
                    taskType="Generic", name="reason", label="变更原因", control="textarea",
                    sortOrder=1,
                ),
                user_id="u1",
            )
            await session.commit()
            field_id = first.id

        async with _session(collab_engine) as session:
            fields = await task_form_service.list_fields(session, task_type="Generic")
            assert [f.name for f in fields] == ["reason", "priority"]  # sortOrder 升序
            with pytest.raises(EntityConflictError):
                await task_form_service.create_field(
                    session,
                    TaskFormFieldCreate(
                        taskType="Generic", name="priority", label="重复", control="input"
                    ),
                )
            updated = await task_form_service.update_field(
                session, field_id, {"label": "优先级（必选）", "sortOrder": 0}, user_id="u2"
            )
            await session.commit()
            assert updated.label == "优先级（必选）"
        async with _session(collab_engine) as session:
            await task_form_service.delete_field(session, field_id)
            await session.commit()
            fields = await task_form_service.list_fields(session, task_type="Generic")
            assert [f.name for f in fields] == ["reason"]

@pytest.mark.integration
@pytest.mark.asyncio
class TestCustomPropertyWriteValidation:
    """自定义属性定义（C10 余项 B3）：租户隔离 + PATCH 顶层键值形态校验真库验证"""

    async def test_definition_scope_and_patch_validation(self, collab_engine):
        from ontology.common.exceptions import EntityValidationError
        from ontology.schemas.collaboration.collaboration import CustomPropertyCreate
        from ontology.services.entity.custom_property_service import custom_property_service

        await _seed_table(collab_engine)
        async with _session(collab_engine) as session:
            definition = await custom_property_service.create_definition(
                session,
                CustomPropertyCreate(entityType="table", name="tier", propertyType="int"),
                user_id="u1",
            )
            await session.commit()
            assert definition.property_type == "int"

        async with _session(collab_engine) as session:
            rows = await custom_property_service.list_definitions(session, entity_type="table")
            assert [row.name for row in rows] == ["tier"]

        async with _session(collab_engine) as session:
            # 命中定义的 int 键给字符串 → 400
            with pytest.raises(EntityValidationError):
                await custom_property_service.validate_patch_operations(
                    session, "table", [{"op": "add", "path": "/tier", "value": "high"}]
                )
            # 合法值 + remove + 嵌套路径 + 未命中键均放行
            await custom_property_service.validate_patch_operations(
                session,
                "table",
                [
                    {"op": "replace", "path": "/tier", "value": 3},
                    {"op": "remove", "path": "/tier"},
                    {"op": "add", "path": "/tier/label", "value": "x"},
                    {"op": "add", "path": "/freeKey", "value": "anything"},
                ],
            )

        # 租户隔离：B 租户读不到 A 定义，同键 PATCH 自由放行（无定义即不校验）
        async with _session(collab_engine) as session:
            TenantContext.set_tenant_id(TENANT_B)
            try:
                rows = await custom_property_service.list_definitions(session, entity_type="table")
                assert rows == []
                await custom_property_service.validate_patch_operations(
                    session, "table", [{"op": "add", "path": "/tier", "value": "high"}]
                )
            finally:
                TenantContext.set_tenant_id(TENANT_A)
