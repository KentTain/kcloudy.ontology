"""实体变更活动记录（编辑保存 → 活动信息流）

实体 PATCH/列编辑成功后同事务写一条 OmThread（type=Conversation，about 指向
目标实体 entityLink），活动信息流（GET /feed?about=...&type=Conversation）直接
消费，前端保存后无需另发请求。仅跟踪基础信息字段（显示名/描述/所有者/域/
分级/认证/标签/术语/约束）；patch 未命中这些字段不写记录（连接配置等
运维型 patch 不入流）。
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ontology.models.collaboration import OmThread

# 顶层标量/引用字段 → 中文标签（认证为 OM Certification 形态单独归一）
_FIELD_LABELS = {
    "displayName": "显示名",
    "description": "描述",
    "owners": "所有者",
    "domains": "域",
    "certification": "认证",
    "constraint": "约束",
}

# tags 数组按 tagFQN 家族归类 → 中文标签（Glossary 源为术语，余为标签）
_TAG_FAMILY_LABELS = (
    ("tier", "分级"),
    ("certification", "认证"),
    ("glossary", "术语"),
    ("plain", "标签"),
)


def diff_change_labels(before: dict | None, after: dict | None) -> list[str]:
    """对比变更前后 payload，返回变更字段中文标签（顺序稳定）

    列编辑传入单列 dict 同样适用（列仅 displayName/description/constraint/tags）。
    """
    before = before or {}
    after = after or {}
    labels: list[str] = []
    for key, label in _FIELD_LABELS.items():
        before_value = before.get(key)
        after_value = after.get(key)
        if key == "certification":
            changed = _certification_signature(before_value) != _certification_signature(after_value)
        elif key in ("owners", "domains"):
            changed = _reference_signature(before_value) != _reference_signature(after_value)
        else:
            changed = _scalar_signature(before_value) != _scalar_signature(after_value)
        if changed:
            labels.append(label)

    before_tags = _tag_family_sets(before.get("tags"))
    after_tags = _tag_family_sets(after.get("tags"))
    for family, label in _TAG_FAMILY_LABELS:
        if before_tags[family] != after_tags[family]:
            labels.append(label)
    return labels


async def record_entity_change(
    session: AsyncSession,
    *,
    entity_type: str,
    entity_id: str,
    entity_fqn: str,
    before: dict | None,
    after: dict | None,
    user_id: str | None,
    subject: str | None = None,
) -> None:
    """变更标签非空时写一条活动线程（同事务，请求回滚即丢弃）

    subject 为变更对象描述（如「列 x.y.z」），并入明细首位；缺省指实体本身。
    """
    if not user_id:
        return
    labels = diff_change_labels(before, after)
    if not labels:
        return
    # subject（如「列 x」）并入明细首位，消息统一从「更新了基础信息：」起头，
    # 前端活动卡片按头段拆分（正文=首段之后明细）
    if subject:
        labels = [subject, *labels]
    message = f"更新了基础信息：{'、'.join(labels)}"
    session.add(
        OmThread(
            type="Conversation",
            about=f"<#E::{entity_type}::{entity_fqn}>",
            entity_type=entity_type,
            entity_id=entity_id,
            message=message,
            created_by=user_id,
        )
    )
    await session.flush()


def _scalar_signature(value) -> str | None:
    """标量归一（None/空串等价；非标量走 repr 稳定形态）"""
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    return repr(value)


def _reference_signature(value) -> frozenset[str]:
    """引用数组归一成标识集合（id/fqn/name，顺序不敏感）"""
    if not isinstance(value, list):
        return frozenset()
    identities: list[str] = []
    for item in value:
        if isinstance(item, dict):
            ident = (
                item.get("fullyQualifiedName")
                or item.get("tagFQN")
                or item.get("id")
                or item.get("name")
            )
        elif item is not None:
            ident = str(item)
        else:
            continue
        if ident:
            identities.append(str(ident))
    return frozenset(identities)


def _certification_signature(value) -> str | None:
    """OM Certification 归一：{tagLabel:{tagFQN}} / TagLabel / 字符串"""
    if value is None:
        return None
    label = value.get("tagLabel") if isinstance(value, dict) else value
    if label is None:
        label = value
    if isinstance(label, dict):
        return str(label.get("tagFQN") or label.get("name") or label.get("displayName") or "")
    return str(label)


def _tag_family_sets(tags) -> dict[str, frozenset[str]]:
    """tags 数组按家族归类（Tier.*=分级、certification.*=认证、Glossary 源=术语）"""
    tier: list[str] = []
    certification: list[str] = []
    glossary: list[str] = []
    plain: list[str] = []
    for item in tags if isinstance(tags, list) else []:
        if not isinstance(item, dict):
            continue
        fqn = str(item.get("tagFQN") or item.get("fullyQualifiedName") or "")
        if not fqn:
            continue
        if fqn == "Tier" or fqn.startswith("Tier."):
            tier.append(fqn)
        elif fqn.lower().startswith("certification"):
            certification.append(fqn)
        elif item.get("source") == "Glossary":
            glossary.append(fqn)
        else:
            plain.append(fqn)
    return {
        "tier": frozenset(tier),
        "certification": frozenset(certification),
        "glossary": frozenset(glossary),
        "plain": frozenset(plain),
    }
