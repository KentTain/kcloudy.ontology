"""任务自动化真库集成测试（C14 任务 5.2）

规则 CRUD 回环（camelCase 出站/409/400/404）+ 事件消费端到端：
EntityChangedEvent 序列化形态喂 handle_event → GlossaryApproval 任务
出现（Open/受理人/entityLink/created_by=task-automation）→ resolve
Approved 联动 term.status（复用 C10 状态机）→ 二次事件去重 →
停用/租户隔离跳过。开关经 monkeypatch 开启（SystemSetting 管道
由 feature_flags 既有测试覆盖）。
"""

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.events import EntityChangedEvent
from ontology.models.collaboration import OmTask
from ontology.models.collaboration import TaskAutomationRule
from ontology.schemas.collaboration.collaboration import TaskResolve
from ontology.schemas.collaboration.task_automation import AutomationRuleCreate, AutomationRuleUpdate
from framework.entity import repository as repository_module
from ontology.services.collaboration import task_automation_service as tam
from framework.entity.repository import EntityRepository
from ontology.services.glossary.glossary_service import glossary_term_service
from ontology.services.collaboration.task_automation_service import (
    AUTOMATION_ACTOR,
    task_automation_service,
)
from ontology.services.collaboration.task_service import task_service
from ontology.entities import GLOSSARY_SPEC

TENANT_A = "itest-tam-a"
TENANT_B = "itest-tam-b"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "om_task_automation_rule",
    "om_task_comment",
    "om_task",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
)


@pytest_asyncio.fixture()
async def tam_engine(postgres_engine):
    register_tenant_auto_filter()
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
    class _Stub:
        async def publish(self, *args, **kwargs):
            return None

    monkeypatch.setattr(repository_module, "event_publisher", _Stub())


@pytest.fixture(autouse=True)
def _flag_on(monkeypatch):
    monkeypatch.setattr(
        tam,
        "get_feature_flags",
        _FakeFlags({"task_automation_enabled": True}).get,
    )


class _FakeFlags:
    def __init__(self, flags):
        self._flags = flags

    async def get(self, session):
        return dict(self._flags)


def _session(engine):
    from sqlalchemy.ext.asyncio import AsyncSession

    return AsyncSession(engine, expire_on_commit=False)


async def _cleanup(engine, tenant: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(engine) as session:
        for table in _CLEANUP_TABLES:
            await session.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{tenant}'")
            )
        await session.commit()


def _rule_body(name="auto-approval", **overrides):
    body = {
        "name": name,
        "entityType": "glossaryTerm",
        "changeTypes": ["Created"],
        "taskType": "GlossaryApproval",
        "assigneeStrategy": "reviewers",
    }
    body.update(overrides)
    return AutomationRuleCreate(**body)


async def _seed_term(engine, name="客户术语", reviewers=True):
    """建术语表 + 带 reviewers 的术语，返回术语实体"""
    async with _session(engine) as session:
        await EntityRepository(GLOSSARY_SPEC).create(
            session, name="tam-glossary", payload={"displayName": "自动化"}
        )
        body = {"name": name, "glossary": "tam-glossary", "status": "Draft"}
        if reviewers:
            body["reviewers"] = [{"id": "u-review-1", "name": "审阅人"}]
        term = await glossary_term_service.create_term(session, body)
        await session.commit()
        return term


def _change_event(term, change_type="created") -> dict:
    return EntityChangedEvent(
        tenant_id=TenantContext.get_tenant_id(),
        entity_type="glossaryTerm",
        entity_id=term.id,
        fully_qualified_name=term.fully_qualified_name,
        change_type=change_type,
        version="0.1",
    ).to_dict()


@pytest.mark.integration
@pytest.mark.asyncio
class TestRuleCrudIntegration:
    async def test_crud_roundtrip(self, tam_engine):
        async with _session(tam_engine) as session:
            rule = await task_automation_service.create_rule(session, _rule_body())
            await session.commit()

        async with _session(tam_engine) as session:
            rules = await task_automation_service.list_rules(session)
            assert len(rules) == 1
            assert rules[0]["entityType"] == "glossaryTerm"
            assert rules[0]["changeTypes"] == ["Created"]
            assert rules[0]["enabled"] is True
            await session.commit()

        async with _session(tam_engine) as session:
            updated = await task_automation_service.update_rule(
                session, rule.id, AutomationRuleUpdate(enabled=False, name="auto-v2")
            )
            assert updated.enabled is False
            assert updated.name == "auto-v2"
            await session.commit()

        async with _session(tam_engine) as session:
            await task_automation_service.delete_rule(session, rule.id)
            await session.commit()

        async with _session(tam_engine) as session:
            with pytest.raises(EntityNotFoundError):
                await task_automation_service.delete_rule(session, rule.id)

    async def test_duplicate_name_409_and_validation_400(self, tam_engine):
        async with _session(tam_engine) as session:
            await task_automation_service.create_rule(session, _rule_body())
            await session.commit()

        async with _session(tam_engine) as session:
            with pytest.raises(EntityConflictError):
                await task_automation_service.create_rule(session, _rule_body())
            with pytest.raises(EntityValidationError):
                await task_automation_service.create_rule(
                    session, _rule_body(name="bad", assigneeStrategy="random")
                )


@pytest.mark.integration
@pytest.mark.asyncio
class TestEventToTaskIntegration:
    async def test_event_creates_task_and_resolve_applies(self, tam_engine):
        term = await _seed_term(tam_engine)
        async with _session(tam_engine) as session:
            await task_automation_service.create_rule(session, _rule_body())
            await session.commit()

        async with _session(tam_engine) as session:
            out = await task_automation_service.handle_event(
                session, _change_event(term)
            )
            await session.commit()
        assert out is not None
        assert out["rule"] == "auto-approval"
        task_id = out["taskId"]

        async with _session(tam_engine) as session:
            task = await session.get(OmTask, task_id)
            assert task.status == "Open"
            assert task.type == "GlossaryApproval"
            assert task.about == f"<#E::glossaryTerm::{term.fully_qualified_name}>"
            assert task.assignee_ids == ["u-review-1"]
            assert task.created_by == AUTOMATION_ACTOR
            await session.commit()

        # resolve Approved 联动 term.status（C10 状态机复用）
        async with _session(tam_engine) as session:
            await task_service.resolve_task(
                session,
                task_id,
                TaskResolve(resolutionType="Approved"),
                user_id="u-admin",
                has_write_permission=True,
            )
            await session.commit()

        from ontology.entities import GLOSSARY_TERM_SPEC

        async with _session(tam_engine) as session:
            refreshed = await EntityRepository(GLOSSARY_TERM_SPEC).get_by_id(
                session, term.id
            )
            assert refreshed.payload["status"] == "Approved"
            await session.commit()

    async def test_second_event_deduped(self, tam_engine):
        term = await _seed_term(tam_engine)
        async with _session(tam_engine) as session:
            await task_automation_service.create_rule(session, _rule_body())
            await session.commit()

        async with _session(tam_engine) as session:
            first = await task_automation_service.handle_event(
                session, _change_event(term)
            )
            await session.commit()
        async with _session(tam_engine) as session:
            second = await task_automation_service.handle_event(
                session, _change_event(term, change_type="updated")
            )
            await session.commit()
        assert first is not None
        assert second is None

        async with _session(tam_engine) as session:
            count = await session.scalar(
                select(func.count(OmTask.id)).where(OmTask.type == "GlossaryApproval")
            )
            assert count == 1

    async def test_disabled_rule_skips(self, tam_engine):
        term = await _seed_term(tam_engine)
        async with _session(tam_engine) as session:
            await task_automation_service.create_rule(session, _rule_body())
            await session.commit()
        async with _session(tam_engine) as session:
            rule = (
                await session.execute(select(TaskAutomationRule))
            ).scalars().first()
            rule.enabled = False
            await session.commit()

        async with _session(tam_engine) as session:
            out = await task_automation_service.handle_event(
                session, _change_event(term)
            )
            await session.commit()
        assert out is None

    async def test_tenant_isolation(self, tam_engine):
        """租户 A 规则不为租户 B 事件建任务（TenantMixin 自动过滤）"""
        term = await _seed_term(tam_engine)
        async with _session(tam_engine) as session:
            await task_automation_service.create_rule(session, _rule_body())
            await session.commit()

        TenantContext.set_tenant_id(TENANT_B)
        try:
            term_b = await _seed_term(tam_engine, name="租户B术语")
            async with _session(tam_engine) as session:
                out = await task_automation_service.handle_event(
                    session, _change_event(term_b)
                )
                await session.commit()
            assert out is None
            async with _session(tam_engine) as session:
                count = await session.scalar(
                    select(func.count(OmTask.id)).where(
                        OmTask.tenant_id == TENANT_B
                    )
                )
                assert count == 0
        finally:
            TenantContext.set_tenant_id(TENANT_A)

        # 同一事件回租户 A 正常命中
        async with _session(tam_engine) as session:
            out = await task_automation_service.handle_event(
                session, _change_event(term)
            )
            await session.commit()
        assert out is not None
