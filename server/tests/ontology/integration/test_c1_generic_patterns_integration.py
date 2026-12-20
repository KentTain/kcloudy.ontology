"""C1 通用模式集成测试（真库，tasks.md 5.1）

覆盖：csv 扩面导出再导入还原（术语子树/分类树/服务扁平脱敏）、
createMany/byIds 真库原子性、反馈闭环流转（pending→终态不可回退）、
deleteStale 级联清理（版本链+关系边，清单内不动）。
itest 专用租户（itest-c1-a）用后清理。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import (
    ASSET_SPECS,
    CLASSIFICATION_SPEC,
    GLOSSARY_SPEC,
    GLOSSARY_TERM_SPEC,
    METRIC_SPEC,
    TAG_SPEC,
)
from metadata_ingestion.entities import SERVICE_SPECS
from ontology.models.entity_relation import EntityRelationEdge
from framework.entity import repository as entity_repository_module
from ontology.services.classification.classification_service import tag_service
from ontology.services.entity.csv_service import entity_csv_service
from ontology.services.metric.custom_unit_service import custom_unit_service
from ontology.services.entity.entity_hard_delete_service import delete_stale_entities
from framework.entity.repository import EntityRepository
from ontology.services.glossary.glossary_service import glossary_term_service
from metadata_ingestion.services.service.service_service import service_service
from ontology.services.classification.tag_feedback_service import (
    FeedbackStateError,
    tag_feedback_service,
)

TENANT = "itest-c1-a"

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
    "om_custom_unit",
    "service_entity_version",
    "service_entity",
    "api_collection_entity_version",
    "api_collection_entity",
    "entity_relation",
)


@pytest_asyncio.fixture()
async def c1_engine(postgres_engine):
    register_tenant_auto_filter()
    # 生产由 engine_pool 注册；测试引擎直建需补注册 before_insert 租户自动填充
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

    async def _cleanup():
        async with postgres_engine.begin() as conn:
            for table in _CLEANUP_TABLES:
                await conn.execute(
                    text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT}'")
                )

    await _cleanup()
    yield postgres_engine
    await _cleanup()


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()


@pytest.fixture(autouse=True)
def no_event_publish(monkeypatch):
    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(entity_repository_module, "event_publisher", stub)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


def _rows(csv_text: str) -> list[str]:
    return [line for line in csv_text.strip().splitlines()]


@pytest.mark.integration
@pytest.mark.asyncio
class TestCsvExtensionRoundtrip:
    async def test_term_tree_export_import_restores_state(self, c1_engine):
        async with _session(c1_engine) as session:
            await EntityRepository(GLOSSARY_SPEC).create(
                session, name="crm", payload={"displayName": "crm"}
            )
            await glossary_term_service.create_many(
                session,
                [
                    {"name": "customer", "glossary": "crm"},
                    {"name": "vip", "glossary": "crm", "parent": {"fullyQualifiedName": "crm.customer"}},
                ],
            )
            await session.commit()

        async with _session(c1_engine) as session:
            exported = await entity_csv_service.export(
                session, GLOSSARY_TERM_SPEC, "crm.customer"
            )
        lines = _rows(exported)
        assert lines[0] == "name,parent,displayName,description,status"
        assert lines[1] == "customer,,,,Draft"
        assert lines[2] == "vip,crm.customer,,,Draft"

        # 篡改后用导出文件还原（根行回写跳过，子行 upsert 更新）
        async with _session(c1_engine) as session:
            vip = await EntityRepository(GLOSSARY_TERM_SPEC).get_by_fqn(
                session, "crm.customer.vip"
            )
            await EntityRepository(GLOSSARY_TERM_SPEC).update_entity(
                session, vip.id, payload={**vip.payload, "displayName": "被篡改"}
            )
            await session.commit()

        async with _session(c1_engine) as session:
            result = await entity_csv_service.import_csv(
                session, GLOSSARY_TERM_SPEC, "crm.customer", exported, dry_run=False
            )
            assert result == {"dryRun": False, "created": 0, "updated": 1, "errors": []}
            await session.commit()

        async with _session(c1_engine) as session:
            vip = await EntityRepository(GLOSSARY_TERM_SPEC).get_by_fqn(
                session, "crm.customer.vip"
            )
            assert (vip.payload or {}).get("displayName") in ("", None)

    async def test_classification_tree_export_import_restores_tag(self, c1_engine):
        tag_repository = EntityRepository(TAG_SPEC)
        async with _session(c1_engine) as session:
            await EntityRepository(CLASSIFICATION_SPEC).create(
                session,
                name="PII",
                payload={"displayName": "PII", "mutuallyExclusive": True},
            )
            await tag_service.create_tag(
                session, {"name": "Email", "classification": "PII"}
            )
            await tag_repository.create(
                session,
                name="Work",
                payload={"parent": {"fullyQualifiedName": "PII.Email"}},
                fully_qualified_name="PII.Email.Work",
            )
            await session.commit()

        async with _session(c1_engine) as session:
            exported = await entity_csv_service.export(
                session, CLASSIFICATION_SPEC, "PII"
            )
        lines = _rows(exported)
        assert lines[0] == "name,parent,displayName,description,mutuallyExclusive"
        assert lines[1] == "PII,,PII,,True"
        assert lines[2] == "Email,PII,,,"
        assert lines[3] == "Work,PII.Email,,,"

        # 硬删嵌套标签后回灌导出文件：缺失重建、存量更新、根行跳过
        async with _session(c1_engine) as session:
            work = await tag_repository.get_by_fqn(session, "PII.Email.Work")
            await session.execute(
                text(f"DELETE FROM ontology.tag_entity_version WHERE entity_id = '{work.id}'")
            )
            await session.execute(
                text(f"DELETE FROM ontology.tag_entity WHERE id = '{work.id}'")
            )
            await session.commit()

        async with _session(c1_engine) as session:
            result = await entity_csv_service.import_csv(
                session, CLASSIFICATION_SPEC, "PII", exported, dry_run=False
            )
            assert result == {"dryRun": False, "created": 1, "updated": 1, "errors": []}
            await session.commit()

        async with _session(c1_engine) as session:
            work = await tag_repository.get_by_fqn(session, "PII.Email.Work")
            assert work is not None
            assert (work.payload or {}).get("parent") == {
                "fullyQualifiedName": "PII.Email"
            }

    async def test_service_flat_export_import_masks_connection(self, c1_engine):
        async with _session(c1_engine) as session:
            await service_service.create_service(
                "databaseService",
                session,
                {
                    "name": "pg",
                    "serviceType": "Postgres",
                    "connection": {
                        "config": {"hostPort": "db:5432", "password": "s3cret"}
                    },
                },
            )
            await session.commit()

        async with _session(c1_engine) as session:
            exported = await entity_csv_service.export(
                session, SERVICE_SPECS["databaseService"], "pg"
            )
        lines = _rows(exported)
        assert lines[0] == "name,parent,displayName,description,serviceType,owner,tags"
        assert lines[1].split(",")[4] == "Postgres"
        assert "s3cret" not in exported

        async with _session(c1_engine) as session:
            result = await entity_csv_service.import_csv(
                session, SERVICE_SPECS["databaseService"], "pg", exported, dry_run=False
            )
            # 根行回写：按根 FQN 更新而非创建
            assert result == {"dryRun": False, "created": 0, "updated": 1, "errors": []}
            await session.commit()


@pytest.mark.integration
@pytest.mark.asyncio
class TestGlossaryBulkRealDb:
    async def test_create_many_persists_and_by_ids_preserves_order(self, c1_engine):
        async with _session(c1_engine) as session:
            await EntityRepository(GLOSSARY_SPEC).create(
                session, name="crm", payload={"displayName": "crm"}
            )
            created = await glossary_term_service.create_many(
                session,
                [{"name": "customer", "glossary": "crm"}, {"name": "vip", "glossary": "crm"}],
            )
            await session.commit()

        async with _session(c1_engine) as session:
            found = await glossary_term_service.get_by_ids(
                session,
                [created[1].id, "ghost-id", created[0].id],
            )
            assert [entity.id for entity in found] == [created[1].id, created[0].id]

    async def test_create_many_mid_failure_rolls_back_everything(self, c1_engine):
        async with _session(c1_engine) as session:
            await EntityRepository(GLOSSARY_SPEC).create(
                session, name="crm2", payload={"displayName": "crm2"}
            )
            await session.commit()

        async with _session(c1_engine) as session:
            with pytest.raises(EntityNotFoundError, match="crm2.ghost"):
                await glossary_term_service.create_many(
                    session,
                    [
                        {"name": "ok1", "glossary": "crm2"},
                        {
                            "name": "bad",
                            "glossary": "crm2",
                            "parent": {"fullyQualifiedName": "crm2.ghost"},
                        },
                    ],
                )
            # 未 commit，会话关闭即回滚

        async with _session(c1_engine) as session:
            assert await EntityRepository(GLOSSARY_TERM_SPEC).get_by_fqn(
                session, "crm2.ok1"
            ) is None


@pytest.mark.integration
@pytest.mark.asyncio
class TestFeedbackClosedLoop:
    async def test_submit_review_terminal_and_pending_list(self, c1_engine):
        async with _session(c1_engine) as session:
            await EntityRepository(CLASSIFICATION_SPEC).create(
                session, name="Sec", payload={"displayName": "Sec"}
            )
            await tag_service.create_tag(
                session, {"name": "Secret", "classification": "Sec"}
            )
            await session.commit()

        async with _session(c1_engine) as session:
            first = await tag_feedback_service.submit(
                session, "Sec.Secret", {"description": "应为 PII", "updatedBy": "alice"}
            )
            assert first["status"] == "pending"
            await session.commit()

        async with _session(c1_engine) as session:
            pending = await tag_feedback_service.pending_list(session)
            assert [item["id"] for item in pending] == [first["id"]]

        async with _session(c1_engine) as session:
            reviewed = await tag_feedback_service.review(
                session, first["id"], {"status": "accepted", "reviewedBy": "gov"}
            )
            assert reviewed["status"] == "accepted"
            assert reviewed["reviewedBy"] == "gov"
            await session.commit()

        async with _session(c1_engine) as session:
            assert await tag_feedback_service.pending_list(session) == []
            with pytest.raises(FeedbackStateError, match="终态"):
                await tag_feedback_service.review(
                    session, first["id"], {"status": "rejected", "reviewedBy": "gov"}
                )

        async with _session(c1_engine) as session:
            second = await tag_feedback_service.submit(
                session, "Sec.Secret", {"description": "补充", "updatedBy": "bob"}
            )
            await tag_feedback_service.review(
                session, second["id"], {"status": "rejected", "reviewedBy": "gov"}
            )
            await session.commit()

        async with _session(c1_engine) as session:
            records = await tag_feedback_service.list_by_tag(session, "Sec.Secret")
            assert sorted(item["status"] for item in records) == ["accepted", "rejected"]

    async def test_submit_unknown_tag_raises_and_persists_nothing(self, c1_engine):
        async with _session(c1_engine) as session:
            with pytest.raises(EntityNotFoundError, match="Ghost.Tag"):
                await tag_feedback_service.submit(
                    session, "Ghost.Tag", {"description": "x", "updatedBy": "alice"}
                )
        async with _session(c1_engine) as session:
            assert await tag_feedback_service.pending_list(session) == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestDeleteStaleCascade:
    async def test_stale_collection_soft_deleted_with_versions_and_edges(
        self, c1_engine
    ):
        spec = ASSET_SPECS["apiCollection"]
        repository = EntityRepository(spec)
        async with _session(c1_engine) as session:
            keep = await repository.create(
                session, name="ac1", payload={"displayName": "keep"}
            )
            stale = await repository.create(
                session, name="ac2", payload={"displayName": "stale"}
            )
            await repository.update_entity(
                session, stale.id, payload={"displayName": "stale-v2"}
            )
            session.add(
                EntityRelationEdge(
                    from_id=stale.id,
                    to_id=keep.id,
                    from_entity="apiCollection",
                    to_entity="apiCollection",
                    relation="assetOf",
                    edge_json={},
                    tenant_id=TENANT,
                )
            )
            await session.commit()
            keep_id, stale_id = keep.id, stale.id

        async with _session(c1_engine) as session:
            deleted = await delete_stale_entities(session, spec, ["ac1"])
            assert deleted == 1
            await session.commit()

        async with c1_engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        "SELECT id, deleted FROM ontology.api_collection_entity "
                        f"WHERE tenant_id = '{TENANT}' ORDER BY name"
                    )
                )
            ).all()
            assert rows == [(keep_id, False), (stale_id, True)]

            keep_versions = (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM ontology.api_collection_entity_version "
                        f"WHERE entity_id = '{keep_id}'"
                    )
                )
            ).scalar()
            stale_versions = (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM ontology.api_collection_entity_version "
                        f"WHERE entity_id = '{stale_id}'"
                    )
                )
            ).scalar()
            assert (keep_versions, stale_versions) == (1, 0)

            stale_edges = (
                await conn.execute(
                    text(
                        "SELECT count(*) FROM ontology.entity_relation "
                        f"WHERE from_id = '{stale_id}' OR to_id = '{stale_id}'"
                    )
                )
            ).scalar()
            assert stale_edges == 0


@pytest.mark.integration
@pytest.mark.asyncio
class TestCustomUnitsRealDb:
    async def test_unit_crud_and_metric_reference(self, c1_engine):
        async with _session(c1_engine) as session:
            unit = await custom_unit_service.create_unit(
                session, {"name": "pages", "displayName": "页面数"}
            )
            assert unit.tenant_id == TENANT
            await session.commit()

        async with _session(c1_engine) as session:
            found = await custom_unit_service.list_units(session)
            assert [u.name for u in found] == ["pages"]

        async with _session(c1_engine) as session:
            metric_repo = EntityRepository(METRIC_SPEC)
            metric = await metric_repo.create(
                session,
                name="pv",
                payload={
                    "displayName": "浏览量",
                    "unitOfMeasurement": {"type": "customUnit", "name": "pages"},
                },
            )
            await session.commit()
            assert (metric.payload or {})["unitOfMeasurement"] == {
                "type": "customUnit",
                "name": "pages",
            }

        async with _session(c1_engine) as session:
            with pytest.raises(EntityNotFoundError, match="ghost"):
                await custom_unit_service.require_unit(session, "ghost")
