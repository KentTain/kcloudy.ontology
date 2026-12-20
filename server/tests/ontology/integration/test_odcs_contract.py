"""ODCS 3.1.0 契约导入链路集成测试（真库）

覆盖需求验收第 4 条：含 id/arguments 契约按 id 幂等生成/更新用例、
createTestCases=false 不生成、ODCS 用例普通 PATCH 被拒（409）、
非法 arguments 400、导出往返。itest 专用租户，用后清理。
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityConflictError, EntityValidationError
from ontology.entities import TEST_CASE_SPEC
from ontology.models.quality import TestCaseEntity as CaseEntityModel
from ontology.services.contract.odcs_service import (
    assert_odcs_case_patchable,
    odcs_service,
)
from framework.entity.repository import EntityRepository
from ontology.services.search.embedding_provider import set_embedding_provider
from ontology.services.asset.asset_service import asset_service
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT = "itest-odcs-c"

_ODCS_YAML = """\
apiVersion: v3.1.0
kind: DataContract
name: orders-contract
version: 1.0.0
status: active
description:
  purpose: 订单主数据质量契约
schema:
  - name: odcs-table
quality:
  - id: rule-not-null
    name: 非空校验
    metric: notNull
    column: order_no
  - id: rule-valid-values
    name: 状态值域
    metric: validValues
    column: status
    arguments:
      validValues: [CREATED, PAID]
  - name: 规则无 id
    metric: rowCountEqual
    arguments:
      value: 100
"""

_TABLE_CLEANUP = (
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)

_QUALITY_CLEANUP = (
    "om_test_case_result",
    "om_incident_status",
    "om_dimension_result",
    "om_sample_data",
    "om_profile",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
)

_CONTRACT_CLEANUP = (
    "om_data_contract_entity_version",
    "om_data_contract_entity",
)


@pytest_asyncio.fixture()
async def odcs_engine(postgres_engine):
    register_tenant_auto_filter()
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

    async def _cleanup(engine):
        async with engine.begin() as conn:
            for table in (*_CONTRACT_CLEANUP, *_QUALITY_CLEANUP, *_TABLE_CLEANUP):
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT}'")
                )

    await _cleanup(postgres_engine)
    yield postgres_engine
    await _cleanup(postgres_engine)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()
    set_embedding_provider(None)


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(er, "event_publisher", stub)


@pytest.fixture(autouse=True)
def _vector_unavailable():
    class _Failing:
        async def embed(self, texts):
            raise RuntimeError("测试环境向量不可用")

    set_embedding_provider(_Failing())
    yield
    set_embedding_provider(None)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _seed_table(engine) -> str:
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService", session, {"name": "pg", "serviceType": "Postgres"}
        )
        database = await asset_service.create_asset(
            "database", session, {"name": "crm", "parent": "pg"}
        )
        await session.commit()
        schema = await asset_service.create_asset(
            "databaseSchema",
            session,
            {"name": "public", "parent": database.fully_qualified_name},
        )
        await session.commit()
        table = await asset_service.create_asset(
            "table",
            session,
            {
                "name": "orders",
                "parent": schema.fully_qualified_name,
                "columns": [
                    {"name": "order_no", "dataType": "VARCHAR"},
                    {"name": "status", "dataType": "VARCHAR"},
                ],
            },
        )
        await session.commit()
        return table.fully_qualified_name


@pytest.mark.integration
@pytest.mark.asyncio
class TestOdcsContractImport:
    async def test_import_creates_cases_by_rule_id(self, odcs_engine):
        """导入含 id/arguments 契约 → 规则按 id 生成用例并挂 basic 套件"""
        table_fqn = await _seed_table(odcs_engine)
        yaml_text = _ODCS_YAML.replace("odcs-table", table_fqn)
        async with _session(odcs_engine) as session:
            contract = await odcs_service.import_from_yaml(
                session,
                yaml_text,
                entity_id=table_fqn,
                entity_type="table",
            )
            await session.commit()
            assert contract.fully_qualified_name == f"{table_fqn}.orders-contract"
            rules = contract.payload["odcsQualityRules"]
            assert rules[0]["id"] == "rule-not-null"
            assert rules[1]["arguments"]["validValues"] == ["CREATED", "PAID"]

            cases = {
                case.name: case
                for case in (await EntityRepository(TEST_CASE_SPEC).list_entities(
                    session, limit=100
                ))
            }
            no_id_name = f"{contract.fully_qualified_name}.2"
            assert set(cases) == {"rule-not-null", "rule-valid-values", no_id_name}
            not_null = cases["rule-not-null"]
            assert not_null.payload["testDefinition"] == "columnValuesToBeNotNull"
            assert (
                not_null.payload["entityLink"]
                == f"<#E::table::{table_fqn}::columns::order_no>"
            )
            in_set = cases["rule-valid-values"]
            assert in_set.payload["testDefinition"] == "columnValuesToBeInSet"
            assert in_set.payload["parameterValues"]["allowedValues"] == ["CREATED", "PAID"]
            # 无 id 规则缺省名 {contractFqn}.{index}（已在集合断言中覆盖）
            # ODCS 用例挂 basic 套件且带物化键
            assert not_null.payload["odcsDataContractFqn"] == contract.fully_qualified_name
            assert not_null.payload["testSuite"]["fullyQualifiedName"] == f"{table_fqn}.testSuite"

    async def test_reimport_same_id_upserts(self, odcs_engine):
        """同 id 规则重导入 → 用例更新（版本递增、数量不变）"""
        table_fqn = await _seed_table(odcs_engine)
        yaml_text = _ODCS_YAML.replace("odcs-table", table_fqn)
        async with _session(odcs_engine) as session:
            await odcs_service.import_from_yaml(
                session, yaml_text, entity_id=table_fqn, entity_type="table"
            )
            await session.commit()
        updated = _ODCS_YAML.replace(
            "validValues: [CREATED, PAID]", "validValues: [CREATED, PAID, SHIPPED]"
        ).replace("odcs-table", table_fqn)
        async with _session(odcs_engine) as session:
            await odcs_service.create_or_update_from_yaml(
                session, updated, entity_id=table_fqn, entity_type="table", mode="replace"
            )
            await session.commit()
            cases = {
                case.name: case
                for case in (await EntityRepository(TEST_CASE_SPEC).list_entities(
                    session, limit=100
                ))
            }
            assert len(cases) == 3
            assert cases["rule-valid-values"].payload["parameterValues"][
                "allowedValues"
            ] == ["CREATED", "PAID", "SHIPPED"]
            assert cases["rule-valid-values"].version == Decimal("0.2")

    async def test_create_test_cases_false_skips_generation(self, odcs_engine):
        """createTestCases=false 仅落契约不生成用例"""
        table_fqn = await _seed_table(odcs_engine)
        yaml_text = _ODCS_YAML.replace("odcs-table", table_fqn)
        async with _session(odcs_engine) as session:
            await odcs_service.import_from_yaml(
                session,
                yaml_text,
                entity_id=table_fqn,
                entity_type="table",
                create_test_cases=False,
            )
            await session.commit()
            cases = await EntityRepository(TEST_CASE_SPEC).list_entities(session, limit=100)
            assert cases == []

    async def test_patch_guard_rejects_odcs_case(self, odcs_engine):
        """ODCS 用例普通 PATCH 被守卫拒绝（409）；普通用例放行"""
        table_fqn = await _seed_table(odcs_engine)
        yaml_text = _ODCS_YAML.replace("odcs-table", table_fqn)
        async with _session(odcs_engine) as session:
            await odcs_service.import_from_yaml(
                session, yaml_text, entity_id=table_fqn, entity_type="table"
            )
            await session.commit()
            cases = await EntityRepository(TEST_CASE_SPEC).list_entities(session, limit=100)
            odcs_case = next(c for c in cases if c.name == "rule-not-null")
            with pytest.raises(EntityConflictError):
                assert_odcs_case_patchable(odcs_case.payload)
            # 普通 payload 放行
            assert_odcs_case_patchable({"testDefinition": "columnValuesToBeNotNull"})

    async def test_invalid_arguments_rejected(self, odcs_engine):
        """arguments 非对象 → 400（EntityValidationError）"""
        table_fqn = await _seed_table(odcs_engine)
        bad_yaml = _ODCS_YAML.replace(
            "validValues: [CREATED, PAID]", "validValues: not-a-list"
        ).replace("odcs-table", table_fqn)
        # validValues 列表形态错误（标量）→ 规则翻用例时 400
        async with _session(odcs_engine) as session:
            with pytest.raises(EntityValidationError):
                await odcs_service.import_from_yaml(
                    session, bad_yaml, entity_id=table_fqn, entity_type="table"
                )

    async def test_export_roundtrip(self, odcs_engine):
        """导出 YAML 回读含规则 id/arguments 与 kind/apiVersion"""
        table_fqn = await _seed_table(odcs_engine)
        yaml_text = _ODCS_YAML.replace("odcs-table", table_fqn)
        async with _session(odcs_engine) as session:
            contract = await odcs_service.import_from_yaml(
                session, yaml_text, entity_id=table_fqn, entity_type="table"
            )
            await session.commit()
            exported = await odcs_service.export_to_yaml(session, contract.id)
        assert "kind: DataContract" in exported
        assert "rule-not-null" in exported
        assert "validValues" in exported
