"""规则推理集成测试（真库，C13 add-ontology-rule-inference）

覆盖：嵌套标签子树展开 / 实体继承标签（含分类级 FQN skipped 语义）/
术语闭包（parent 段链 + hypernymOf 有向边链 + 环免疫）/ 血缘闭包委托 /
search under（子树命中 + 空子树恒假 + must_not 包络）/ 双租户隔离。
itest 租户用后零残留（含 entity_relation 边表与版本表）。
"""

import pytest
import pytest_asyncio
from sqlalchemy import text

from framework.database.events.tenant import register_tenant_events
from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import (
    CLASSIFICATION_SPEC,
    GLOSSARY_SPEC,
    GLOSSARY_TERM_SPEC,
    TAG_SPEC,
)
from ontology.services.asset.asset_service import asset_service
from ontology.services.classification.classification_service import tag_service
from framework.entity.repository import EntityRepository
from ontology.services.glossary.glossary_service import glossary_term_service
from ontology.services.lineage.lineage_service import lineage_service
from ontology.services.rule.rule_inference_service import rule_inference_service
from ontology.services.search.search_service import search_service
from metadata_ingestion.services.service.service_service import service_service
from ontology.services.classification.tag_application_service import tag_application_service
from ontology.services.glossary.term_relation_service import term_relation_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-rule-a"
TENANT_B = "itest-rule-b"

_SQL_TABLES = (
    "entity_relation",
    "entity_embedding",
    "tag_entity_version",
    "tag_entity",
    "classification_entity_version",
    "classification_entity",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)


@pytest_asyncio.fixture()
async def rule_engine(postgres_engine):
    register_tenant_auto_filter()
    # 生产由 engine_pool 注册；测试引擎直建需补注册 before_insert 租户自动填充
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


async def _seed_nested_tags(engine) -> None:
    """分类 DS + 一级标签 DS.High（API 通道）+ 嵌套标签 DS.High.Income（CSV 同构通道）"""
    classification_repo = EntityRepository(CLASSIFICATION_SPEC)
    tag_repo = EntityRepository(TAG_SPEC)
    async with _session(engine) as session:
        classification = await classification_repo.create(
            session, name="DS", payload={"displayName": "数据敏感度"}
        )
        await session.commit()
    async with _session(engine) as session:
        await tag_service.create_tag(
            session, {"name": "High", "classification": "DS"}
        )
        await session.commit()
    async with _session(engine) as session:
        await tag_repo.create(
            session,
            name="Income",
            fully_qualified_name="DS.High.Income",
            payload={
                "parent": {"fullyQualifiedName": "DS.High", "type": "tag"},
                "classification": {
                    "id": classification.id,
                    "type": "classification",
                    "fullyQualifiedName": "DS",
                },
            },
        )
        await session.commit()


async def _seed_table(engine, name: str) -> str:
    """建表链（幂等：链路复用，仅表名要求唯一——同测试多次调用场景）"""
    from metadata_ingestion.entities import SERVICE_SPECS

    service_repo = EntityRepository(SERVICE_SPECS["databaseService"])
    async with _session(engine) as session:
        if await service_repo.get_by_fqn(session, "pg-rule") is None:
            await service_service.create_service(
                "databaseService", session, {"name": "pg-rule", "serviceType": "Postgres"}
            )
            await session.commit()
    async with _session(engine) as session:
        from ontology.entities import ASSET_SPECS

        database_repo = EntityRepository(ASSET_SPECS["database"])
        database = await database_repo.get_by_fqn(session, "pg-rule.crm")
        if database is None:
            database = await asset_service.create_asset(
                "database", session, {"name": "crm", "parent": "pg-rule"}
            )
            await session.commit()
    async with _session(engine) as session:
        from ontology.entities import ASSET_SPECS

        schema_repo = EntityRepository(ASSET_SPECS["databaseSchema"])
        schema = await schema_repo.get_by_fqn(session, "pg-rule.crm.public")
        if schema is None:
            schema = await asset_service.create_asset(
                "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
            )
            await session.commit()
    async with _session(engine) as session:
        table = await asset_service.create_asset(
            "table",
            session,
            {"name": name, "parent": schema.fully_qualified_name, "columns": [{"name": "id"}]},
        )
        await session.commit()
        return table.fully_qualified_name


async def _seed_terms(engine) -> dict[str, str]:
    """术语链：G.BaseSalary(parent=G.Compensation) + G.HRConcept -hypernymOf-> G.Compensation"""
    glossary_repo = EntityRepository(GLOSSARY_SPEC)
    async with _session(engine) as session:
        glossary = await glossary_repo.create(session, name="rule-glossary", payload={})
        await session.commit()
    async with _session(engine) as session:
        compensation = await glossary_term_service.create_term(
            session, {"name": "Compensation", "glossary": glossary.fully_qualified_name}
        )
        await session.commit()
    async with _session(engine) as session:
        base_salary = await glossary_term_service.create_term(
            session,
            {
                "name": "BaseSalary",
                "glossary": glossary.fully_qualified_name,
                "parent": {"fullyQualifiedName": compensation.fully_qualified_name},
            },
        )
        await session.commit()
    async with _session(engine) as session:
        hr_concept = await glossary_term_service.create_term(
            session, {"name": "HRConcept", "glossary": glossary.fully_qualified_name}
        )
        await session.commit()
    async with _session(engine) as session:
        # 方向约定：edge(from=HRConcept, to=Compensation, hypernymOf) —— HRConcept 是 Compensation 的上位
        await term_relation_service.add_relation(
            session, hr_concept.id, compensation.id, "hypernymOf"
        )
        await session.commit()
    return {
        "base": base_salary.fully_qualified_name,
        "compensation": compensation.fully_qualified_name,
        "hr": hr_concept.fully_qualified_name,
        "base_id": base_salary.id,
        "compensation_id": compensation.id,
        "hr_id": hr_concept.id,
    }


@pytest.mark.integration
@pytest.mark.asyncio
class TestTagRules:
    async def test_subtree_expansion_nested_tags(self, rule_engine):
        await _seed_nested_tags(rule_engine)
        async with _session(rule_engine) as session:
            body = await rule_inference_service.apply(
                session, "tag-subtree-expansion", {"tagFqn": "DS.High"}
            )
        tags = body["result"]["tags"]
        assert [tag["tagFqn"] for tag in tags] == ["DS.High", "DS.High.Income"]
        assert [tag["level"] for tag in tags] == [0, 1]

    async def test_inheritance_skips_classification_level(self, rule_engine):
        await _seed_nested_tags(rule_engine)
        table_fqn = await _seed_table(rule_engine, "orders")
        async with _session(rule_engine) as session:
            await tag_application_service.apply_tag(session, "tables", table_fqn, "DS.High.Income")
            await session.commit()
        async with _session(rule_engine) as session:
            body = await rule_inference_service.apply(
                session, "tag-inheritance", {"entityType": "table", "fqn": table_fqn}
            )
        result = body["result"]
        assert [tag["tagFqn"] for tag in result["direct"]] == ["DS.High.Income"]
        assert [tag["tagFqn"] for tag in result["inferred"]] == ["DS.High"]
        # 分类级 FQN（DS）不在 tag_entity，记 skipped 不推断
        assert result["skipped"] == ["DS"]


@pytest.mark.integration
@pytest.mark.asyncio
class TestTermClosure:
    async def test_ancestors_merge_parent_chain_and_relation_chain(self, rule_engine):
        fqns = await _seed_terms(rule_engine)
        async with _session(rule_engine) as session:
            body = await rule_inference_service.apply(
                session,
                "term-hierarchy-closure",
                {"termFqn": fqns["base"], "direction": "ancestors"},
            )
        ancestors = {item["termFqn"]: item["via"] for item in body["result"]["ancestors"]}
        assert ancestors[fqns["compensation"]] == "parent-chain"
        assert ancestors[fqns["hr"]] == "relation-chain"
        assert body["result"]["truncated"] is False

    async def test_cycle_immune(self, rule_engine):
        fqns = await _seed_terms(rule_engine)
        async with _session(rule_engine) as session:
            # 反向再建一条 hypernymOf：Compensation -hypernymOf-> HRConcept，
            # 与既有 HRConcept→Compensation 边形成 2 环；从 Compensation 起走必经环
            await term_relation_service.add_relation(
                session, fqns["compensation_id"], fqns["hr_id"], "hypernymOf"
            )
            await session.commit()
        async with _session(rule_engine) as session:
            body = await rule_inference_service.apply(
                session,
                "term-hierarchy-closure",
                {"termFqn": fqns["compensation"], "direction": "ancestors"},
            )
        # 环存在时正常终止（深度截断 + MIN(depth) 去重），不抛异常、不重复、不含自身
        ancestor_list = [item["termFqn"] for item in body["result"]["ancestors"]]
        assert ancestor_list == [fqns["hr"]]
        assert len(ancestor_list) == len(set(ancestor_list))


@pytest.mark.integration
@pytest.mark.asyncio
class TestLineageClosure:
    async def test_downstream_closure_delegates_to_lineage(self, rule_engine):
        source_fqn = await _seed_table(rule_engine, "orders")
        target_fqn = await _seed_table(rule_engine, "orders_agg")
        async with _session(rule_engine) as session:
            await lineage_service.add_edge(
                session,
                from_collection="tables",
                from_ref=source_fqn,
                to_collection="tables",
                to_ref=target_fqn,
            )
            await session.commit()
        async with _session(rule_engine) as session:
            body = await rule_inference_service.apply(
                session,
                "lineage-impact-closure",
                {"collection": "tables", "ref": source_fqn, "direction": "downstream", "depth": 3},
            )
        nodes = {node["fqn"]: node["depth"] for node in body["result"]["nodes"]}
        assert nodes[source_fqn] == 0
        assert nodes[target_fqn] == 1
        assert body["result"]["edgeCount"] == 1


@pytest.mark.integration
@pytest.mark.asyncio
class TestSearchUnder:
    async def test_under_hits_nested_tag_assets(self, rule_engine):
        await _seed_nested_tags(rule_engine)
        table_fqn = await _seed_table(rule_engine, "orders")
        async with _session(rule_engine) as session:
            await tag_application_service.apply_tag(session, "tables", table_fqn, "DS.High.Income")
            await session.commit()
        async with _session(rule_engine) as session:
            result = await search_service.search(
                session,
                "orders",
                {"must": [{"field": "tag", "operator": "under", "value": "DS.High"}]},
                limit=10,
            )
        assert [hit["fullyQualifiedName"] for hit in result["data"]] == [table_fqn]

    async def test_under_empty_subtree_matches_nothing(self, rule_engine):
        await _seed_nested_tags(rule_engine)
        await _seed_table(rule_engine, "orders")
        async with _session(rule_engine) as session:
            result = await search_service.search(
                session,
                "orders",
                {"must": [{"field": "tag", "operator": "under", "value": "DS.Missing"}]},
                limit=10,
            )
        assert result["data"] == []

    async def test_must_not_envelope_excludes_subtree(self, rule_engine):
        await _seed_nested_tags(rule_engine)
        table_fqn = await _seed_table(rule_engine, "orders")
        async with _session(rule_engine) as session:
            await tag_application_service.apply_tag(session, "tables", table_fqn, "DS.High.Income")
            await session.commit()
        async with _session(rule_engine) as session:
            result = await search_service.search(
                session,
                "orders",
                {"must_not": [{"field": "tag", "operator": "under", "value": "DS.High"}]},
                limit=10,
            )
        # NOT(AND(under DS.High))：唯一命中被整组排除
        assert result["data"] == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestTenantIsolation:
    async def test_tenant_b_cannot_see_tenant_a_tags(self, rule_engine):
        await _seed_nested_tags(rule_engine)
        TenantContext.set_tenant_id(TENANT_B)
        try:
            async with _session(rule_engine) as session:
                with pytest.raises(EntityNotFoundError):
                    await rule_inference_service.apply(
                        session, "tag-subtree-expansion", {"tagFqn": "DS.High"}
                    )
        finally:
            TenantContext.set_tenant_id(TENANT_A)
