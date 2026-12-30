"""ontology 分类种子模板（单一真相源）

启动 seed（枚举现存租户补灌）与新租户初始化（OntologyTenantInitializer）
同走 provision_* 幂等实例化（先例 erp services/seed_template 双通道同源）。
实体引擎 get_by_fqn 走 ORM 租户拦截器、tag_service.create_tag 无显式租户
参数——provision 内部自管租户上下文（保存外层值，finally 恢复）；
事务归调用方，不 commit。
"""

import json
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from framework.tenant.context import TenantContext
from framework.utils.log_util import write_warning

_SEED_DIR = Path(__file__).resolve().parents[2] / "migrations" / "seeds"
_PII_SEED_FILE = _SEED_DIR / "pii_tags_with_recognizers.json"
_TIER_SEED_FILES = (_SEED_DIR / "tier_tags.json", _SEED_DIR / "certification_tags.json")


@contextmanager
def _tenant_ctx(tenant_id: str):
    previous = TenantContext.get_tenant_id()
    TenantContext.set_tenant_id(tenant_id)
    try:
        yield
    finally:
        TenantContext.set_tenant_id(previous)


async def provision_pii_classification(session: AsyncSession, tenant_id: str) -> int:
    """按租户幂等预置 PII 分类与标签（已存在跳过）；返回新建数"""
    from ontology.entities import CLASSIFICATION_SPEC
    from ontology.services.classification.classification_service import tag_service
    from ontology.services.entity.entity_repository import EntityRepository

    seed = json.loads(_PII_SEED_FILE.read_text(encoding="utf-8"))
    repository = EntityRepository(CLASSIFICATION_SPEC)
    created = 0
    with _tenant_ctx(tenant_id):
        body = seed["createClassification"]
        if await repository.get_by_fqn(session, body["name"]) is None:
            payload = {k: v for k, v in body.items() if k != "name"}
            await repository.create(
                session,
                name=body["name"],
                payload=payload,
                fully_qualified_name=body["name"],
                tenant_id=tenant_id,
            )
            created += 1
        else:
            write_warning("[ontology] PII 分类已存在，跳过分类创建")
        for tag in seed["createTags"]:
            if (
                await tag_service.repository.get_by_fqn(session, f"PII.{tag['name']}")
                is not None
            ):
                write_warning(f"[ontology] 标签 PII.{tag['name']} 已存在，跳过")
                continue
            await tag_service.create_tag(
                session, {**tag, "classification": body["name"]}
            )
            created += 1
    return created


async def provision_tier_certification(
    session: AsyncSession, tenant_id: str
) -> tuple[int, int]:
    """按租户幂等预置/同步 Tier 与 Certification 分类；返回 (新建数, 同步数)

    中文化托管字段（payload.displayName/style 与 description）已存在时
    随种子重跑同步（系统行 off-OM 增强）。
    """
    from ontology.entities import CLASSIFICATION_SPEC
    from ontology.services.classification.classification_service import tag_service
    from ontology.services.entity.entity_repository import EntityRepository

    repository = EntityRepository(CLASSIFICATION_SPEC)

    def _sync_managed_fields(entity, body: dict) -> bool:
        """按种子刷新 payload 托管键，有变化才写"""
        changed = False
        for key in ("displayName", "style", "description"):
            want = body.get(key)
            if want is None:
                continue
            if (entity.payload or {}).get(key) != want:
                entity.payload = {**(entity.payload or {}), key: want}
                changed = True
        return changed

    created = 0
    synced = 0
    with _tenant_ctx(tenant_id):
        for seed_file in _TIER_SEED_FILES:
            seed = json.loads(seed_file.read_text(encoding="utf-8"))
            body = seed["createClassification"]
            classification = await repository.get_by_fqn(session, body["name"])
            if classification is None:
                payload = {
                    k: v for k, v in body.items() if k != "name" and v is not None
                }
                payload["mutuallyExclusive"] = body.get("mutuallyExclusive") in (
                    True,
                    "true",
                    "True",
                )
                await repository.create(
                    session,
                    name=body["name"],
                    payload=payload,
                    fully_qualified_name=body["name"],
                    tenant_id=tenant_id,
                )
                created += 1
            elif _sync_managed_fields(classification, body):
                synced += 1
            for tag in seed["createTags"]:
                tag_fqn = f"{body['name']}.{tag['name']}"
                existing = await tag_service.repository.get_by_fqn(session, tag_fqn)
                if existing is not None:
                    if _sync_managed_fields(existing, tag):
                        synced += 1
                    continue
                await tag_service.create_tag(
                    session, {**tag, "classification": body["name"]}
                )
                created += 1
    return created, synced
