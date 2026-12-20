"""hr-open 内置包安装全链集成测试（真库）

根域层级树（24 术语 = 根 HR + 6 域根 + 17 概念，18 层级边/4 relatedTo，
name 英文/displayName 中文，FQN 四级如 hr-open.HR.Workforce.Employee）
+ HR人力资源类打标 + 术语挂表。

重点防回归：术语挂表写入**既有 terms** 的表资产——payload 浅拷贝后共享 list
append 会同步变异 ORM 内存态，赋值新旧值相等导致 payload 列不标记 dirty、
UPDATE 漏写（版本行却已记录）——预置 11 张带域术语引用的表资产后安装，
断言主表 payload 双挂落库。
"""

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from framework.database.interceptors.query import register_tenant_auto_filter
from framework.tenant.context import TenantContext

TENANT = "itest-hropen"
HR_PREFIX = "hr-pg.ai_platform.hr."

# 包 tables 键声明的 20 张目标表（与 glossary_pack_registry 同源）
TABLE_NAMES = (
    "employees", "employee_changes", "positions",
    "job_requisitions", "candidates", "interviews", "offers",
    "salary_items", "salary_bands", "payroll_runs", "payroll_entries",
    "perf_cycles", "perf_goals", "perf_reviews",
    "attendance_records", "leave_types", "leave_requests", "leave_balances",
    "approval_requests", "approval_actions",
)
# 前 11 张预置伪域术语引用（模拟 provision 挂载后形态，复现既有 terms 场景）
_PRESET_DOMAIN_TABLES = TABLE_NAMES[:11]

_MI_TABLES = {"service_entity", "service_entity_version", "ingestion_pipeline_entity", "ingestion_pipeline_entity_version", "om_pipeline_run"}

_CLEANUP_TABLES = (
    "entity_relation",
    "glossary_term_entity_version",
    "glossary_term_entity",
    "glossary_entity_version",
    "glossary_entity",
    "classification_entity_version",
    "classification_entity",
    "table_entity_version",
    "table_entity",
    "database_schema_entity_version",
    "database_schema_entity",
    "database_entity_version",
    "database_entity",
    "service_entity_version",
    "service_entity",
)


async def _cleanup(engine) -> None:
    async with engine.begin() as conn:
        for table in _CLEANUP_TABLES:
            await conn.execute(
                text(f"DELETE FROM {'metadata_ingestion' if table in _MI_TABLES else 'ontology'}.{table} WHERE tenant_id = '{TENANT}'")
            )


@pytest_asyncio.fixture()
async def hropen_env(postgres_engine, monkeypatch):
    register_tenant_auto_filter()
    from framework.database.events.tenant import register_tenant_events

    register_tenant_events()
    # 屏蔽实体写伴生的任务投递与事件发布（集成环境不消费）
    from ontology.listeners.services.queue import graph_projection_consumer
    from framework.entity import repository as er
    from ontology.services.search import embedding_service

    class _Stub:
        async def publish(self, *args, **kwargs):
            return None

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr(er, "event_publisher", _Stub())
    monkeypatch.setattr(embedding_service, "submit_embedding_task", _noop)
    monkeypatch.setattr(
        graph_projection_consumer, "submit_graph_projection_task", _noop
    )

    await _cleanup(postgres_engine)
    TenantContext.set_tenant_id(TENANT)

    # 模拟 provision 先行形态：HR人力资源类分类 + hr-pg 服务/库/schema + 20 表
    #（11 张带伪域术语引用）
    from ontology.entities import CLASSIFICATION_SPEC
    from ontology.services.asset.asset_service import asset_service
    from framework.entity.repository import EntityRepository
    from metadata_ingestion.services.service.service_service import service_service

    async with AsyncSession(postgres_engine) as session:
        await EntityRepository(CLASSIFICATION_SPEC).create(
            session,
            name="HR人力资源类",
            payload={"displayName": "HR 人力资源类"},
        )
        await service_service.create_service(
            "databaseService",
            session,
            {"name": "hr-pg", "serviceType": "Postgres", "description": "itest"},
        )
        await asset_service.create_asset(
            "database", session, {"name": "ai_platform", "parent": "hr-pg"}
        )
        await asset_service.create_asset(
            "databaseSchema", session, {"name": "hr", "parent": "hr-pg.ai_platform"}
        )
        for name in TABLE_NAMES:
            body: dict = {
                "name": name,
                "parent": "hr-pg.ai_platform.hr",
                "displayName": name,
            }
            if name in _PRESET_DOMAIN_TABLES:
                body["terms"] = [
                    {
                        "id": f"preset-{name}",
                        "type": "glossaryTerm",
                        "fullyQualifiedName": "hr-domain.招聘管理",
                        "displayName": "招聘管理",
                    }
                ]
            await asset_service.create_asset("table", session, body)
        await session.commit()

    yield
    await _cleanup(postgres_engine)
    TenantContext.clear()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_hropen_install_full_links(hropen_env, postgres_engine):
    """安装 hr-open：六域 FQN/relatedTo/打标/挂表，主表 payload 双挂为权威断言"""
    from ontology.services.glossary.glossary_pack_service import glossary_pack_service

    maker = async_sessionmaker(postgres_engine, expire_on_commit=False)
    async with maker() as session:
        result = await glossary_pack_service.install(session, "hr-open")
        assert result == {
            "glossary": "hr-open",
            "termsCreated": 24,
            "relationsCreated": 4,
        }
        await session.commit()

    f = f"tenant_id = '{TENANT}'"
    checks: list[tuple[str, str, int]] = [
        (
            "术语总数",
            f"SELECT count(*) FROM ontology.glossary_term_entity WHERE {f} AND fully_qualified_name LIKE 'hr-open.%'",
            24,
        ),
        (
            "深层 FQN+synonyms",
            f"SELECT count(*) FROM ontology.glossary_term_entity WHERE {f} AND fully_qualified_name = 'hr-open.HR.Compensation.SalaryItem' AND payload->>'synonyms' = '[]'",
            1,
        ),
        (
            "根术语",
            f"SELECT count(*) FROM ontology.glossary_term_entity WHERE {f} AND payload->'parent' IS NULL AND fully_qualified_name = 'hr-open.HR' AND payload->>'displayName' = 'HR 人力资源域'",
            1,
        ),
        (
            "六域根挂根域",
            f"SELECT count(*) FROM ontology.glossary_term_entity WHERE {f} AND payload->'parent'->>'fullyQualifiedName' = 'hr-open.HR' AND fully_qualified_name IN ('hr-open.HR.Workforce','hr-open.HR.Recruiting','hr-open.HR.Compensation','hr-open.HR.Performance','hr-open.HR.Attendance','hr-open.HR.Approval')",
            6,
        ),
        (
            "relatedTo 边",
            f"SELECT count(*) FROM ontology.entity_relation WHERE {f} AND relation='termRelation' AND edge_json->>'relationType'='relatedTo'",
            4,
        ),
        (
            "术语 tagOf 边",
            f"SELECT count(*) FROM ontology.entity_relation WHERE {f} AND relation='tagOf' AND from_id IN (SELECT id FROM ontology.glossary_term_entity WHERE {f} AND fully_qualified_name LIKE 'hr-open.%')",
            24,
        ),
        (
            "术语 payload tags",
            f"SELECT count(*) FROM ontology.glossary_term_entity WHERE {f} AND fully_qualified_name LIKE 'hr-open.%' AND payload->'tags'->0->>'tagFQN'='HR人力资源类'",
            24,
        ),
        (
            "概念挂载表数（主表）",
            f"SELECT count(*) FROM ontology.table_entity WHERE {f} AND fully_qualified_name LIKE 'hr-pg.ai_platform.hr.%' AND EXISTS (SELECT 1 FROM jsonb_array_elements(payload->'terms') r WHERE r->>'fullyQualifiedName' LIKE 'hr-open.%')",
            20,
        ),
        (
            "双挂表数（主表）",
            f"SELECT count(*) FROM ontology.table_entity WHERE {f} AND fully_qualified_name LIKE 'hr-pg.ai_platform.hr.%' AND EXISTS (SELECT 1 FROM jsonb_array_elements(payload->'terms') r WHERE r->>'fullyQualifiedName' LIKE 'hr-open.%') AND EXISTS (SELECT 1 FROM jsonb_array_elements(payload->'terms') r WHERE r->>'fullyQualifiedName' LIKE 'hr-domain.%')",
            11,
        ),
        (
            "预置引用保留（防共享 list 变异回归）",
            f"SELECT count(*) FROM ontology.table_entity WHERE {f} AND fully_qualified_name = 'hr-pg.ai_platform.hr.employees' AND EXISTS (SELECT 1 FROM jsonb_array_elements(payload->'terms') r WHERE r->>'fullyQualifiedName' = 'hr-domain.招聘管理')",
            1,
        ),
    ]
    async with postgres_engine.connect() as conn:
        for name, query, expected in checks:
            got = int((await conn.execute(text(query))).scalar_one())
            assert got == expected, f"{name}: got={got} expected={expected}"
