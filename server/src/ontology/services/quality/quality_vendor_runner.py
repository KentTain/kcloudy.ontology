"""质量用例 vendor 执行编排（C5 任务 6.1，design D7）

执行目标解析与套件前置装配留守本模块；vendor 进程内执行段已迁
metadata_ingestion/services/test_suite_executor.py（MI 底座化批 D2），
控制器经 MetadataIngestionClient.run_test_suite_workflow 调达
（bot PAT 解析收口 mi 侧，编排侧不碰凭证）。postgres 由内置执行器承接
（quality_execution_service 零改动）。
"""

from dataclasses import dataclass

from ontology.common.exceptions import EntityNotFoundError
from framework.entity.registry import get_entity_spec
from ontology.entities import ASSET_SPECS, TEST_CASE_SPEC, TEST_SUITE_SPEC
from ontology.services.quality import quality_service
from ontology.services.entity.entity_repository import EntityRepository

VENDOR_RUNNER_NAME = "ontology-vendor-runner"
MAX_FAILURES_REPORTED = 10


@dataclass
class VendorExecutionTarget:
    """vendor 执行目标：用例 -> 表 -> databaseService 解析结果"""

    case: object
    table: object
    service: object
    service_type: str
    table_fqn: str
    service_fqn: str


async def resolve_execution_target(session, entity_id: str) -> VendorExecutionTarget:
    """解析用例执行目标（控制器 404 语义沿用 EntityNotFoundError）"""
    case = await EntityRepository(TEST_CASE_SPEC).get_by_id(session, entity_id)
    if case is None:
        raise EntityNotFoundError(f"测试用例不存在: {entity_id}")
    payload = case.payload or {}
    entity_link = payload.get("entityLink")
    if not entity_link:
        raise ValueError("用例缺少 entityLink（执行器需挂载表资产）")
    entity_type, table_fqn = quality_service.parse_entity_link(entity_link)
    if entity_type != "table":
        raise ValueError(f"本执行器仅支持 table 用例（当前: {entity_type}）")
    table = await EntityRepository(ASSET_SPECS["table"]).get_by_fqn(session, table_fqn)
    if table is None:
        raise EntityNotFoundError(f"table 不存在: {table_fqn}")
    service_fqn = table_fqn.split(".")[0]
    service = await EntityRepository(get_entity_spec("databaseService")).get_by_fqn(
        session, service_fqn
    )
    if service is None:
        raise EntityNotFoundError(f"databaseService 不存在: {service_fqn}")
    service_type = str((service.payload or {}).get("serviceType") or "").lower()
    if not service_type:
        raise ValueError(f"databaseService 缺少 serviceType: {service_fqn}")
    return VendorExecutionTarget(
        case=case,
        table=table,
        service=service,
        service_type=service_type,
        table_fqn=table_fqn,
        service_fqn=service_fqn,
    )


async def ensure_suite_linkage(session, target: VendorExecutionTarget) -> dict:
    """basic 套件幂等创建 + table payload.testSuite 引用回填（vendor 源拾取依据）"""
    suite_fqn = f"{target.table_fqn}.testSuite"
    await quality_service.quality_service.create_basic_test_suite(
        session, {"name": suite_fqn, "basicEntityReference": target.table_fqn}
    )
    suite = await EntityRepository(TEST_SUITE_SPEC).get_by_fqn(session, suite_fqn)
    if suite is None:
        raise EntityNotFoundError(f"测试套件创建失败: {suite_fqn}")
    suite_ref = {"id": str(suite.id), "type": "testSuite", "name": suite.name}
    payload = dict(target.table.payload or {})
    if payload.get("testSuite") != suite_ref:
        payload["testSuite"] = suite_ref
        await EntityRepository(ASSET_SPECS["table"]).update_entity(
            session, target.table.id, payload=payload
        )
    return suite_ref
