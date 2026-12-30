"""ontology 租户初始化器单元测试（初始化步骤编排）"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ontology.services.tenant_initializer import (
    OntologyTenantInitializer,
    ontology_tenant_initializer,
)


@pytest.mark.unit
class TestOntologyTenantInitializer:
    """initialize_tenant 两步编排：Tier/Certification 分类 → PII 分类（同源 seed_template）"""

    @pytest.mark.asyncio
    async def test_runs_two_provisions_with_expected_args(self):
        """
        场景：创建租户事务内的 ontology 初始化
        WHEN: initialize_tenant(session, tenant_id)
        THEN: 两个 provision 按序执行，session 与 tenant_id 透传
        """
        session = MagicMock()

        with patch(
            "ontology.services.classification.seed_template.provision_tier_certification",
            new_callable=AsyncMock,
            return_value=(2, 1),
        ) as mock_tier, patch(
            "ontology.services.classification.seed_template.provision_pii_classification",
            new_callable=AsyncMock,
            return_value=4,
        ) as mock_pii:
            await OntologyTenantInitializer().initialize_tenant(session, "tenant-001")

        mock_tier.assert_awaited_once_with(session, "tenant-001")
        mock_pii.assert_awaited_once_with(session, "tenant-001")

    @pytest.mark.asyncio
    async def test_creator_user_id_optional(self):
        """
        场景：creator_user_id 缺省（seed 引导默认租户场景）
        WHEN: 不传创建人
        THEN: 正常执行无异常
        """
        session = MagicMock()

        with patch(
            "ontology.services.classification.seed_template.provision_tier_certification",
            new_callable=AsyncMock,
            return_value=(0, 0),
        ), patch(
            "ontology.services.classification.seed_template.provision_pii_classification",
            new_callable=AsyncMock,
            return_value=0,
        ):
            await ontology_tenant_initializer.initialize_tenant(
                session, "tenant-002", None
            )
