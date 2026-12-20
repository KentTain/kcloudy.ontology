"""HR 报告面可复现示例（手册 §8/§9 配套）

docs/features/ontology/HR系统全流程实操手册.md 的浓缩可运行版：三业务域
（招聘/薪酬/绩效）各 1 表，从零建术语/指标/域/资产树数据集，生成报告面
五件套并打印真实 JSON——

    ① 资产总览实时指标 insights/overview（totalAssets/assetsByType/三覆盖率）
    ② 每日快照 reportData/generate（按 租户+类型+日期 幂等覆盖）
    ③ KPI 评估结果（定义 → evaluate_kpis → latest_kpi_result，达成/未达成双态）
    ④ 图表聚合 charts/aggregate（按资产类型求和，供前端 Bar/Pie 消费）
    ⑤ 按域聚合的业务指标分析报告底稿（手册 §9 的数据来源）

真库执行、专用租户隔离、默认用后清理；--keep 保留数据供控制台 UI 浏览。
全量版（9 表/13 资产/19 术语/质量闭环）见集成测试
tests/ontology/integration/test_hr_fullflow_integration.py。

用法：

    uv run python -m ontology.examples.hr_report_demo [--tenant itest-hrreport] [--keep]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("ontology.hr_report_demo")

SVC, DB = "hr-pg", "hr"

# 三业务域：域名 → (Schema 短名, 演示表名)；每域 1 表 → 7 资产（1 库 + 3 Schema + 3 表）
DOMAIN_TABLES = {
    "Recruiting": ("recruit", "job_applications"),
    "Compensation": ("comp", "payroll_runs"),
    "Performance": ("perf", "performance_reviews"),
}

# 指标字典：每域 1 个（与手册第三章口径同族）
METRICS = (
    ("recruiting_funnel_conversion_rate", "漏斗转化率", "percent"),
    ("comp_payroll_accuracy_rate", "发薪准确率", "percent"),
    ("perf_goal_completion_rate", "目标达成率", "percent"),
)

TERMS = (
    ("招聘管理", "招聘全流程管理"),
    ("薪酬管理", "薪酬核算与发薪管理"),
    ("绩效管理", "目标与周期评估管理"),
)

# 按域过滤指标的名称前缀（手册 §9 底稿口径）
DOMAIN_METRIC_PREFIX = {
    "Recruiting": "recruiting",
    "Compensation": "comp",
    "Performance": "perf",
}

# ontology 实体表（按租户清理；版本表先于主表无依赖顺序要求，均按 tenant 直删）
_CLEANUP_TABLES = (
    "om_kpi_result", "om_kpi_version", "om_kpi", "om_report_data",
    "domain_entity_version", "domain_entity",
    "metric_entity_version", "metric_entity", "om_custom_unit",
    "glossary_term_entity_version", "glossary_term_entity",
    "glossary_entity_version", "glossary_entity",
    "table_entity_version", "table_entity",
    "database_schema_entity_version", "database_schema_entity",
    "database_entity_version", "database_entity",
    "service_entity_version", "service_entity",
)

# 服务/管线五表已迁 metadata_ingestion schema（MI 底座化 B3 表归属对偶），
# 资产族留守 ontology——清场按表名映射 schema（同 tests 集成树 _MI_TABLES 映射法）
_MI_SCHEMA_TABLES = frozenset({
    "service_entity",
    "service_entity_version",
    "ingestion_pipeline_entity",
    "ingestion_pipeline_entity_version",
    "om_pipeline_run",
})


def dump(title: str, payload) -> None:
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


async def cleanup(engine, tenant: str) -> None:
    """按租户清理演示数据（ontology 实体表 + 实体创建触发的 embedding 任务三表）"""
    async with engine.begin() as conn:
        for table in _CLEANUP_TABLES:
            schema = "metadata_ingestion" if table in _MI_SCHEMA_TABLES else "ontology"
            await conn.execute(
                text(f"DELETE FROM {schema}.{table} WHERE tenant_id = '{tenant}'")
            )
        for table in ("task_background_log", "task_background", "task_outbox"):
            await conn.execute(
                text(f"DELETE FROM iam.{table} WHERE tenant_id = '{tenant}'")
            )


async def build_dataset(engine) -> dict[str, list[str]]:
    """建浓缩数据集：术语表 3 术语 / 3 指标 / 3 域 / 服务+库+Schema+表资产树 / 域挂载"""
    from ontology.entities import GLOSSARY_SPEC
    from ontology.services.entity.entity_repository import EntityRepository
    from ontology.services.glossary.glossary_service import glossary_term_service
    from ontology.services.metric.custom_unit_service import custom_unit_service
    from ontology.services.metric.metric_service import metric_service
    from ontology.services.domain.domain_service import domain_service
    from ontology.services.asset.asset_service import asset_service
    from framework.clients.metadata_ingestion_client import get_metadata_ingestion_client

    async with AsyncSession(engine, expire_on_commit=False) as session:
        await EntityRepository(GLOSSARY_SPEC).create(
            session, name="hr-domain", payload={"displayName": "HR 业务域术语表"}
        )
        for name, desc in TERMS:
            await glossary_term_service.create_term(
                session, {"name": name, "glossary": "hr-domain", "description": desc}
            )
        await custom_unit_service.create_unit(
            session, {"name": "percent", "displayName": "百分比"}
        )
        for name, display, unit in METRICS:
            await metric_service.create_metric(
                session,
                {"name": name, "displayName": display, "unitOfMeasurement": unit},
            )
        for domain in DOMAIN_TABLES:
            await domain_service.create_domain(
                session,
                {
                    "name": domain,
                    "displayName": f"{domain} 域",
                    "description": f"HR {domain} 演示域",
                    "domainType": "Aggregate",
                },
            )
        await get_metadata_ingestion_client().service_create(
            session,
            service_type="databaseService",
            body={"name": SVC, "serviceType": "Postgres", "description": "HR 平台主库"},
        )
        await asset_service.create_asset(
            "database", session, {"name": DB, "parent": SVC, "description": "HR 主库"}
        )
        refs_by_domain: dict[str, list[str]] = {}
        for domain, (schema_short, table_name) in DOMAIN_TABLES.items():
            schema_name = f"hrdemo_{schema_short}"
            await asset_service.create_asset(
                "databaseSchema", session, {"name": schema_name, "parent": f"{SVC}.{DB}"}
            )
            await asset_service.create_asset(
                "table",
                session,
                {"name": table_name, "parent": f"{SVC}.{DB}.{schema_name}"},
            )
            refs_by_domain[domain] = [f"{SVC}.{DB}.{schema_name}.{table_name}"]
        for domain, fqns in refs_by_domain.items():
            refs = [{"type": "table", "fullyQualifiedName": fqn} for fqn in fqns]
            await domain_service.bulk_add_assets(session, "domain", domain, refs)
        await session.commit()
    return refs_by_domain


async def generate_reports(engine, refs_by_domain: dict[str, list[str]]) -> None:
    """生成报告面五件套并打印真实 JSON（对应手册 §8.4-8.6 与 §9 底稿）"""
    from ontology.entities import KPI_SPEC, METRIC_SPEC
    from ontology.services.entity.entity_repository import EntityRepository
    from ontology.services.domain.domain_service import domain_service
    from ontology.services.insights.insights_kpi_service import (
        chart_aggregate,
        evaluate_kpis,
        latest_kpi_result,
        run_daily_snapshot,
    )
    from ontology.services.insights.insights_service import insights_service

    async with AsyncSession(engine, expire_on_commit=False) as session:
        # ① 资产总览实时指标
        dump("① 资产总览实时指标 insights/overview", await insights_service.overview(session))

        # ② 每日快照（幂等按 租户+类型+日期 覆盖）
        dump("② 每日快照 reportData/generate", await run_daily_snapshot(session))

        # ③ KPI：定义两个治理 KPI → 评估 → 回读（达成/未达成双态）
        kpi_repo = EntityRepository(KPI_SPEC)
        await kpi_repo.create(
            session,
            name="hr-asset-baseline",
            payload={
                "displayName": "HR 资产登记基线",
                "metric": "totalAssets",
                "targetValue": 7,
                "direction": "atLeast",
            },
        )
        await kpi_repo.create(
            session,
            name="hr-term-coverage",
            payload={
                "displayName": "HR 术语覆盖目标（示例高线）",
                "metric": "glossaryTerms",
                "targetValue": 999,
                "direction": "atLeast",
            },
        )
        await session.commit()
        await evaluate_kpis(session)
        kpis = await kpi_repo.list_entities(session, limit=10)
        dump(
            "③ KPI 评估结果（双态：达成 / 未达成）",
            {kpi.name: await latest_kpi_result(session, str(kpi.id)) for kpi in kpis},
        )

        # ④ 图表聚合：按资产类型在快照序列上求和
        dump(
            "④ 图表聚合 analytics/charts/aggregate（按资产类型求和）",
            await chart_aggregate(
                session,
                {"chartType": "bar", "dimension": "assetsByType", "measure": "count"},
            ),
        )

        # ⑤ 按域聚合的业务指标分析报告底稿（手册 §9 的数据来源）
        metrics = await EntityRepository(METRIC_SPEC).list_entities(session, limit=50)
        report = {}
        for domain, fqns in refs_by_domain.items():
            items, total = await domain_service.list_assets(
                session, "domain", domain, limit=20
            )
            prefix = DOMAIN_METRIC_PREFIX[domain]
            report[domain] = {
                "指标": sorted(m.name for m in metrics if m.name.startswith(prefix)),
                "资产数": total,
                "资产": [
                    item.get("fullyQualifiedName") or item.get("fully_qualified_name")
                    for item in items
                ],
            }
        dump("⑤ 按域聚合的业务指标分析报告底稿（手册 §9 数据来源）", report)


async def run(tenant: str, keep: bool) -> None:
    from framework.configs import get_settings
    from framework.database.core.engine_pool import get_engine_pool, init_default_engine
    from framework.database.events.tenant import register_tenant_events
    from framework.database.interceptors.query import register_tenant_auto_filter
    from framework.tasks.store_protocol import register_task_store_provider
    from framework.tenant.context import TenantContext
    from iam.services.task_store_provider import iam_task_store_provider

    init_default_engine(get_settings().sqlalchemy.url)
    engine = get_engine_pool().get_engine(tenant_id=None, config=None)
    register_tenant_auto_filter()
    register_tenant_events()
    # 实体创建会投递 embedding/图谱投影任务，须注册任务存储（组合根职责，示例自注册）
    register_task_store_provider(iam_task_store_provider)
    TenantContext.set_tenant_id(tenant)

    await cleanup(engine, tenant)
    try:
        refs_by_domain = await build_dataset(engine)
        await generate_reports(engine, refs_by_domain)
    finally:
        if keep:
            print(f"\n[--keep] 已保留租户 {tenant} 数据（控制台切换租户即可浏览，"
                  f"重跑本示例会先清理再重建）")
        else:
            await cleanup(engine, tenant)
            print(f"\n[清理完成] 租户 {tenant} 数据已全部删除")
        TenantContext.clear()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="HR 报告面可复现示例（真库，专用租户用后清理）"
    )
    parser.add_argument(
        "--tenant", default="itest-hrreport", help="演示专用租户（默认 itest-hrreport）"
    )
    parser.add_argument(
        "--keep", action="store_true", help="保留演示数据供控制台 UI 浏览（默认用后清理）"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    from framework.configs import init_settings
    from framework.utils.path import CONFIG_FOLDER

    init_settings(CONFIG_FOLDER)  # 配置初始化

    asyncio.run(run(tenant=args.tenant, keep=args.keep))


if __name__ == "__main__":
    main()
