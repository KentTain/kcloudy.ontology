"""ontology 默认租户种子数据初始化：Tier 分级 / Certification 认证分类（OM 上游平移+中文化）

上游 OpenMetadata 经服务端 migration LoadTags 加载
json/data/tags/tierTags.json 与 certification.json（Tier.Tier1-5、
Certification.Bronze/Silver/Gold）；连接库编辑弹窗的分级/认证下拉
（GET /tags?parent=Tier|Certification）依赖这两套系统分类，缺种子下拉恒空。

中文化：displayName 与 description 均由种子托管（分类「数据分级/数据认证」、
标签一级-五级/青铜-黄金及各自中文描述），种子重跑同步存量行托管字段
（系统行 off-OM 增强）。

幂等：分类与标签均按 FQN 查重，已存在则仅同步种子托管字段。
"""

import json
from pathlib import Path

from framework.utils.log_util import write_success, write_warning

SEED_DIR = Path(__file__).parent
SEED_FILES = (
    SEED_DIR / "tier_tags.json",
    SEED_DIR / "certification_tags.json",
)


async def run(*, dry_run: bool = False) -> int:
    """初始化默认租户 Tier/Certification 分类种子数据

    Args:
        dry_run: 仅预览，不写入数据库

    Returns:
        初始化/同步的记录数
    """
    if dry_run:
        return 0

    from framework.configs import get_settings
    from framework.database.core.engine import get_session
    from framework.tenant.context import TenantContext
    from ontology.entities import CLASSIFICATION_SPEC
    from ontology.services.classification.classification_service import tag_service
    from ontology.services.entity.entity_repository import EntityRepository

    tenant_id = get_settings().tenant.default_tenant_id
    repository = EntityRepository(CLASSIFICATION_SPEC)

    # 种子托管字段：payload.displayName（中文化）、payload.style 与 description
    # （系统行 description 也随种子中文化，OM LoadTags 升级同语义）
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
    TenantContext.set_tenant_id(tenant_id)
    try:
        async with get_session() as session:
            for seed_file in SEED_FILES:
                seed = json.loads(seed_file.read_text(encoding="utf-8"))
                body = seed["createClassification"]
                classification = await repository.get_by_fqn(session, body["name"])
                if classification is None:
                    payload = {
                        k: v
                        for k, v in body.items()
                        if k != "name" and v is not None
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
                else:
                    if _sync_managed_fields(classification, body):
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
    finally:
        TenantContext.clear()

    if created:
        write_success(f"[ontology] 已预置 Tier/Certification 分类种子 {created} 条")
    if synced:
        write_success(f"[ontology] 已同步 Tier/Certification 种子托管字段 {synced} 条")
    return created + synced
