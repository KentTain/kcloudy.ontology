"""ontology 默认租户种子数据初始化：PII 自动分类种子（OM 上游平移）

上游 OpenMetadata 经服务端 migration LoadTags 加载
json/data/tags/piiTagsWithRecognizers.json（PII 分类 + None/NonSensitive/Sensitive
三标签及识别器清单）；vendor TagProcessor（metadata/pii/classification_manager）
启动拉取 GET /classifications 过滤 autoClassificationConfig.enabled、
GET /tags?parent=PII 过滤 recognizers 非空——缺种子自动打标整轮空转。
幂等：分类与标签均按 FQN 已存在即跳过。
"""

import json
from pathlib import Path

from framework.utils.log_util import write_success, write_warning

SEED_FILE = Path(__file__).parent / "pii_tags_with_recognizers.json"


async def run(*, dry_run: bool = False) -> int:
    """初始化默认租户 PII 分类种子数据

    Args:
        dry_run: 仅预览，不写入数据库

    Returns:
        初始化的记录数
    """
    if dry_run:
        return 0

    from framework.configs import get_settings
    from framework.database.core.engine import get_session
    from framework.tenant.context import TenantContext
    from ontology.entities import CLASSIFICATION_SPEC
    from ontology.services.classification.classification_service import tag_service
    from ontology.services.entity.entity_repository import EntityRepository

    seed = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    tenant_id = get_settings().tenant.default_tenant_id
    repository = EntityRepository(CLASSIFICATION_SPEC)

    created = 0
    TenantContext.set_tenant_id(tenant_id)
    try:
        async with get_session() as session:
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
                if await tag_service.repository.get_by_fqn(
                    session, f"PII.{tag['name']}"
                ) is not None:
                    write_warning(f"[ontology] 标签 PII.{tag['name']} 已存在，跳过")
                    continue
                await tag_service.create_tag(session, {**tag, "classification": body["name"]})
                created += 1
    finally:
        TenantContext.clear()

    if created:
        write_success(f"[ontology] 已预置 PII 自动分类种子 {created} 条")
    return created
