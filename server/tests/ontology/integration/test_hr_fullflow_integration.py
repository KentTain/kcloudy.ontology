"""HR 全流程集成测试（真库）

docs/features/ontology/HR系统全流程实操手册.md 的自动化对照：按五步骤
把 HR 三业务域（招聘/薪酬/绩效）从零走到按域业务指标分析报告——

① 实体建模：术语表/层级术语/自定义关系类型 drives/PII 分类标签/9 指标/3 域+数据产品
② 实体模型导入：内置包 hr-open 安装、自定义包 dryRun→导入、CSV 导入（父引用既有术语）
③ 数据接入：服务/库/Schema/9 表资产树、PII.Salary 打标、域挂载幂等、血缘边幂等
④ 质量治理：三用例真库执行（招聘 Failed→事件 New→Ack→Assigned→Resolved 闭环、
   薪酬/绩效 Success）、tag-subtree/term-closure 规则推理、GlossaryApproval 审批同事务
⑤ 查询应用：检索命中、每日快照、KPI 评估（met=True/False 双态）、图表聚合、agent 面
   + 按域聚合指标/资产/质量/KPI 出业务指标分析报告并校验关键数字

itest 专用租户 itest-hrflow-a 用后清理；质量内置执行器按表 FQN 末两段定位源表，
故源表演示 Schema 与资产 FQN 同名（itest_hrflow_{recruit,comp,perf}），用后 DROP CASCADE。
"""

import csv
import io

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext

TENANT = "itest-hrflow-a"
SVC = "hr-pg"
DB = "hr"
SCHEMA_RECRUIT = "itest_hrflow_recruit"
SCHEMA_COMP = "itest_hrflow_comp"
SCHEMA_PERF = "itest_hrflow_perf"
SOURCE_SCHEMAS = (SCHEMA_RECRUIT, SCHEMA_COMP, SCHEMA_PERF)

FQN_JOB_APPS = f"{SVC}.{DB}.{SCHEMA_RECRUIT}.job_applications"
FQN_JOB_REQS = f"{SVC}.{DB}.{SCHEMA_RECRUIT}.job_reqs"
FQN_FUNNEL = f"{SVC}.{DB}.{SCHEMA_RECRUIT}.dm_hiring_funnel"
FQN_EMPLOYEES = f"{SVC}.{DB}.{SCHEMA_COMP}.employees"
FQN_BANDS = f"{SVC}.{DB}.{SCHEMA_COMP}.salary_bands"
FQN_PAYROLL = f"{SVC}.{DB}.{SCHEMA_COMP}.payroll_runs"
FQN_GOALS = f"{SVC}.{DB}.{SCHEMA_PERF}.perf_goals"
FQN_REVIEWS = f"{SVC}.{DB}.{SCHEMA_PERF}.performance_reviews"
FQN_PERF_SUM = f"{SVC}.{DB}.{SCHEMA_PERF}.perf_summary"

# 9 张演示表 → 13 资产（1 库 + 3 Schema + 9 表）
DOMAIN_TABLES = {
    "Recruiting": [FQN_JOB_REQS, FQN_JOB_APPS, FQN_FUNNEL],
    "Compensation": [FQN_EMPLOYEES, FQN_BANDS, FQN_PAYROLL],
    "Performance": [FQN_GOALS, FQN_REVIEWS, FQN_PERF_SUM],
}

# 指标字典：三域 × 3（与手册第三章口径一致）
METRIC_DEFS = (
    ("recruiting_time_to_hire", "平均到岗周期", "day"),
    ("recruiting_offer_acceptance_rate", "offer 接受率", "percent"),
    ("recruiting_funnel_conversion_rate", "漏斗转化率", "percent"),
    ("comp_compa_ratio", "薪酬比较比率", "ratio"),
    ("comp_payroll_accuracy_rate", "发薪准确率", "percent"),
    ("comp_offer_budget_adherence", "预算内 offer 占比", "percent"),
    ("perf_goal_completion_rate", "目标达成率", "percent"),
    ("perf_review_on_time_rate", "评估按时完成率", "percent"),
    ("perf_high_performer_ratio", "高绩效占比", "percent"),
)

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "om_kpi_result",
    "om_kpi_version",
    "om_kpi",
    "om_report_data",
    "om_test_case_result",
    "om_incident_status",
    "om_dimension_result",
    "om_sample_data",
    "om_task",
    "test_case_entity_version",
    "test_case_entity",
    "test_suite_entity_version",
    "test_suite_entity",
    "entity_relation",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
    "data_product_entity_version",
    "data_product_entity",
    "domain_entity_version",
    "domain_entity",
    "metric_entity_version",
    "metric_entity",
    "om_custom_unit",
    "tag_entity_version",
    "tag_entity",
    "classification_entity_version",
    "classification_entity",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
    "om_term_relation_type",
)


def _pg_conn_config(settings) -> dict:
    """从 sqlalchemy.url 反解 asyncpg 直连配置（测试源库 = 开发库）"""
    rest = settings.sqlalchemy.url.split("://", 1)[1]
    user_pass, _, host_db = rest.partition("@")
    user, _, password = user_pass.partition(":")
    host_port, _, database = host_db.partition("/")
    return {
        "hostPort": host_port,
        "username": user,
        "password": password,
        "database": database,
    }


async def _reset_source_schemas(engine):
    """源表演示 Schema：招聘 7 行（3 行 stage_note NULL）、薪酬/绩效 7 行干净数据"""
    statements = (
        f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_RECRUIT}",
        f"CREATE TABLE IF NOT EXISTS {SCHEMA_RECRUIT}.job_applications "
        "(id int PRIMARY KEY, stage_note text)",
        f"TRUNCATE {SCHEMA_RECRUIT}.job_applications",
        f"INSERT INTO {SCHEMA_RECRUIT}.job_applications (id, stage_note) "
        "SELECT g, CASE WHEN g % 2 = 0 THEN NULL ELSE 'ok' END "
        "FROM generate_series(1, 7) g",
        f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_COMP}",
        f"CREATE TABLE IF NOT EXISTS {SCHEMA_COMP}.payroll_runs "
        "(id int PRIMARY KEY, amount numeric)",
        f"TRUNCATE {SCHEMA_COMP}.payroll_runs",
        f"INSERT INTO {SCHEMA_COMP}.payroll_runs (id, amount) "
        "SELECT g, 1000.00 + g FROM generate_series(1, 7) g",
        f"CREATE SCHEMA IF NOT EXISTS {SCHEMA_PERF}",
        f"CREATE TABLE IF NOT EXISTS {SCHEMA_PERF}.performance_reviews "
        "(id int PRIMARY KEY, rating text)",
        f"TRUNCATE {SCHEMA_PERF}.performance_reviews",
        f"INSERT INTO {SCHEMA_PERF}.performance_reviews (id, rating) "
        "SELECT g, (ARRAY['A','B','C'])[1 + g % 3] FROM generate_series(1, 7) g",
    )
    async with engine.begin() as conn:
        for statement in statements:
            await conn.execute(text(statement))


@pytest_asyncio.fixture()
async def hrflow_env(postgres_engine, integration_settings):
    register_tenant_auto_filter()
    # 生产由 engine_pool 注册；测试引擎直建需补注册 before_insert 租户自动填充
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()
    async with postgres_engine.begin() as conn:
        for table in _CLEANUP_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT}'")
            )
    await _reset_source_schemas(postgres_engine)
    yield _pg_conn_config(integration_settings)
    async with postgres_engine.begin() as conn:
        for table in _CLEANUP_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT}'")
            )
        for schema in SOURCE_SCHEMAS:
            await conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))


@pytest.fixture(autouse=True)
def _tenant():
    TenantContext.set_tenant_id(TENANT)
    yield
    TenantContext.clear()


def _session(engine) -> AsyncSession:
    return AsyncSession(engine, expire_on_commit=False)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_hr_full_flow(hrflow_env, postgres_engine, monkeypatch):
    """五步骤全流程：建模 → 导入 → 接入 → 质量 → 查询与业务指标分析报告"""
    engine = postgres_engine
    conn_config = hrflow_env

    from ontology.entities import (
        CLASSIFICATION_SPEC,
        GLOSSARY_SPEC,
        GLOSSARY_TERM_SPEC,
        KPI_SPEC,
        METRIC_SPEC,
    )
    from framework.entity.repository import EntityRepository

    # ==============================================================
    # 步骤① 实体建模（手册 §4）
    # ==============================================================
    from ontology.services.glossary.glossary_service import glossary_term_service
    from ontology.services.glossary.term_relation_service import (
        InvalidRelationError,
        term_relation_service,
    )
    from ontology.services.glossary.term_relation_type_service import (
        term_relation_type_service,
    )

    async with _session(engine) as session:
        # 1.1 自定义关系类型 drives（先注册后建边）
        await term_relation_type_service.create_type(
            session, code="drives", display_name="驱动", description="指标驱动业务域"
        )

        # 1.2 术语表 + 三域两层术语（FQN 由服务端逐级拼派）
        await EntityRepository(GLOSSARY_SPEC).create(
            session,
            name="hr-domain",
            payload={
                "displayName": "HR 业务域术语表",
                "description": "招聘/薪酬/绩效三业务域核心术语",
            },
        )
        term_tree = (
            ("招聘管理", None, "招聘全流程管理"),
            ("候选人漏斗", "招聘管理", "简历筛选→初面→终面→offer→入职"),
            ("薪酬管理", None, "薪酬核算与发薪管理"),
            ("薪酬核算", "薪酬管理", "月度薪酬计算与发放"),
            ("绩效管理", None, "目标与周期评估管理"),
            ("绩效校准", "绩效管理", "跨团队评级校准会议"),
        )
        term_repo = EntityRepository(GLOSSARY_TERM_SPEC)
        term_ids = {}
        for name, parent, desc in term_tree:
            body = {"name": name, "glossary": "hr-domain", "description": desc}
            if parent:
                body["parent"] = {"fullyQualifiedName": f"hr-domain.{parent}"}
            term = await glossary_term_service.create_term(session, body)
            term_ids[name] = str(term.id)
        assert (
            await term_repo.get_by_fqn(session, "hr-domain.招聘管理.候选人漏斗")
            is not None
        )

        # 1.3 未注册关系类型建边 → 400 语义（InvalidRelationError）
        with pytest.raises(InvalidRelationError):
            await term_relation_service.add_relation(
                session, term_ids["招聘管理"], term_ids["薪酬管理"], "bogus"
            )

        # 1.4 PII 分类 + Salary 标签（FQN = 分类名.标签名）
        from ontology.services.classification.classification_service import tag_service

        await EntityRepository(CLASSIFICATION_SPEC).create(
            session,
            name="PII",
            payload={"displayName": "个人敏感信息", "description": "HR 域敏感数据分级"},
        )
        tag = await tag_service.create_tag(
            session,
            {
                "name": "Salary",
                "classification": "PII",
                "displayName": "薪酬敏感",
                "description": "薪酬金额类字段",
            },
        )
        assert tag.fully_qualified_name == "PII.Salary"

        # 1.5 自定义单位 + 9 个业务指标（unitOfMeasurement 引用校验）
        from ontology.services.metric.custom_unit_service import custom_unit_service
        from ontology.services.metric.metric_service import metric_service

        for unit, label in (("day", "天"), ("percent", "百分比"), ("ratio", "比率")):
            await custom_unit_service.create_unit(
                session, {"name": unit, "displayName": label}
            )
        for name, display, unit in METRIC_DEFS:
            await metric_service.create_metric(
                session,
                {
                    "name": name,
                    "displayName": display,
                    "description": f"{display}（HR 演示指标）",
                    "unitOfMeasurement": unit,
                },
            )

        # 1.6 三业务域 + 数据产品
        from ontology.services.domain.domain_service import domain_service

        for name, label in (
            ("Recruiting", "招聘域"),
            ("Compensation", "薪酬域"),
            ("Performance", "绩效域"),
        ):
            await domain_service.create_domain(
                session,
                {
                    "name": name,
                    "displayName": label,
                    "description": f"HR {label}",
                    "domainType": "Aggregate",
                },
            )
        await domain_service.create_data_product(
            session,
            {
                "name": "hiring-funnel-board",
                "domain": "Recruiting",
                "displayName": "招聘漏斗看板",
                "description": "按周聚合的招聘漏斗指标看板数据产品",
            },
        )
        await session.commit()

    # ==============================================================
    # 步骤② 实体模型导入（手册 §5）
    # ==============================================================
    async with _session(engine) as session:
        from ontology.services.entity.csv_service import entity_csv_service
        from ontology.services.glossary.glossary_pack_service import (
            glossary_pack_service,
        )

        # 2.1 内置包 hr-open：24 术语原子安装（2026-11-04 根域层级树：根 HR + 6 域根
        # + 17 概念，name 英文/displayName 中文 + 4 relatedTo）；挂表/打标副作用依赖
        # hr 治理资产（HR人力资源类分类 + ai_platform.hr 表），由专项集成用例
        # test_hropen_install_integration 覆盖，此处屏蔽
        from unittest.mock import AsyncMock as _AsyncMockNoop

        monkeypatch.setattr(
            glossary_pack_service, "_apply_table_links", _AsyncMockNoop()
        )
        monkeypatch.setattr(
            glossary_pack_service, "_apply_classification", _AsyncMockNoop()
        )
        installed = await glossary_pack_service.install(session, "hr-open")
        assert installed == {
            "glossary": "hr-open",
            "termsCreated": 24,
            "relationsCreated": 4,
        }

        # 2.2 自定义包：dryRun 预检 → 正式导入
        pack = {
            "name": "hr-kpi-pack",
            "displayName": "HR 指标口径包",
            "description": "HR 三业务域核心指标口径术语",
            "terms": [
                {"name": "平均到岗周期", "description": "申请创建到入职的平均天数"},
                {"name": "发薪准确率", "description": "无差错发薪批次占比"},
                {"name": "目标达成率", "description": "已完成目标占全部目标比例"},
            ],
        }
        preview = await glossary_pack_service.upload(session, pack, dry_run=True)
        assert preview == {
            "dryRun": True,
            "valid": True,
            "errors": [],
            "termCount": 3,
            "relationCount": 0,
        }
        imported = await glossary_pack_service.upload(session, pack, dry_run=False)
        assert imported["termsCreated"] == 3

        # 2.3 跨包 drives 关系：指标术语 驱动 业务域术语
        kpi_term = await term_repo.get_by_fqn(session, "hr-kpi-pack.平均到岗周期")
        edge = await term_relation_service.add_relation(
            session, str(kpi_term.id), term_ids["招聘管理"], "drives"
        )
        assert edge.edge_json["relationType"] == "drives"

        # 2.4 CSV 导入：父引用既有术语（hr-domain.招聘管理）+ 导出往返
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=["name", "parent", "displayName", "description", "status"],
        )
        writer.writeheader()
        writer.writerow(
            {
                "name": "内推渠道",
                "parent": "hr-domain.招聘管理",
                "displayName": "内推渠道",
                "description": "内部推荐来源",
                "status": "Draft",
            }
        )
        dry = await entity_csv_service.import_csv(
            session, GLOSSARY_SPEC, "hr-domain", buffer.getvalue(), dry_run=True
        )
        assert dry == {"dryRun": True, "created": 1, "updated": 0, "errors": []}
        done = await entity_csv_service.import_csv(
            session, GLOSSARY_SPEC, "hr-domain", buffer.getvalue(), dry_run=False
        )
        assert done["created"] == 1
        assert (
            await term_repo.get_by_fqn(session, "hr-domain.招聘管理.内推渠道")
            is not None
        )
        exported = await entity_csv_service.export(session, GLOSSARY_SPEC, "hr-domain")
        assert "内推渠道" in exported
        await session.commit()

    # ==============================================================
    # 步骤③ 数据接入（手册 §6）
    # ==============================================================
    async with _session(engine) as session:
        from ontology.services.asset.asset_service import asset_service
        from ontology.services.classification.tag_application_service import (
            tag_application_service,
        )
        from ontology.services.lineage.lineage_service import lineage_service
        from metadata_ingestion.services.service.service_service import service_service

        # 3.1 服务连接（源库 = 开发库，质量执行器真实可连）
        await service_service.create_service(
            "databaseService",
            session,
            {
                "name": SVC,
                "serviceType": "Postgres",
                "description": "HR 平台主库",
                "connection": {"config": {"type": "Postgres", **conn_config}},
            },
        )
        # 3.2 资产树：库 → 三 Schema → 9 表（columns 内嵌 payload）
        await asset_service.create_asset(
            "database", session, {"name": DB, "parent": SVC, "description": "HR 主库"}
        )
        for schema in SOURCE_SCHEMAS:
            await asset_service.create_asset(
                "databaseSchema",
                session,
                {"name": schema, "parent": f"{SVC}.{DB}", "description": "HR 演示 Schema"},
            )
        table_columns = {
            FQN_JOB_APPS: [
                "id", "req_id", "candidate_id", "stage", "stage_note", "offer_accepted",
            ],
            FQN_JOB_REQS: ["id", "dept", "title", "headcount", "budget"],
            FQN_FUNNEL: ["stat_week", "stage", "candidate_cnt"],
            FQN_EMPLOYEES: ["id", "name", "dept", "job_level"],
            FQN_BANDS: ["job_level", "p25", "p50", "p75"],
            FQN_PAYROLL: ["id", "employee_id", "amount", "pay_period"],
            FQN_GOALS: ["id", "employee_id", "okr_key", "progress"],
            FQN_REVIEWS: ["id", "employee_id", "cycle", "rating"],
            FQN_PERF_SUM: ["cycle", "dept", "a_ratio"],
        }
        for fqn, columns in table_columns.items():
            schema_name, table_name = fqn.split(".")[-2:]
            await asset_service.create_asset(
                "table",
                session,
                {
                    "name": table_name,
                    "parent": f"{SVC}.{DB}.{schema_name}",
                    "displayName": table_name,
                    "columns": [{"name": col, "dataType": "VARCHAR"} for col in columns],
                },
            )

        # 3.3 打标：payroll_runs 挂 PII.Salary
        tagged = await tag_application_service.apply_tag(
            session, "tables", FQN_PAYROLL, "PII.Salary"
        )
        assert any(
            t.get("tagFQN") == "PII.Salary"
            for t in (tagged.payload or {}).get("tags", [])
        )

        # 3.4 域挂载：三域各 3 表，幂等
        for domain, fqns in DOMAIN_TABLES.items():
            refs = [{"type": "table", "fullyQualifiedName": fqn} for fqn in fqns]
            first = await domain_service.bulk_add_assets(session, "domain", domain, refs)
            assert len(first["success"]) == 3
            again = await domain_service.bulk_add_assets(session, "domain", domain, refs)
            assert again["success"] == []

        # 3.5 血缘：job_applications → dm_hiring_funnel（列级 + 幂等）
        await lineage_service.add_edge(
            session,
            from_collection="tables",
            from_ref=FQN_JOB_APPS,
            to_collection="tables",
            to_ref=FQN_FUNNEL,
            description="每日聚合招聘漏斗",
            sql_query="INSERT INTO dm_hiring_funnel SELECT ...",
            source="Manual",
            columns_lineage=[
                {
                    "fromColumns": [f"{FQN_JOB_APPS}.candidate_id"],
                    "toColumn": f"{FQN_FUNNEL}.candidate_cnt",
                },
                {
                    "fromColumns": [f"{FQN_JOB_APPS}.stage"],
                    "toColumn": f"{FQN_FUNNEL}.stage",
                },
            ],
        )
        await lineage_service.add_edge(  # 幂等：合并更新不重复建边
            session,
            from_collection="tables",
            from_ref=FQN_JOB_APPS,
            to_collection="tables",
            to_ref=FQN_FUNNEL,
            source="Manual",
        )
        lineage = await lineage_service.get_lineage(
            session, collection="tables", ref=FQN_FUNNEL, direction="both", depth=2
        )
        assert any(
            node["fullyQualifiedName"] == FQN_JOB_APPS for node in lineage["nodes"]
        )
        await session.commit()

    # ==============================================================
    # 步骤④ 质量治理（手册 §7）
    # ==============================================================
    from ontology.services.quality import (
        quality_execution_service as qes,
        test_result_service as trs,
    )
    from ontology.services.quality.quality_service import quality_service

    async with _session(engine) as session:
        # 4.1 套件 + 三用例（招聘 NotNull / 薪酬 NotNull / 绩效行数）
        await quality_service.create_test_suite(
            session,
            {
                "name": "hr-quality",
                "displayName": "HR 质量套件",
                "description": "三业务域质量门禁",
            },
        )
        case_defs = (
            (
                "recruit_stage_note_not_null",
                {"name": "columnValuesToBeNotNull"},
                FQN_JOB_APPS,
                {"columnName": "stage_note"},
            ),
            (
                "comp_amount_not_null",
                {"name": "columnValuesToBeNotNull"},
                FQN_PAYROLL,
                {"columnName": "amount"},
            ),
            (
                "perf_review_rowcount",
                {"name": "tableRowCountToEqual"},
                FQN_REVIEWS,
                {"value": 7},
            ),
        )
        case_ids = {}
        for name, definition, table_fqn, params in case_defs:
            case = await quality_service.create_test_case(
                session,
                {
                    "name": name,
                    "testSuite": "hr-quality",
                    "testDefinition": definition,
                    "entityLink": f"<#E::table::{table_fqn}>",
                    "parameterValues": params,
                },
            )
            case_ids[name] = str(case.id)

        # 4.2 执行：招聘 Failed（7 行 3 NULL）→ incident；薪酬/绩效 Success
        failed = await qes.execute_test_case(
            session, case_ids["recruit_stage_note_not_null"]
        )
        assert failed["testCaseStatus"] == "Failed"
        assert failed["testResultValue"] == [{"name": "nullCount", "value": "3"}]
        assert failed["passedRows"] == 4 and failed["failedRows"] == 3
        assert failed["passedRowsPercentage"] == 57.1
        assert failed["incidentId"]

        comp_ok = await qes.execute_test_case(session, case_ids["comp_amount_not_null"])
        assert comp_ok["testCaseStatus"] == "Success"
        perf_ok = await qes.execute_test_case(session, case_ids["perf_review_rowcount"])
        assert perf_ok["testCaseStatus"] == "Success"
        # 执行器只 flush 不 commit：先落 New 状态行，避免与首次流转同事务致时间戳平局
        await session.commit()

        # 4.3 事件闭环：New → Acknowledged → Assigned → Resolved（终态禁回退）
        # 注：状态序按 created_at 排序，而 now() 为事务时间戳——每次流转后须 commit
        # 开新事务，否则同事务内多行平局取序不定（见 test_subdomains_integration 同款处理）
        incident_id = failed["incidentId"]
        acked = await trs.transition_incident(
            session, incident_id, "Acknowledged", {"message": "已确认，安排补录"}
        )
        assert acked["state"] == "Acknowledged"
        await session.commit()
        assigned = await trs.transition_incident(
            session, incident_id, "Assigned", {"message": "分派数据管家"}
        )
        assert assigned["state"] == "Assigned"
        await session.commit()
        resolved = await trs.transition_incident(
            session, incident_id, "Resolved", {"message": "源数据已补录，重跑通过"}
        )
        assert resolved["state"] == "Resolved"
        await session.commit()
        with pytest.raises(ValueError):
            await trs.transition_incident(session, incident_id, "Acknowledged", {})

        # 4.4 规则推理：PII 子树展开 + 术语层级闭包
        # 嵌套标签经分类树 CSV 通道导入（parent=PII.Salary → FQN PII.Salary.YearlyBonus）；
        # 规则根须为 tag 行（PII 是 classification 行，非 tag，传入 404）
        from ontology.entities import CLASSIFICATION_SPEC
        from ontology.services.entity.csv_service import entity_csv_service
        from ontology.services.rule.rule_inference_service import rule_inference_service

        tag_csv = "name,parent,displayName,description\nYearlyBonus,PII.Salary,年终奖,薪酬敏感-年终奖\n"
        tag_import = await entity_csv_service.import_csv(
            session, CLASSIFICATION_SPEC, "PII", tag_csv, dry_run=True
        )
        assert tag_import == {"dryRun": True, "created": 1, "updated": 0, "errors": []}
        await entity_csv_service.import_csv(session, CLASSIFICATION_SPEC, "PII", tag_csv)

        subtree = await rule_inference_service.apply(
            session, "tag-subtree-expansion", {"tagFqn": "PII.Salary"}
        )
        subtree_tags = [tag["tagFqn"] for tag in subtree["result"]["tags"]]
        assert subtree_tags == ["PII.Salary", "PII.Salary.YearlyBonus"]
        assert [tag["level"] for tag in subtree["result"]["tags"]] == [0, 1]
        closure = await rule_inference_service.apply(
            session,
            "term-hierarchy-closure",
            {"termFqn": "hr-domain.招聘管理", "direction": "descendants"},
        )
        closure_fqns = {item["termFqn"]: item["via"] for item in closure["result"]["descendants"]}
        assert closure_fqns["hr-domain.招聘管理.候选人漏斗"] == "parent-chain"
        assert closure_fqns["hr-domain.招聘管理.内推渠道"] == "parent-chain"
        assert closure["result"]["truncated"] is False

        # 4.5 术语审批：GlossaryApproval → status 同事务流转 Approved
        from ontology.schemas.collaboration.collaboration import TaskCreate, TaskResolve
        from ontology.services.collaboration.task_service import task_service

        task = await task_service.create_task(
            session,
            TaskCreate(
                type="GlossaryApproval",
                about="<#E::glossaryTerm::hr-domain.绩效管理>",
                assignees=[{"id": "steward-1"}],
            ),
            user_id="modeler-1",
        )
        resolved_task = await task_service.resolve_task(
            session,
            str(task.id),
            TaskResolve(resolutionType="Approved", comment="同意发布"),
            user_id="steward-1",
        )
        assert resolved_task.status == "Approved"
        term_row = await term_repo.get_by_fqn(session, "hr-domain.绩效管理")
        assert (term_row.payload or {}).get("status") == "Approved"
        await session.commit()

    # ==============================================================
    # 步骤⑤ 查询应用 + 业务指标分析报告（手册 §8/§9）
    # ==============================================================
    async with _session(engine) as session:
        from ontology.services.agent_tools import agent_tool_service as ats
        from ontology.services.insights.insights_kpi_service import (
            chart_aggregate,
            evaluate_kpis,
            latest_kpi_result,
            run_daily_snapshot,
        )
        from ontology.services.insights.insights_service import insights_service
        from ontology.services.search.search_service import search_service

        # 5.1 检索：术语与资产混检命中 + agent 工具面（inner 只读面同源服务）
        result = await search_service.search(session, "薪酬", limit=10)
        hit_names = {
            hit.get("fullyQualifiedName") or hit.get("name") for hit in result["data"]
        }
        assert any("薪酬" in str(name) for name in hit_names)
        agent = await ats.search_metadata(session, q="招聘", limit=5)
        assert agent["hits"]

        # 5.2 总览与快照：13 资产 / 34 术语（6 手工 + 24 hr-open + 3 包 + 1 CSV）
        overview = await insights_service.overview(session)
        assert overview["totalAssets"] == 13
        assert overview["glossaryTerms"] == 34
        snapshot = await run_daily_snapshot(session)
        assert snapshot["totalAssets"] == 13

        # 5.3 KPI：资产基线达成 / 术语覆盖未达成（双态）
        kpi_repo = EntityRepository(KPI_SPEC)
        await kpi_repo.create(
            session,
            name="hr-asset-baseline",
            payload={
                "displayName": "HR 资产登记基线",
                "metric": "totalAssets",
                "targetValue": 13,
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
        kpis = await kpi_repo.list_entities(session, limit=10)
        await evaluate_kpis(session)
        results = {kpi.name: await latest_kpi_result(session, str(kpi.id)) for kpi in kpis}
        assert results["hr-asset-baseline"]["value"] == 13.0
        assert results["hr-asset-baseline"]["metTarget"] is True
        assert results["hr-term-coverage"]["value"] == 34.0
        assert results["hr-term-coverage"]["metTarget"] is False

        # 5.4 图表聚合：按资产类型求和 → table=9
        chart = await chart_aggregate(
            session,
            {"chartType": "bar", "dimension": "assetsByType", "measure": "count"},
        )
        chart_map = {item["name"]: item["value"] for item in chart["series"]}
        assert chart_map["table"] == 9

        # 5.5 按域聚合业务指标分析报告（手册 §9 的数据底稿）
        metrics = await EntityRepository(METRIC_SPEC).list_entities(session, limit=50)
        domain_prefix = {
            "Recruiting": "recruiting_",
            "Compensation": "comp_",
            "Performance": "perf_",
        }
        report = {}
        for domain in DOMAIN_TABLES:
            items, total = await domain_service.list_assets(
                session, "domain", domain, limit=20
            )
            report[domain] = {
                "metrics": sorted(
                    m.name for m in metrics if m.name.startswith(domain_prefix[domain])
                ),
                "assetCount": len(items),
                "assets": sorted(item["fullyQualifiedName"] for item in items),
            }
        # 三域各 3 指标 / 3 资产
        for domain in DOMAIN_TABLES:
            assert len(report[domain]["metrics"]) == 3
            assert report[domain]["assetCount"] == 3
        assert report["Recruiting"]["metrics"] == [
            "recruiting_funnel_conversion_rate",
            "recruiting_offer_acceptance_rate",
            "recruiting_time_to_hire",
        ]
        # 质量结果：招聘 Failed（事件已 Resolved）、薪酬/绩效 Success
        # case fqn 按 OM 上游 setFullyQualifiedName 语义 = {entityLink 表 fqn}.{case 名}
        recruit_latest = await trs.latest_result(
            session, f"{FQN_JOB_APPS}.recruit_stage_note_not_null"
        )
        assert recruit_latest["status"] == "Failed"
        comp_latest = await trs.latest_result(session, f"{FQN_PAYROLL}.comp_amount_not_null")
        assert comp_latest["status"] == "Success"
        perf_latest = await trs.latest_result(session, f"{FQN_REVIEWS}.perf_review_rowcount")
        assert perf_latest["status"] == "Success"
        await session.commit()
