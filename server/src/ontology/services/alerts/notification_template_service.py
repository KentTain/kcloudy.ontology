"""通知模板服务（三期 2.5，design D2）

Jinja2 SandboxedEnvironment 渲染：模板正文支持变更事件上下文变量插值，
沙箱禁止属性穿越等危险访问；渲染上下文限事件字段白名单。
validate/render/send/helpers 四能力端点 + reset 恢复默认模板。
"""

from jinja2 import StrictUndefined
from jinja2.exceptions import SecurityError, TemplateSyntaxError
from jinja2.sandbox import SandboxedEnvironment
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import NOTIFICATION_TEMPLATE_SPEC
from ontology.models.alerts import OmNotificationTemplateEntity
from ontology.services.alerts.alerts_service import deliver_webhook
from ontology.services.entity.entity_repository import EntityRepository

# 渲染上下文白名单：change event 字段（模板注入面收敛于此）
CONTEXT_WHITELIST = (
    "eventId",
    "eventType",
    "entityType",
    "entityId",
    "entityFQN",
    "userName",
    "version",
    "timestamp",
    "changeDescription",
)

DEFAULT_TEMPLATE_BODY = (
    "[{{ eventType }}] {{ entityType }} \"{{ entityFQN }}\" "
    "已被更新（版本 {{ version }}）。"
)

_sandbox: SandboxedEnvironment | None = None


def sandbox() -> SandboxedEnvironment:
    global _sandbox
    if _sandbox is None:
        _sandbox = SandboxedEnvironment(
            undefined=StrictUndefined, autoescape=False
        )
    return _sandbox


def build_context(event: dict) -> dict:
    """事件上下文 → 白名单渲染上下文（未提供字段以空串占位，StrictUndefined 不炸）"""
    return {key: str(event.get(key, "") or "") for key in CONTEXT_WHITELIST}


def validate_template(body: str) -> dict:
    """模板校验：语法 + 沙箱编译；返回 {valid, errors}"""
    errors: list[str] = []
    try:
        sandbox().parse(body)
        sandbox().from_string(body)
    except TemplateSyntaxError as error:
        errors.append(f"语法错误: {error.message}")
    except SecurityError as error:
        errors.append(f"沙箱禁止的表达式: {error}")
    return {"valid": not errors, "errors": errors}


def render_template(body: str, event: dict) -> str:
    """沙箱渲染；非法模板/越界访问抛 SecurityError 或 TemplateSyntaxError"""
    return sandbox().from_string(body).render(**build_context(event))


async def get_by_id_or_404(session: AsyncSession, template_id: str) -> OmNotificationTemplateEntity:
    entity = await EntityRepository(NOTIFICATION_TEMPLATE_SPEC).get_by_id(session, template_id)
    if entity is None:
        raise EntityNotFoundError(f"通知模板不存在: {template_id}")
    return entity


async def send_notification(
    session: AsyncSession, template_id: str, destination: dict, event: dict
) -> dict:
    """send：以指定模板渲染事件上下文并投递 webhook（同步一次性）"""
    entity = await get_by_id_or_404(session, template_id)
    body = (entity.payload or {}).get("templateBody") or DEFAULT_TEMPLATE_BODY
    validation = validate_template(body)
    if not validation["valid"]:
        return {"sent": False, "rendered": None, "errors": validation["errors"]}
    rendered = render_template(body, event)
    await deliver_webhook(destination, {"id": event.get("eventId", ""), "message": rendered})
    return {"sent": True, "rendered": rendered, "errors": []}


async def reset_template(session: AsyncSession, template_id: str) -> OmNotificationTemplateEntity:
    """reset：恢复默认模板正文（经 update_entity 递增版本）"""
    entity = await get_by_id_or_404(session, template_id)
    payload = dict(entity.payload or {})
    payload["templateBody"] = DEFAULT_TEMPLATE_BODY
    payload["isDefault"] = True
    return await EntityRepository(NOTIFICATION_TEMPLATE_SPEC).update_entity(
        session, str(entity.id), payload=payload
    )


def template_helpers() -> dict:
    """helpers：可用变量清单 + 内置函数说明（渲染上下文白名单）"""
    return {
        "variables": [
            {"name": key, "description": _VARIABLE_DOCS.get(key, "变更事件字段")}
            for key in CONTEXT_WHITELIST
        ],
        "syntax": "Jinja2 沙箱（SandboxedEnvironment）：{{ variable }} 插值，"
        "禁止属性穿越与非白名单访问",
        "defaultTemplate": DEFAULT_TEMPLATE_BODY,
    }


_VARIABLE_DOCS = {
    "eventId": "事件 ID",
    "eventType": "变更类型（created/updated/deleted 等）",
    "entityType": "实体类型",
    "entityId": "实体 ID",
    "entityFQN": "实体全限定名",
    "userName": "触发变更的用户名",
    "version": "实体版本",
    "timestamp": "事件时间戳",
    "changeDescription": "变更描述",
}
