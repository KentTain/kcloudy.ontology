"""ontology 租户初始化器

创建租户时按 framework TenantInitializer Protocol 执行：幂等预置 PII 与
Tier/Certification 分类（默认租户与存量租户启动 seed 同源
seed_template，双通道同源先例 erp services/seed_template）。
注册于 application_web 启动注册表。
"""

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

_logger = logger.bind(name=__name__)


class OntologyTenantInitializer:
    """ontology 模块租户初始化器"""

    async def initialize_tenant(
        self,
        session: AsyncSession,
        tenant_id: str,
        creator_user_id: str | None = None,
    ) -> None:
        from ontology.services.classification.seed_template import (
            provision_pii_classification,
            provision_tier_certification,
        )

        created, synced = await provision_tier_certification(session, tenant_id)
        pii_created = await provision_pii_classification(session, tenant_id)
        _logger.info(
            f"ontology 租户初始化完成: tenant_id={tenant_id} pii={pii_created} "
            f"tier_cert={created} synced={synced}"
        )


ontology_tenant_initializer = OntologyTenantInitializer()
