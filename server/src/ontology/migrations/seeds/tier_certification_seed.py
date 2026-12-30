"""ontology 启动种子：Tier 分级 / Certification 认证分类（OM 上游平移+中文化）

上游 OpenMetadata 经服务端 migration LoadTags 加载
json/data/tags/tierTags.json 与 certification.json（Tier.Tier1-5、
Certification.Bronze/Silver/Gold）；连接库编辑弹窗的分级/认证下拉
（GET /tags?parent=Tier|Certification）依赖这两套系统分类，缺种子下拉恒空。

中文化：displayName 与 description 均由种子托管（分类「数据分级/数据认证」、
标签一级-五级/青铜-黄金及各自中文描述），种子重跑同步存量行托管字段
（系统行 off-OM 增强）。

双通道同源：本 seed 枚举现存租户补灌，新租户走 OntologyTenantInitializer
（见 framework AGENTS.md「种子数据分类与通道判定」）；
幂等：分类与标签均按 FQN 查重，已存在则仅同步种子托管字段。
"""

from framework.utils.log_util import write_success


async def run(*, dry_run: bool = False) -> int:
    """枚举现存租户补灌 Tier/Certification 分类种子；返回新建+同步总数（dry_run 恒 0）"""
    if dry_run:
        return 0

    from sqlalchemy import select

    from framework.database.core.engine import get_session
    from ontology.services.classification.seed_template import (
        provision_tier_certification,
    )
    from tenant.models import Tenant

    total_created = 0
    total_synced = 0
    async with get_session() as session:
        result = await session.execute(select(Tenant.id))
        tenant_ids = [row[0] for row in result.all()]
        for tenant_id in tenant_ids:
            created, synced = await provision_tier_certification(session, str(tenant_id))
            total_created += created
            total_synced += synced

    if total_created:
        write_success(f"[ontology] 已预置 Tier/Certification 分类种子 {total_created} 条")
    if total_synced:
        write_success(f"[ontology] 已同步 Tier/Certification 种子托管字段 {total_synced} 条")
    return total_created + total_synced
