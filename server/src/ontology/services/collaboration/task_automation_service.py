"""任务自动化服务（C14 · OM 对等补齐，design D4）

规则 CRUD（om_task_automation_rule，迁移 021）+ 实体变更事件消费建任务：
- TaskAutomationWorker 订阅 ontology_entity_changed_events（AlertMatcherWorker
  同模式：游标 $、按批读、单事件失败不断流）；
- 命中链：租户开关 task_automation_enabled → enabled 规则 →
  entityType/changeTypes → condition_filter（首期 payload 字段等值）→
  受理人解析（reviewers|owner|fixed，解析为空跳过）→ 同 about+taskType
  Open 任务去重 → task_service.create_task 复用状态机与 resolve 语义
  （GlossaryApproval·Approved → term.status 副作用同事务）。
- 自动任务 created_by 取 AUTOMATION_ACTOR（OM bot 语义，无 FK 约束）。
"""

import asyncio
import json
from typing import get_args

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.cache.redis_util import RedisUtil
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.models.collaboration import OmTask
from ontology.models.collaboration import ASSIGNEE_STRATEGIES, TaskAutomationRule
from ontology.registry import get_entity_spec
from ontology.schemas.collaboration.collaboration import TaskCreate, TaskType
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.events_sse_service import STREAM as CHANGE_EVENT_STREAM
from ontology.services.entity.feature_flags import get_feature_flags
from ontology.services.collaboration.task_service import TASK_OPEN, task_service

# 自动任务创建者标识（对齐 OM bot 语义；created_by 无 FK 约束）
AUTOMATION_ACTOR = "task-automation"
# 变更事件 change_type 全集（小写归一后比对）
KNOWN_CHANGE_TYPES = ("created", "updated", "patched", "deleted", "restored")
_TASK_TYPES = set(get_args(TaskType))


def rule_to_dict(rule: TaskAutomationRule) -> dict:
    """规则出站 camelCase（design 端点契约）"""
    return {
        "id": rule.id,
        "name": rule.name,
        "description": rule.description,
        "entityType": rule.entity_type,
        "changeTypes": rule.change_types or [],
        "conditionFilter": rule.condition_filter or {},
        "taskType": rule.task_type,
        "assigneeStrategy": rule.assignee_strategy,
        "fixedAssignees": rule.fixed_assignees or [],
        "enabled": rule.enabled,
        "createdAt": rule.created_at,
        "updatedAt": rule.updated_at,
    }


class TaskAutomationService:
    """规则 CRUD + 变更事件命中建任务"""

    # ------------------------------------------------------------------
    # 规则 CRUD
    # ------------------------------------------------------------------

    async def list_rules(self, session: AsyncSession) -> list[dict]:
        rows = (
            await session.execute(
                select(TaskAutomationRule).order_by(TaskAutomationRule.created_at)
            )
        ).scalars().all()
        return [rule_to_dict(row) for row in rows]

    async def create_rule(self, session: AsyncSession, body) -> TaskAutomationRule:
        """创建规则：字段校验 400 / 同名 409

        body 为 AutomationRuleCreate（schemas/governance.py，controller 层注入）。
        """
        self._validate_rule_body(body)
        existing = await session.execute(
            select(TaskAutomationRule.id).where(TaskAutomationRule.name == body.name)
        )
        if existing.scalars().first() is not None:
            raise EntityConflictError(f"规则名称已存在: {body.name}")
        rule = TaskAutomationRule(
            name=body.name,
            description=body.description,
            entity_type=body.entityType,
            change_types=list(body.changeTypes),
            condition_filter=dict(body.conditionFilter or {}),
            task_type=body.taskType,
            assignee_strategy=body.assigneeStrategy,
            fixed_assignees=list(body.fixedAssignees or []),
            enabled=body.enabled,
        )
        session.add(rule)
        await session.flush([rule])
        return rule

    async def update_rule(self, session: AsyncSession, rule_id: str, body) -> TaskAutomationRule:
        """部分更新（PUT 形态，未给字段保持原值）；未知 404"""
        rule = await self._get_or_404(session, rule_id)
        updates = body.model_dump(exclude_unset=True)
        if not updates:
            return rule
        field_map = {
            "name": "name",
            "description": "description",
            "entityType": "entity_type",
            "changeTypes": "change_types",
            "conditionFilter": "condition_filter",
            "taskType": "task_type",
            "assigneeStrategy": "assignee_strategy",
            "fixedAssignees": "fixed_assignees",
            "enabled": "enabled",
        }
        for key, column in field_map.items():
            if key in updates:
                setattr(rule, column, updates[key])
        # 更新后整体再校验（组合约束如 fixed→fixedAssignees 非空）
        self._validate_rule_dict(
            name=rule.name,
            entity_type=rule.entity_type,
            change_types=rule.change_types,
            task_type=rule.task_type,
            assignee_strategy=rule.assignee_strategy,
            fixed_assignees=rule.fixed_assignees,
        )
        if "name" in updates:
            duplicate = await session.execute(
                select(TaskAutomationRule.id).where(
                    TaskAutomationRule.name == rule.name,
                    TaskAutomationRule.id != rule_id,
                )
            )
            if duplicate.scalars().first() is not None:
                raise EntityConflictError(f"规则名称已存在: {rule.name}")
        await session.flush([rule])
        return rule

    async def delete_rule(self, session: AsyncSession, rule_id: str) -> None:
        rule = await self._get_or_404(session, rule_id)
        await session.delete(rule)
        await session.flush()

    async def _get_or_404(self, session: AsyncSession, rule_id: str) -> TaskAutomationRule:
        rule = await session.get(TaskAutomationRule, rule_id)
        if rule is None:
            raise EntityNotFoundError(f"规则不存在: {rule_id}")
        return rule

    def _validate_rule_body(self, body) -> None:
        self._validate_rule_dict(
            name=body.name,
            entity_type=body.entityType,
            change_types=body.changeTypes,
            task_type=body.taskType,
            assignee_strategy=body.assigneeStrategy,
            fixed_assignees=body.fixedAssignees or [],
        )

    def _validate_rule_dict(
        self,
        *,
        name: str,
        entity_type: str,
        change_types: list,
        task_type: str,
        assignee_strategy: str,
        fixed_assignees: list,
    ) -> None:
        if not (name or "").strip():
            raise EntityValidationError("规则 name 缺失")
        try:
            get_entity_spec(entity_type)
        except Exception as error:  # noqa: BLE001 统一收敛 400
            raise EntityValidationError(f"实体类型未注册: {entity_type}") from error
        normalized = {str(item).lower() for item in change_types or []}
        if not normalized:
            raise EntityValidationError("changeTypes 不能为空")
        unknown = normalized - set(KNOWN_CHANGE_TYPES)
        if unknown:
            raise EntityValidationError(f"未知变更类型: {sorted(unknown)}")
        if task_type not in _TASK_TYPES:
            raise EntityValidationError(f"未知任务类型: {task_type}")
        if assignee_strategy not in ASSIGNEE_STRATEGIES:
            raise EntityValidationError(
                f"未知受理人策略: {assignee_strategy}（可选 {list(ASSIGNEE_STRATEGIES)}）"
            )
        if assignee_strategy == "fixed" and not fixed_assignees:
            raise EntityValidationError("fixed 策略须配置 fixedAssignees")

    # ------------------------------------------------------------------
    # 事件消费（worker 单事件处理核心，单测直调）
    # ------------------------------------------------------------------

    async def handle_event(self, session: AsyncSession, event: dict) -> dict | None:
        """处理单条实体变更事件：命中建任务返回 {rule, taskId}，未命中 None

        事件形态为 EntityChangedEvent 流消息（snake_case 字段）。
        """
        flags = await get_feature_flags(session)
        if not flags.get("task_automation_enabled"):
            return None
        entity_type = event.get("entity_type")
        rules = (
            await session.execute(
                select(TaskAutomationRule).where(
                    TaskAutomationRule.entity_type == entity_type,
                    TaskAutomationRule.enabled.is_(True),
                )
            )
        ).scalars().all()
        if not rules:
            return None

        change = str(event.get("change_type") or "").lower()
        for rule in rules:
            if change not in {str(item).lower() for item in rule.change_types or []}:
                continue
            spec = get_entity_spec(entity_type)
            entity = await EntityRepository(spec).get_by_id(
                session, event.get("entity_id")
            )
            if entity is None:
                continue
            if not self._condition_matches(rule.condition_filter, entity.payload):
                continue
            assignees = self._resolve_assignees(rule, entity.payload)
            if not assignees:
                continue
            about = f"<#E::{entity_type}::{entity.fully_qualified_name}>"
            if await self._has_open_task(session, about, rule.task_type):
                continue
            task = await task_service.create_task(
                session,
                TaskCreate(
                    type=rule.task_type,
                    about=about,
                    assignees=assignees,
                    displayName=rule.name,
                ),
                user_id=AUTOMATION_ACTOR,
            )
            return {"rule": rule.name, "taskId": task.id}
        return None

    def _condition_matches(self, condition: dict | None, payload: dict | None) -> bool:
        """首期 payload 字段等值过滤；未知 op / 缺字段不命中"""
        if not condition:
            return True
        field = condition.get("field")
        op = condition.get("op", "eq")
        expected = condition.get("value")
        if not field or op != "eq":
            return False
        return (payload or {}).get(field) == expected

    def _resolve_assignees(self, rule: TaskAutomationRule, payload: dict | None) -> list[dict]:
        payload = payload or {}
        if rule.assignee_strategy == "reviewers":
            reviewers = payload.get("reviewers") or []
            return [dict(item) for item in reviewers if isinstance(item, dict) and item.get("id")]
        if rule.assignee_strategy == "owner":
            owner = payload.get("owner")
            if isinstance(owner, dict) and owner.get("id"):
                return [dict(owner)]
            return []
        return [
            dict(item)
            for item in rule.fixed_assignees or []
            if isinstance(item, dict) and item.get("id")
        ]

    async def _has_open_task(
        self, session: AsyncSession, about: str, task_type: str
    ) -> bool:
        row = (
            await session.execute(
                select(OmTask.id).where(
                    OmTask.about == about,
                    OmTask.type == task_type,
                    OmTask.status == TASK_OPEN,
                )
            )
        ).scalars().first()
        return row is not None


class TaskAutomationWorker:
    """change event 流后台消费者：命中规则自动建任务（独立游标，重启从最新开始）"""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()

    async def _run(self) -> None:
        from framework.database.dependencies import get_listener_session
        from framework.tenant.context import TenantContext

        cursor = "$"
        logger.info("任务自动化消费者启动（流: {}）", CHANGE_EVENT_STREAM)
        while not self._stopping.is_set():
            try:
                raw = await RedisUtil.xread(
                    {CHANGE_EVENT_STREAM: cursor}, count=50, block=2000
                )
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001 Redis 抖动退避
                logger.warning(f"任务自动化消费者读取失败: {error}")
                await asyncio.sleep(2)
                continue
            if not raw:
                continue
            for _stream, batch in raw:
                for message_id, fields in batch:
                    cursor = message_id
                    try:
                        event = json.loads(fields.get("data", "{}"))
                    except json.JSONDecodeError:
                        continue
                    tenant_id = event.get("tenant_id")
                    if not tenant_id:
                        continue
                    try:
                        async with get_listener_session() as session:
                            TenantContext.set_tenant_id(tenant_id)
                            await task_automation_service.handle_event(session, event)
                            await session.commit()
                    except Exception as error:  # noqa: BLE001 单事件失败不影响后续
                        logger.warning(f"任务自动化处理失败 {message_id}: {error}")
                    finally:
                        TenantContext.clear()

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        self._stopping.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass


task_automation_service = TaskAutomationService()
task_automation_worker = TaskAutomationWorker()


async def setup_task_automation_consumer() -> None:
    task_automation_worker.start()


async def cleanup_task_automation_consumer() -> None:
    await task_automation_worker.stop()
