"""C14 OM 对等补齐 · 治理域真库集成测试（关系类型注册表 + 本体包）

- 注册表：惰性物化种子 5 行、自定义类型 CRUD（409/400 保护）、
  relationType 校验改注册表（未注册 400/自定义 worksIn 建边成功）、租户隔离；
- 本体包：install 单事务三件套（glossary/terms/relations）+ 统计、
  同名 409 零写入、未知包 404、upload dryRun 行级校验不落库、
  正式导入产物可检索、租户隔离独立安装；
- 权限码 403 门禁形态经路由依赖闭包内省在 unit 侧断言（house 模式）；
- itest 租户用后零残留。
"""

import pytest
import pytest_asyncio
from sqlalchemy import text

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import (
    EntityConflictError,
    EntityNotFoundError,
    EntityValidationError,
)
from ontology.entities import GLOSSARY_SPEC, GLOSSARY_TERM_SPEC
from ontology.models.glossary import SYSTEM_RELATION_TYPE_CODES
from framework.entity.repository import EntityRepository
from ontology.services.glossary.glossary_service import glossary_term_service
from ontology.services.glossary.glossary_pack_service import glossary_pack_service
from ontology.services.glossary.term_relation_service import term_relation_service
from ontology.services.glossary.term_relation_type_service import term_relation_type_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-parity-a"
TENANT_B = "itest-parity-b"

_SQL_TABLES = (
    "om_task_automation_rule",
    "om_term_relation_type",
    "entity_relation",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
)


@pytest_asyncio.fixture()
async def parity_engine(postgres_engine):
    register_tenant_auto_filter()
    register_tenant_events()
    for tenant in (TENANT_A, TENANT_B):
        await _cleanup(postgres_engine, tenant)
    yield postgres_engine
    for tenant in (TENANT_A, TENANT_B):
        await _cleanup(postgres_engine, tenant)


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT_A)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    class _Stub:
        async def publish(self, *args, **kwargs):
            return None

    monkeypatch.setattr(er, "event_publisher", _Stub())


def _session(engine):
    from sqlalchemy.ext.asyncio import AsyncSession

    return AsyncSession(engine, expire_on_commit=False)


async def _cleanup(engine, tenant: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(engine) as session:
        for table in _SQL_TABLES:
            await session.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{tenant}'")
            )
        await session.commit()


async def _seed_glossary_with_terms(session) -> tuple[str, str]:
    """建术语表 + 两术语，返回 (termA_id, termB_id)"""
    repository = EntityRepository(GLOSSARY_SPEC)
    await repository.create(
        session, name="parity-glossary", payload={"displayName": "Parity"}
    )
    term_a = await glossary_term_service.create_term(
        session, {"name": "termA", "glossary": "parity-glossary"}
    )
    term_b = await glossary_term_service.create_term(
        session, {"name": "termB", "glossary": "parity-glossary"}
    )
    return term_a.id, term_b.id


@pytest.mark.integration
@pytest.mark.asyncio
class TestRelationTypeRegistryIntegration:
    async def test_list_materializes_seed_five_for_new_tenant(self, parity_engine):
        async with _session(parity_engine) as session:
            items = await term_relation_type_service.list_types(session)
            codes = {item["code"] for item in items}
            assert codes == set(SYSTEM_RELATION_TYPE_CODES)
            assert all(item["provider"] == "system" for item in items)
            assert all(item["systemDefined"] for item in items)
            await session.commit()

    async def test_custom_type_lifecycle(self, parity_engine):
        async with _session(parity_engine) as session:
            await term_relation_type_service.list_types(session)  # 物化种子
            row = await term_relation_type_service.create_type(
                session, code="worksIn", display_name="Works In"
            )
            assert row.provider == "user"
            with pytest.raises(EntityConflictError):
                await term_relation_type_service.create_type(
                    session, code="worksIn", display_name="dup"
                )
            with pytest.raises(EntityConflictError):
                await term_relation_type_service.create_type(
                    session, code="relatedTo", display_name="覆盖系统类型"
                )
            await session.commit()

        async with _session(parity_engine) as session:
            with pytest.raises(EntityValidationError):
                await term_relation_type_service.delete_type(session, "hypernymOf")
            await session.commit()

    async def test_registry_driven_relation_and_delete_protection(self, parity_engine):
        async with _session(parity_engine) as session:
            term_a_id, term_b_id = await _seed_glossary_with_terms(session)
            await term_relation_type_service.create_type(
                session, code="worksIn", display_name="Works In"
            )
            # 未注册类型 400 语义（InvalidRelationError）
            from ontology.services.glossary.term_relation_service import InvalidRelationError

            with pytest.raises(InvalidRelationError):
                await term_relation_service.add_relation(
                    session, term_a_id, term_b_id, "notRegistered"
                )
            edge = await term_relation_service.add_relation(
                session, term_a_id, term_b_id, "worksIn"
            )
            assert edge.edge_json["relationType"] == "worksIn"
            # 双向查询携带自定义类型
            relations = await term_relation_service.list_relations(session, term_a_id)
            assert relations == [{"termId": term_b_id, "relationType": "worksIn"}]
            # 被使用删除 → 409
            with pytest.raises(EntityConflictError):
                await term_relation_type_service.delete_type(session, "worksIn")
            # 解绑后删除成功
            await term_relation_service.remove_relation(session, term_a_id, term_b_id)
            await term_relation_type_service.delete_type(session, "worksIn")
            await session.commit()

    async def test_tenant_isolation(self, parity_engine):
        async with _session(parity_engine) as session:
            await term_relation_type_service.create_type(
                session, code="worksIn", display_name="Works In"
            )
            await session.commit()

        TenantContext.set_tenant_id(TENANT_B)
        try:
            async with _session(parity_engine) as session:
                assert await term_relation_type_service.is_registered(session, "worksIn") is False
                assert await term_relation_type_service.is_registered(session, "relatedTo") is True
        finally:
            TenantContext.set_tenant_id(TENANT_A)


@pytest.mark.integration
@pytest.mark.asyncio
class TestGlossaryPackIntegration:
    @pytest.fixture(autouse=True)
    def _mute_pack_side_effects(self, monkeypatch):
        """hr-open 声明键副作用（HR人力资源类打标/表资产挂载）依赖 hr 治理资产，
        parity 环境不建——由专项用例 test_hropen_install_integration 真库覆盖"""
        from unittest.mock import AsyncMock

        monkeypatch.setattr(glossary_pack_service, "_apply_table_links", AsyncMock())
        monkeypatch.setattr(glossary_pack_service, "_apply_classification", AsyncMock())

    async def test_install_hr_open_creates_glossary_terms_relations(self, parity_engine):
        async with _session(parity_engine) as session:
            result = await glossary_pack_service.install(session, "hr-open")
            assert result["glossary"] == "hr-open"
            assert result["termsCreated"] == 24
            assert result["relationsCreated"] == 4  # 2026-11-04 定稿：4 条族内 relatedTo
            await session.commit()

        async with _session(parity_engine) as session:
            # 产物可检索且行为与手工创建一致（FQN 层级随 parent 链拼派）
            repository = EntityRepository(GLOSSARY_TERM_SPEC)
            change_term = await repository.get_by_fqn(session, "hr-open.HR.Workforce.EmployeeChange")
            assert change_term is not None
            await session.commit()

    async def test_install_conflict_409_zero_partial_writes(self, parity_engine):
        async with _session(parity_engine) as session:
            await glossary_pack_service.install(session, "hr-open")
            await session.commit()

        async with _session(parity_engine) as session:
            with pytest.raises(EntityConflictError):
                await glossary_pack_service.install(session, "hr-open")
            # 目标名冲突时零写入：不产生第二份术语
            from sqlalchemy import func, select

            from ontology.models.glossary import GlossaryTermEntity

            count = await session.scalar(
                select(func.count(GlossaryTermEntity.id)).where(
                    GlossaryTermEntity.fully_qualified_name.like("hr-open%")
                )
            )
            assert count == 24
            await session.commit()

    async def test_install_unknown_pack_404(self, parity_engine):
        async with _session(parity_engine) as session:
            with pytest.raises(EntityNotFoundError):
                await glossary_pack_service.install(session, "no-such-pack")

    @pytest.mark.parametrize(
        "pack_name,term_count,relations_count,fqn_sample",
        [
            ("hr-open", 24, 4, "hr-open.HR.Workforce.EmployeeChange"),
            ("fibo", 8, 0, "fibo.FinancialConcept.FinancialInstrument"),
            ("fhir", 12, 0, "fhir.Resource.DomainResource"),
            ("gs1", 8, 0, "gs1.Organization.Brand"),
            ("epcis", 10, 0, "epcis.Event.ObjectEvent"),
            ("isa-95", 9, 0, "isa-95.Enterprise.Site.Area.WorkCenter.WorkUnit"),
        ],
    )
    async def test_install_trunk_migrated_pack(
        self, parity_engine, pack_name, term_count, relations_count, fqn_sample
    ):
        """内置六包（hr-open 平台对齐 + 其余五包 trunk 迁移）：安装计数与层级 FQN 真库可检索"""
        async with _session(parity_engine) as session:
            result = await glossary_pack_service.install(session, pack_name)
            assert result["glossary"] == pack_name
            assert result["termsCreated"] == term_count
            assert result["relationsCreated"] == relations_count
            await session.commit()

        async with _session(parity_engine) as session:
            # FQN 由服务端按 parent 链拼派——深层 FQN 可检索即层级落库正确
            repository = EntityRepository(GLOSSARY_TERM_SPEC)
            term = await repository.get_by_fqn(session, fqn_sample)
            assert term is not None
            root_fqn = f"{pack_name}.{fqn_sample.split('.')[1]}"
            root = await repository.get_by_fqn(session, root_fqn)
            assert root is not None
            await session.commit()

    async def test_install_custom_target_name(self, parity_engine):
        async with _session(parity_engine) as session:
            result = await glossary_pack_service.install(
                session, "hr-open", target_glossary="hr-open-copy"
            )
            assert result["glossary"] == "hr-open-copy"
            await session.commit()

    async def test_upload_dry_run_row_errors_no_writes(self, parity_engine):
        pack = {
            "name": "custom-pack",
            "displayName": "Custom",
            "description": "上传包",
            "terms": [
                {"name": "X", "displayName": "X"},
                {"name": "Y", "displayName": "Y", "parent": "Ghost"},
            ],
        }
        async with _session(parity_engine) as session:
            with pytest.raises(EntityValidationError, match="Ghost"):
                await glossary_pack_service.upload(session, pack, dry_run=True)
            await session.commit()

        async with _session(parity_engine) as session:
            from sqlalchemy import func, select

            from ontology.models.glossary import GlossaryEntity

            count = await session.scalar(
                select(func.count(GlossaryEntity.id)).where(
                    GlossaryEntity.name == "custom-pack"
                )
            )
            assert count == 0

    async def test_upload_dry_run_valid_returns_counts(self, parity_engine):
        pack = {
            "name": "custom-pack",
            "displayName": "Custom",
            "description": "上传包",
            "terms": [
                {"name": "X", "displayName": "X"},
                {
                    "name": "Y",
                    "displayName": "Y",
                    "parent": "X",
                    "relations": [{"to": "X", "relationType": "relatedTo"}],
                },
            ],
        }
        async with _session(parity_engine) as session:
            result = await glossary_pack_service.upload(session, pack, dry_run=True)
            assert result["valid"] is True
            assert result["termCount"] == 2
            assert result["relationCount"] == 1
            await session.commit()

    async def test_upload_import_atomic_and_searchable(self, parity_engine):
        pack = {
            "name": "custom-pack",
            "displayName": "Custom",
            "description": "上传包",
            "terms": [
                {"name": "X", "displayName": "X"},
                {
                    "name": "Y",
                    "displayName": "Y",
                    "parent": "X",
                    "relations": [{"to": "X", "relationType": "relatedTo"}],
                },
            ],
        }
        async with _session(parity_engine) as session:
            result = await glossary_pack_service.upload(session, pack, dry_run=False)
            assert result == {
                "glossary": "custom-pack",
                "termsCreated": 2,
                "relationsCreated": 1,
            }
            await session.commit()

        async with _session(parity_engine) as session:
            repository = EntityRepository(GLOSSARY_TERM_SPEC)
            term_y = await repository.get_by_fqn(session, "custom-pack.X.Y")
            assert term_y is not None
            await session.commit()

    async def test_tenant_b_independent_install(self, parity_engine):
        async with _session(parity_engine) as session:
            await glossary_pack_service.install(session, "hr-open")
            await session.commit()

        TenantContext.set_tenant_id(TENANT_B)
        try:
            async with _session(parity_engine) as session:
                # 租户 B 独立安装同名包不冲突
                result = await glossary_pack_service.install(session, "hr-open")
                assert result["termsCreated"] == 24
                await session.commit()
        finally:
            TenantContext.set_tenant_id(TENANT_A)
