"""治理知识语料化导出单元测试（缺口③：三 kind 生成 + 写存储/登记链）"""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from ontology.services.governance import governance_export_service
from ontology.services.governance.governance_export_service import (
    GovernanceExportError,
    export_governance_knowledge,
)

TENANT_ID = "tenant-1"
USER_ID = "user-1"


def _entity(name: str, payload: dict, version: str = "0.3") -> SimpleNamespace:
    return SimpleNamespace(
        name=name,
        fully_qualified_name=f"root.{name}",
        version=Decimal(version),
        payload=payload,
    )


def _iter(items):
    async def _gen(session, entity_type):
        for item in items:
            yield item

    return _gen


class TestCollectors:
    async def test_glossary_render(self):
        terms = [
            _entity(
                "customer",
                {
                    "displayName": "客户",
                    "description": "下单的自然人或组织",
                    "synonyms": ["顾客", "买家"],
                    "glossary": {"fullyQualifiedName": "业务术语表"},
                    "status": "Approved",
                    "relatedTerms": [{"fullyQualifiedName": "root.order"}],
                },
                version="1.2",
            ),
        ]
        with patch.object(governance_export_service, "_iter_entities", _iter(terms)):
            lines, stats, version = await governance_export_service._collect_glossary(None)

        assert stats == {"terms": 1}
        assert version == "1.2"
        markdown = "\n".join(lines)
        assert "### 客户" in markdown
        assert "customer" in markdown
        assert "**同义词**：顾客、买家" in markdown
        assert "**所属术语表**：业务术语表" in markdown
        assert "**状态**：Approved" in markdown
        assert "下单的自然人或组织" in markdown
        assert "**关联术语**：root.order" in markdown

    async def test_table_schema_render(self):
        tables = [
            _entity(
                "orders",
                {
                    "displayName": "订单表",
                    "description": "订单主表",
                    "columns": [
                        {"name": "id", "dataType": "bigint", "description": "主键"},
                        {"name": "amount", "dataType": "numeric"},
                    ],
                },
            ),
        ]
        with patch.object(governance_export_service, "_iter_entities", _iter(tables)):
            lines, stats, version = await governance_export_service._collect_table_schema(None)

        assert stats == {"tables": 1, "columns": 2}
        markdown = "\n".join(lines)
        assert "### 订单表" in markdown
        assert "`root.orders`" in markdown
        assert "| id | bigint | 主键 |" in markdown

    async def test_quality_runbook_render(self):
        definitions = [
            _entity(
                "columnValuesToBeNotNull",
                {
                    "displayName": "列值非空校验",
                    "description": "检查列值不允许为空",
                    "entityType": "column",
                    "testPlatforms": ["openmetadata"],
                },
            ),
        ]
        with patch.object(
            governance_export_service, "_iter_entities", _iter(definitions)
        ):
            lines, stats, _ = await governance_export_service._collect_quality_runbook(None)

        assert stats == {"test_definitions": 1}
        markdown = "\n".join(lines)
        assert "### 列值非空校验" in markdown
        assert "**适用实体类型**：column" in markdown
        assert "**人工补全段**" in markdown
        assert "失败处置步骤" in markdown


class TestExportGovernanceKnowledge:
    async def test_invalid_kind_rejected(self):
        with pytest.raises(GovernanceExportError, match="不支持的导出类型"):
            await export_governance_knowledge(None, "unknown")

    async def test_empty_dataset_rejected(self):
        with (
            patch.object(
                governance_export_service,
                "_iter_entities",
                _iter([]),
            ),
            patch.object(governance_export_service, "get_tenant_id", return_value=TENANT_ID),
            patch.object(governance_export_service, "get_user_id", return_value=USER_ID),
        ):
            # table_schema 数据集为 0 张表 → stats.tables == 0 → 拒绝
            with pytest.raises(GovernanceExportError, match="数据集为空"):
                await export_governance_knowledge(None, "table_schema")

    async def test_happy_chain_registers_to_personal_library(self):
        terms = [
            _entity(
                "customer",
                {"displayName": "客户", "description": "客户主数据", "synonyms": ["顾客"]},
                version="2.0",
            )
        ]
        upload = AsyncMock()
        register = AsyncMock(
            return_value={"document_id": "doc-1", "library_id": "lib-1"}
        )
        with (
            patch.object(governance_export_service, "_iter_entities", _iter(terms)),
            patch.object(governance_export_service, "get_tenant_id", return_value=TENANT_ID),
            patch.object(governance_export_service, "get_user_id", return_value=USER_ID),
            patch(
                "ontology.services.governance.governance_export_service.TenantMinioStorage.upload",
                new=upload,
            ),
            patch(
                "framework.configs.settings.get_settings",
                return_value=SimpleNamespace(oss=SimpleNamespace(bucket="platform")),
            ),
            patch(
                "ontology.services.governance.governance_export_service.get_document_client",
                return_value=SimpleNamespace(register_file=register),
            ),
        ):
            result = await export_governance_knowledge(None, "glossary")

        # 对象存储：正式区桶 + ontology-export 前缀 + markdown mime
        upload.assert_awaited_once()
        bucket, key = upload.await_args.args[:2]
        assert bucket == "platform"
        assert key.startswith(f"ontology-export/{TENANT_ID}/{USER_ID}/")
        assert key.endswith(".md")
        assert upload.await_args.kwargs["content_type"] == "text/markdown"
        assert upload.await_args.kwargs["skip_tenant"] is True
        content = upload.await_args.args[2]
        assert "源版本号：2.0" in content.decode("utf-8")

        # 登记个人文档库：purpose 语料化标记 + 文件名中文前缀
        register.assert_awaited_once()
        request = register.await_args.args[1]
        assert request["purpose"] == "ontology_governance_export"
        assert request["mime_type"] == "text/markdown"
        assert request["name"].startswith("术语库-")
        assert request["size"] == len(content)

        assert result["document_id"] == "doc-1"
        assert result["library_id"] == "lib-1"
        assert result["stats"] == {"terms": 1}
        assert result["source_version"] == "2.0"

    async def test_register_rejected_raises(self):
        terms = [_entity("customer", {"displayName": "客户"})]
        with (
            patch.object(governance_export_service, "_iter_entities", _iter(terms)),
            patch.object(governance_export_service, "get_tenant_id", return_value=TENANT_ID),
            patch.object(governance_export_service, "get_user_id", return_value=USER_ID),
            patch(
                "ontology.services.governance.governance_export_service.TenantMinioStorage.upload",
                new=AsyncMock(),
            ),
            patch(
                "framework.configs.settings.get_settings",
                return_value=SimpleNamespace(oss=SimpleNamespace(bucket="platform")),
            ),
            patch(
                "ontology.services.governance.governance_export_service.get_document_client",
                return_value=SimpleNamespace(
                    register_file=AsyncMock(return_value=None)
                ),
            ),
        ):
            with pytest.raises(GovernanceExportError, match="登记个人文档库被拒绝"):
                await export_governance_knowledge(None, "glossary")
