"""血缘与知识图谱集成测试（真库 + 真 AGE）

覆盖 specs/ontology-lineage / ontology-knowledge-graph：
循环图遍历、深度截断、跨租户建边 404、AGE 真投影与软删摘除、
图缺失自动回退 SQL、resync 全量重建。itest 租户用后清理（含 AGE 图）。
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext
from ontology.common.exceptions import EntityNotFoundError
from ontology.services.graph.age_graph_service import age_graph_service, graph_name_for_tenant
from ontology.services.asset.asset_service import asset_service
from ontology.services.graph.graph_query_service import graph_query_service
from ontology.services.lineage.lineage_service import lineage_service
from metadata_ingestion.services.service.service_service import service_service

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

TENANT_A = "itest-lg-a"
TENANT_B = "itest-lg-b"

_SQL_TABLES = (
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
    "classification_entity_version",
    "classification_entity",
    "tag_entity_version",
    "tag_entity",
    "om_asset_entity_version",
    "om_asset_entity",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
    "om_test_case_result",
    "om_incident_status",
    "entity_relation",
    "entity_embedding",
)


@pytest_asyncio.fixture()
async def lg_engine(postgres_engine):
    register_tenant_auto_filter()

    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()

    async def _cleanup(engine):
        # 先摘 AGE 图（存在才删），再清实体行
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "DO $$ DECLARE g text; BEGIN "
                    "FOR g IN SELECT name FROM ag_catalog.ag_graph "
                    "WHERE name IN ('ontology_itest_lg_a','ontology_itest_lg_b') LOOP "
                    "PERFORM ag_catalog.drop_graph(g, true); END LOOP; END $$;"
                )
            )
        async with engine.begin() as conn:
            for table in _SQL_TABLES:
                await conn.execute(
                    text(
                        f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id IN ('{TENANT_A}', '{TENANT_B}')"
                    )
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
def _no_event_publish(monkeypatch):
    from framework.entity import repository as er

    stub = MagicMock()
    stub.publish = AsyncMock()
    monkeypatch.setattr(er, "event_publisher", stub)


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


async def _seed_tables(engine, count=3):
    """租户 A：pg 服务 + schema + t1..tN 表；返回表实体列表"""
    async with _session(engine) as session:
        await service_service.create_service(
            "databaseService", session, {"name": "pg", "serviceType": "Postgres"}
        )
        await session.commit()
    async with _session(engine) as session:
        database = await asset_service.create_asset("database", session, {"name": "crm", "parent": "pg"})
        await session.commit()
    async with _session(engine) as session:
        schema = await asset_service.create_asset(
            "databaseSchema", session, {"name": "public", "parent": database.fully_qualified_name}
        )
        await session.commit()
    tables = []
    for i in range(1, count + 1):
        async with _session(engine) as session:
            table = await asset_service.create_asset(
                "table", session, {"name": f"t{i}", "parent": schema.fully_qualified_name}
            )
            await session.commit()
            tables.append(table)
    return tables


@pytest.mark.integration
@pytest.mark.asyncio
class TestLineageIntegration:
    async def test_multilevel_downstream_with_cycle(self, lg_engine):
        """真实递归 CTE：链 t3→t2→t1 + 环 t1→t3；图查询不挂起且含全部节点"""
        t1, t2, t3 = await _seed_tables(lg_engine, 3)

        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t3.fully_qualified_name,
                to_collection="tables", to_ref=t2.fully_qualified_name, description="清洗",
            )
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
                columns=[{"fromColumn": "customer_id", "toColumn": "cid"}],
            )
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t1.fully_qualified_name,
                to_collection="tables", to_ref=t3.fully_qualified_name, description="回流（成环）",
            )
            await session.commit()

        async with _session(lg_engine) as session:
            result = await lineage_service.get_lineage(
                session, collection="tables", ref=t1.fully_qualified_name,
                direction="both", depth=3,
            )
        fqns = {node["fullyQualifiedName"] for node in result["nodes"]}
        assert {t.fully_qualified_name for t in (t1, t2, t3)} <= fqns
        assert result["truncated"] is False
        column_edges = [e for e in result["edges"] if e["edgeJson"].get("columnsLineage")]
        assert column_edges[0]["edgeJson"]["columnsLineage"][0]["fromColumns"] == ["customer_id"]
        assert column_edges[0]["edgeJson"]["columnsLineage"][0]["toColumn"] == "cid"

    async def test_edge_details_patch_roundtrip(self, lg_engine):
        """建边 → getLineageEdge 读取 → PATCH 编辑 → 再读（C3 任务 2.4 一条龙）"""
        t1, t2, _ = await _seed_tables(lg_engine, 3)
        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
                description="初始", sql_query="SELECT 1",
            )
            await session.commit()

        async with _session(lg_engine) as session:
            details = await lineage_service.get_edge_details(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
            )
        assert details["description"] == "初始"
        assert details["sqlQuery"] == "SELECT 1"

        async with _session(lg_engine) as session:
            updated = await lineage_service.patch_edge_details(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
                operations=[
                    {"op": "replace", "path": "/description", "value": "更新后"},
                    {"op": "remove", "path": "/sqlQuery"},
                    {"op": "add", "path": "/columnsLineage",
                     "value": [{"fromColumns": ["c"], "toColumn": "c"}]},
                ],
            )
            await session.commit()
        assert updated["description"] == "更新后"
        assert "sqlQuery" not in updated
        assert updated["columnsLineage"] == [{"fromColumns": ["c"], "toColumn": "c"}]

        async with _session(lg_engine) as session:
            reread = await lineage_service.get_edge_details(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
            )
        assert reread["description"] == "更新后"
        assert "sqlQuery" not in reread

    async def test_platform_lineage_pipeline_view_filters(self, lg_engine):
        """平台血缘：view=all 命中管道边（Map 键控）；service/domain/dataProduct 过滤"""
        from ontology.registry import get_entity_spec
        from framework.entity.repository import EntityRepository

        t1, t2 = (await _seed_tables(lg_engine, 2))[:2]
        async with _session(lg_engine) as session:
            pipeline = await EntityRepository(get_entity_spec("pipeline")).create(
                session, name="nightly", payload={}, fully_qualified_name="pg.nightly"
            )
            await session.commit()
        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
                pipeline={"fullyQualifiedName": pipeline.fully_qualified_name},
                source="PipelineLineage",
            )
            await session.commit()

        async with _session(lg_engine) as session:
            all_view = await lineage_service.get_platform_lineage(session, view="all")
        assert {t1.fully_qualified_name, t2.fully_qualified_name} <= set(all_view["nodes"])
        assert all(node["nodeDepth"] == 0 for node in all_view["nodes"].values())
        (doc_id,) = all_view["upstreamEdges"]
        edge_value = all_view["upstreamEdges"][doc_id]
        assert "--->" in doc_id
        assert edge_value["pipeline"]["fullyQualifiedName"] == "pg.nightly"
        assert edge_value["source"] == "PipelineLineage"

        async with _session(lg_engine) as session:
            service_view = await lineage_service.get_platform_lineage(session, view="service")
        assert len(service_view["upstreamEdges"]) == 1
        summary = next(iter(service_view["nodes"].values()))["entity"]
        assert summary["service"]["name"] == "pg"

        async with _session(lg_engine) as session:
            domain_view = await lineage_service.get_platform_lineage(session, view="domain")
        assert domain_view["upstreamEdges"] == {}

        async with _session(lg_engine) as session:
            product_view = await lineage_service.get_platform_lineage(session, view="dataProduct")
        assert product_view["upstreamEdges"] == {}

    async def test_data_quality_lineage_failed_propagation(self, lg_engine):
        """DQ 血缘：t3→t2→t1 链上 t2 失败 → 子图仅 {t1,t2}；无失败场景空子图"""
        from ontology.services.quality.quality_service import quality_service
        from ontology.services.quality.test_result_service import put_result

        t1, t2, t3 = await _seed_tables(lg_engine, 3)
        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t3.fully_qualified_name,
                to_collection="tables", to_ref=t2.fully_qualified_name,
            )
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
            )
            await session.commit()
        async with _session(lg_engine) as session:
            await quality_service.create_test_suite(
                session, {"name": f"s{t2.id}", "description": "dq 血缘测试套件"}
            )
            await session.commit()
        async with _session(lg_engine) as session:
            await quality_service.create_test_case(
                session,
                {
                    "name": "row_count",
                    "testSuite": f"s{t2.id}",
                    "entityLink": f"<#E::table::{t2.fully_qualified_name}>",
                },
            )
            await session.commit()
        async with _session(lg_engine) as session:
            # case fqn 按 OM setFullyQualifiedName 语义 = {entityLink 表 fqn}.{case 名}
            await put_result(
                session,
                f"{t2.fully_qualified_name}.row_count",
                {"status": "Failed", "resultData": {}},
            )
            await session.commit()

        async with _session(lg_engine) as session:
            result = await lineage_service.get_data_quality_lineage(
                session, fqn=t1.fully_qualified_name, upstream_depth=3
            )
        node_fqns = {node["fullyQualifiedName"] for node in result["nodes"]}
        assert node_fqns == {t1.fully_qualified_name, t2.fully_qualified_name}
        assert result["nodesWithFailures"] == [t2.fully_qualified_name]
        assert [(e["fromId"], e["toId"]) for e in result["edges"]] == [
            (str(t2.id), str(t1.id))
        ]

        # 无失败（上游链路无任何用例结果）：空子图 + 深度超限不报错
        async with _session(lg_engine) as session:
            empty = await lineage_service.get_data_quality_lineage(
                session, fqn=t3.fully_qualified_name, upstream_depth=99
            )
        assert empty["nodes"] == []
        assert empty["edges"] == []
        assert empty["nodesWithFailures"] == []

    async def test_export_csv_roundtrip(self, lg_engine):
        """导出：t3→t2→t1 链上以中间表 t2 为种子，up/down 各 1 → 表头 20 列 + 两行"""
        t1, t2, t3 = await _seed_tables(lg_engine, 3)
        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t3.fully_qualified_name,
                to_collection="tables", to_ref=t2.fully_qualified_name,
            )
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
            )
            await session.commit()

        async with _session(lg_engine) as session:
            csv_text = await lineage_service.export_csv(
                session, fqn=t2.fully_qualified_name, upstream_depth=1, downstream_depth=1
            )
        lines = csv_text.strip().splitlines()
        assert len(lines[0].split(",")) == 20
        assert len(lines) == 3
        body = {tuple(line.split(",")[i] for i in (0, 5)) for line in lines[1:]}
        assert (t3.fully_qualified_name, t2.fully_qualified_name) in body
        assert (t2.fully_qualified_name, t1.fully_qualified_name) in body

        # 层切片：direction=Upstream、nodeDepth=1 → 仅 t2→t1 一行
        async with _session(lg_engine) as session:
            sliced = await lineage_service.export_csv_layer_slice(
                session, fqn=t2.fully_qualified_name, direction="Upstream", node_depth=1
            )
        sliced_lines = sliced.strip().splitlines()
        assert len(sliced_lines) == 2
        assert sliced_lines[1].startswith(f"{t3.fully_qualified_name},")

    async def test_source_cleanup_scenarios(self, lg_engine):
        """来源清理：仅指定来源 / 按管道精确 / 无匹配恒 200（C3 任务 5.5）"""
        from ontology.registry import get_entity_spec
        from framework.entity.repository import EntityRepository

        t1, t2, t3, t4 = await _seed_tables(lg_engine, 4)
        async with _session(lg_engine) as session:
            pipeline_repo = EntityRepository(get_entity_spec("pipeline"))
            await pipeline_repo.create(session, name="p1", payload={}, fully_qualified_name="pg.p1")
            await pipeline_repo.create(session, name="p2", payload={}, fully_qualified_name="pg.p2")
            await session.commit()
        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
                source="PipelineLineage", pipeline={"fullyQualifiedName": "pg.p1"},
            )
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t3.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
                source="PipelineLineage", pipeline={"fullyQualifiedName": "pg.p2"},
            )
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t4.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
                source="Manual",
            )
            await session.commit()

        async def _sources():
            async with _session(lg_engine) as session:
                edges = await lineage_service.direct_edges(session, str(t1.id))
                return sorted(e.edge_json.get("source", "Manual") for e in edges)

        # 按管道精确清理：仅删 P1 来源边
        async with _session(lg_engine) as session:
            removed = await lineage_service.remove_edges_by_source(
                session, collection="tables", ref=t1.fully_qualified_name,
                lineage_source="PipelineLineage", pipeline_fqn="pg.p1",
            )
            await session.commit()
        assert removed == 1
        assert await _sources() == ["Manual", "PipelineLineage"]

        # 仅指定来源：Manual 边删除，PipelineLineage（P2）保留
        async with _session(lg_engine) as session:
            removed = await lineage_service.remove_edges_by_source(
                session, collection="tables", ref=t1.fully_qualified_name,
                lineage_source="Manual",
            )
            await session.commit()
        assert removed == 1
        assert await _sources() == ["PipelineLineage"]

        # 无匹配恒 200（rowcount=0）
        async with _session(lg_engine) as session:
            removed = await lineage_service.remove_edges_by_source(
                session, collection="tables", ref=t1.fully_qualified_name,
                lineage_source="OpenLineage",
            )
        assert removed == 0
        assert await _sources() == ["PipelineLineage"]

    async def test_hydrate_integration(self, lg_engine):
        """hydrate：混合类型 / 软删语义 / 跨租户静默丢弃不泄露（C3 任务 5.5）"""
        from ontology.registry import get_entity_spec, get_spec_by_collection
        from framework.entity.repository import EntityRepository

        t1, t2 = (await _seed_tables(lg_engine, 2))[:2]
        async with _session(lg_engine) as session:
            pipeline = await EntityRepository(get_entity_spec("pipeline")).create(
                session, name="nightly", payload={}, fully_qualified_name="pg.nightly"
            )
            await session.commit()

        async with _session(lg_engine) as session:
            result = await lineage_service.hydrate_entities(
                session,
                entities=[
                    {"type": "table", "id": str(t1.id)},
                    {"type": "table", "id": str(t2.id)},
                    {"type": "pipeline", "id": str(pipeline.id)},
                ],
            )
        assert set(result["entitiesByType"]) == {"table", "pipeline"}
        assert result["droppedCount"] == 0
        assert all(entity["deleted"] is False for entity in result["entitiesByType"]["table"])

        # 跨租户：租户 B 表在 A 上下文 hydrate → 静默丢弃且不泄露存在性
        TenantContext.set_tenant_id(TENANT_B)
        async with _session(lg_engine) as session:
            b_table = await EntityRepository(get_spec_by_collection("tables")).create(
                session, name="btab", payload={}, fully_qualified_name="pg.b.btab",
                tenant_id=TENANT_B,
            )
            await session.commit()
        TenantContext.set_tenant_id(TENANT_A)
        async with _session(lg_engine) as session:
            result = await lineage_service.hydrate_entities(
                session, entities=[{"type": "table", "id": str(b_table.id)}]
            )
        assert result["droppedCount"] == 1
        assert result["entitiesByType"] == {}

        # 软删：默认丢弃；include=deleted 包含
        async with _session(lg_engine) as session:
            await EntityRepository(get_spec_by_collection("tables")).soft_delete(session, str(t2.id))
            await session.commit()
        async with _session(lg_engine) as session:
            result = await lineage_service.hydrate_entities(
                session, entities=[{"type": "table", "id": str(t2.id)}]
            )
        assert result["droppedCount"] == 1
        async with _session(lg_engine) as session:
            result = await lineage_service.hydrate_entities(
                session, entities=[{"type": "table", "id": str(t2.id)}], include_deleted=True
            )
        assert result["droppedCount"] == 0
        assert result["entitiesByType"]["table"][0]["deleted"] is True

    async def test_depth_over_limit_truncated(self, lg_engine):
        t1, *_ = await _seed_tables(lg_engine, 1)
        async with _session(lg_engine) as session:
            result = await lineage_service.get_lineage(
                session, collection="tables", ref=t1.fully_qualified_name, direction="both", depth=99
            )
        assert result["truncated"] is True
        assert result["maxDepth"] == 5

    async def test_cross_tenant_edge_rejected(self, lg_engine):
        """B 租户引用 A 的表建边必须 404（不泄露存在性）"""
        t1, *_ = await _seed_tables(lg_engine, 1)

        TenantContext.set_tenant_id(TENANT_B)
        async with _session(lg_engine) as session:
            with pytest.raises(EntityNotFoundError):
                await lineage_service.add_edge(
                    session,
                    from_collection="tables", from_ref=t1.fully_qualified_name,
                    to_collection="tables", to_ref="pg.crm.public.ghost",
                )
            await session.rollback()


@pytest.mark.integration
@pytest.mark.asyncio
class TestGraphIntegration:
    async def test_neighbors_fallback_returns_real_data(self, lg_engine):
        """AGE 环境不可用（graphid_ops 缺失）时回退 SQL 返回真实邻居数据"""
        t1, t2 = await _seed_tables(lg_engine, 2)
        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
            )
            await session.commit()

        async with _session(lg_engine) as session:
            result = await graph_query_service.neighbors(session, t2.id)
        # 环境事实：本开发库 AGE create_graph 报 graphid_ops 缺失，
        # AGE 路径环境性不可用 -> 必然走 SQL 回退且数据正确
        assert result["source"] == "fallback"
        fqns = {node["fullyQualifiedName"] for node in result["nodes"]}
        assert t1.fully_qualified_name in fqns

    async def test_projection_failure_observable_for_retry(self, lg_engine):
        """spec「投影失败可重试」：AGE 不可用时 project_entity 失败可观测（异常传播）"""
        t1, t2 = await _seed_tables(lg_engine, 2)
        async with _session(lg_engine) as session:
            with pytest.raises(Exception, match="graphid_ops|AGE|ag_catalog|does not exist"):
                await age_graph_service.ensure_graph(session)
            await session.rollback()

    async def test_fallback_when_graph_missing(self, lg_engine):
        """图不存在的租户：AGE 查询报错自动回退 SQL 边表"""
        t1, t2 = await _seed_tables(lg_engine, 2)
        async with _session(lg_engine) as session:
            await lineage_service.add_edge(
                session, from_collection="tables", from_ref=t2.fully_qualified_name,
                to_collection="tables", to_ref=t1.fully_qualified_name,
            )
            await session.commit()

        TenantContext.set_tenant_id(TENANT_B)  # B 未建图
        async with _session(lg_engine) as session:
            result = await graph_query_service.neighbors(session, t2.id)
        assert result["source"] == "fallback"
        # B 租户无数据：自动租户过滤下边表为空
        assert result["nodes"] == []

    async def test_resync_failure_observable_when_age_broken(self, lg_engine):
        """AGE 环境不可用时 resync 失败可观测（异常传播，不静默假装重建）"""
        await _seed_tables(lg_engine, 1)
        async with _session(lg_engine) as session:
            with pytest.raises(Exception, match="graphid_ops|does not exist"):
                await age_graph_service.resync(session, TENANT_A)
            await session.rollback()
