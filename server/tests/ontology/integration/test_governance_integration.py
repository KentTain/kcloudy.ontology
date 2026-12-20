"""治理域集成测试（真库）

覆盖 specs/ontology-governance 场景：
互斥分类挂载冲突、术语循环父子拒绝、CSV 导入原子回滚与往返、跨租户标签引用 4xx、
术语状态流转与版本链。
测试租户专用 itest-gov-a/b，用例后按租户清理全部 ontology 表。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityConflictError, EntityNotFoundError
from framework.entity import repository as entity_repository_module
from ontology.services.classification.classification_service import tag_service
from ontology.services.glossary.glossary_csv_service import CsvImportError, glossary_csv_service
from ontology.services.glossary.glossary_service import glossary_term_service
from ontology.services.classification.tag_application_service import tag_application_service

TENANT_A = "itest-gov-a"
TENANT_B = "itest-gov-b"

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
    "classification_entity_version",
    "classification_entity",
    "tag_entity_version",
    "tag_entity",
    "metric_entity_version",
    "metric_entity",
    "domain_entity_version",
    "domain_entity",
    "data_product_entity_version",
    "data_product_entity",
    "entity_relation",
)


@pytest_asyncio.fixture()
async def gov_engine(postgres_engine):
    register_tenant_auto_filter()
    async def _cleanup(engine):
        async with engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id IN ('{TENANT_A}', '{TENANT_B}')")
                )

    await _cleanup(postgres_engine)
    yield postgres_engine
    await _cleanup(postgres_engine)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def no_event_publish(monkeypatch):
    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(entity_repository_module, "event_publisher", stub)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _create_glossary_with_term(engine, glossary_name="crm", term_name="customer"):
    async with _session(engine) as session:
        glossary = await entity_repository_module.EntityRepository(
            __import__("ontology.entities", fromlist=["GLOSSARY_SPEC"]).GLOSSARY_SPEC
        ).create(session, name=glossary_name, payload={"displayName": glossary_name})
        term = await glossary_term_service.create_term(
            session, {"name": term_name, "glossary": glossary.fully_qualified_name}
        )
        await session.commit()
        return glossary, term


@pytest.mark.integration
@pytest.mark.asyncio
class TestGovernanceIntegration:
    async def test_mutually_exclusive_tag_conflict(self, gov_engine):
        """互斥分类：同分类第二标签被拒；非互斥分类可多标签"""
        async with _session(gov_engine) as session:
            from framework.entity.repository import EntityRepository
            from ontology.entities import CLASSIFICATION_SPEC

            cls_repo = EntityRepository(CLASSIFICATION_SPEC)
            await cls_repo.create(
                session, name="PII", payload={"mutuallyExclusive": True}
            )
            await cls_repo.create(
                session, name="TIER", payload={"mutuallyExclusive": False}
            )
            await session.commit()

        async with _session(gov_engine) as session:
            await tag_service.create_tag(session, {"name": "Sensitive", "classification": "PII"})
            await tag_service.create_tag(session, {"name": "None", "classification": "PII"})
            await tag_service.create_tag(session, {"name": "Gold", "classification": "TIER"})
            await tag_service.create_tag(session, {"name": "Silver", "classification": "TIER"})
            await session.commit()

        _, term = await _create_glossary_with_term(gov_engine)

        async with _session(gov_engine) as session:
            await tag_application_service.apply_tag(
                session, "glossaryTerms", term.fully_qualified_name, "PII.Sensitive"
            )
            await session.commit()

        async with _session(gov_engine) as session:
            with pytest.raises(EntityConflictError):
                await tag_application_service.apply_tag(
                    session, "glossaryTerms", term.fully_qualified_name, "PII.None"
                )
            await session.rollback()

        async with _session(gov_engine) as session:
            await tag_application_service.apply_tag(
                session, "glossaryTerms", term.fully_qualified_name, "TIER.Gold"
            )
            await tag_application_service.apply_tag(
                session, "glossaryTerms", term.fully_qualified_name, "TIER.Silver"
            )
            await session.commit()

        async with _session(gov_engine) as session:
            from ontology.entities import GLOSSARY_TERM_SPEC

            reloaded = await EntityRepository(GLOSSARY_TERM_SPEC).get_by_fqn(
                session, term.fully_qualified_name
            )
            applied = sorted(t["tagFQN"] for t in reloaded.payload["tags"])
            assert applied == ["PII.Sensitive", "TIER.Gold", "TIER.Silver"]

    async def test_term_cycle_rejected(self, gov_engine):
        """循环父子：把父设为后代必须拒绝；合法层级创建可用"""
        _, term_a = await _create_glossary_with_term(gov_engine, term_name="a")

        async with _session(gov_engine) as session:
            term_b = await glossary_term_service.create_term(
                session,
                {"name": "b", "glossary": "crm", "parent": {"fullyQualifiedName": "crm.a"}},
            )
            await session.commit()

        async with _session(gov_engine) as session:
            with pytest.raises(EntityConflictError):
                await glossary_term_service.set_parent(session, term_a.id, term_b.fully_qualified_name)
            await session.rollback()

    async def test_csv_import_rollback_and_roundtrip(self, gov_engine):
        """CSV：坏行整体回滚零落库；好文件落库可导出往返"""
        _, _ = await _create_glossary_with_term(gov_engine, glossary_name="csvtest", term_name="seed")

        bad_csv = "name,parent,displayName,description,status\nx,crm.seed,,,Draft\ny,crm.ghost,,,,"
        async with _session(gov_engine) as session:
            with pytest.raises(CsvImportError):
                await glossary_csv_service.import_glossary(session, "csvtest", bad_csv)
            await session.rollback()

        async with _session(gov_engine) as session:
            rows = (await session.execute(text(
                "SELECT count(*) FROM ontology.glossary_term_entity WHERE tenant_id = :t AND fully_qualified_name LIKE 'csvtest.%'"
            ), {"t": TENANT_A})).scalar_one()
            assert rows == 1  # 仅先前 seed，导入零落库

        good_csv = (
            "name,parent,displayName,description,status\n"
            "order,,订单,订单主数据,Draft\n"
            "refund,csvtest.order,退款,退款单,Draft\n"
        )
        async with _session(gov_engine) as session:
            report = await glossary_csv_service.import_glossary(session, "csvtest", good_csv)
            await session.commit()
            assert report["created"] == 2

        async with _session(gov_engine) as session:
            csv_text = await glossary_csv_service.export_glossary(session, "csvtest")
            # 根术语 parent 列 = 术语表 FQN；子术语 = 父术语 FQN
            assert "order,csvtest," in csv_text
            assert "refund,csvtest.order," in csv_text
            assert "seed,csvtest," in csv_text

    async def test_cross_tenant_tag_reference_rejected(self, gov_engine):
        """跨租户标签引用：B 租户实体挂 A 租户标签 FQN 必须 4xx"""
        async with _session(gov_engine) as session:
            from ontology.entities import CLASSIFICATION_SPEC
            from framework.entity.repository import EntityRepository

            await EntityRepository(CLASSIFICATION_SPEC).create(
                session, name="PII", payload={"mutuallyExclusive": False}
            )
            await session.commit()
        async with _session(gov_engine) as session:
            await tag_service.create_tag(session, {"name": "Sensitive", "classification": "PII"})
            await session.commit()

        TenantContext.set_tenant_id(TENANT_B)
        _, term_b = await _create_glossary_with_term(gov_engine, glossary_name="crm")

        async with _session(gov_engine) as session:
            with pytest.raises(EntityNotFoundError):
                await tag_application_service.apply_tag(
                    session, "glossaryTerms", term_b.fully_qualified_name, "PII.Sensitive"
                )
            await session.rollback()

    async def test_term_status_flow_with_versions(self, gov_engine):
        """术语状态流转与版本链（真库约束下的完整闭环）"""
        _, term = await _create_glossary_with_term(gov_engine)

        async with _session(gov_engine) as session:
            approved = await glossary_term_service.change_status(session, term.id, "Approved")
            await session.commit()
            assert approved.payload["status"] == "Approved"
            assert float(approved.version) == 0.2

        async with _session(gov_engine) as session:
            deprecated = await glossary_term_service.change_status(session, term.id, "Deprecated")
            await session.commit()
            assert deprecated.payload["status"] == "Deprecated"

        async with _session(gov_engine) as session:
            from ontology.entities import GLOSSARY_TERM_SPEC
            from framework.entity.repository import EntityRepository

            versions = await EntityRepository(GLOSSARY_TERM_SPEC).list_versions(session, term.id)
            assert [float(v.version) for v in versions] == [0.1, 0.2, 0.3]
