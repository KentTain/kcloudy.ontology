"""ontology 启动种子：PII 自动分类（OM 上游平移）

上游 OpenMetadata 经服务端 migration LoadTags 加载
json/data/tags/piiTagsWithRecognizers.json（PII 分类 + None/NonSensitive/Sensitive
三标签及识别器清单）；vendor TagProcessor（metadata/pii/classification_manager）
启动拉取 GET /classifications 过滤 autoClassificationConfig.enabled、
GET /tags?parent=PII 过滤 recognizers 非空——缺种子自动打标整轮空转。

双通道同源：本 seed 枚举现存租户补灌，新租户走 OntologyTenantInitializer
（见 framework AGENTS.md「种子数据分类与通道判定」）；
幂等：分类与标签均按 FQN 已存在即跳过。
"""

from framework.utils.log_util import write_success


async def run(*, dry_run: bool = False) -> int:
    """枚举现存租户补灌 PII 分类种子；返回新建总数（dry_run 恒 0）"""
    if dry_run:
        return 0

    from sqlalchemy import select

    from framework.database.core.engine import get_session
    from ontology.services.classification.seed_template import (
        provision_pii_classification,
    )
    from tenant.models import Tenant

    total = 0
    async with get_session() as session:
        result = await session.execute(select(Tenant.id))
        tenant_ids = [row[0] for row in result.all()]
        for tenant_id in tenant_ids:
            total += await provision_pii_classification(session, str(tenant_id))

    if total:
        write_success(f"[ontology] 已预置 PII 自动分类种子 {total} 条")
    return total
