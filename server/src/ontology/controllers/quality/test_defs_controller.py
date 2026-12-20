"""质量定义库与 incident 域端点（三期 4.2-4.5；C4 套件双形态）

testDefinition CRUD 12 由实体引擎工厂承载（testDefinitions collection，含
种子迁移）；本路由承载 TestCaseResult 存储面 6 条、incident 状态机 6 条、
维度结果 2 条、testCase 定义引用展开 2 条、basic 套件创建与 logical 挂摘
4 条、套件列用例 1 条（C4）。
挂载先于 testSuites/testCases 工厂路由（贪婪 /name/{fqn:path} 吞子路径）。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.common.response import ApiResponse
from framework.database.dependencies import get_db_session
from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.common.paging import build_paging, decode_cursor
from ontology.controllers.entity.entity_controller_factory import _list_with_total
from ontology.entities import (
    ASSET_SPECS,
    TEST_CASE_SPEC,
    TEST_DEFINITION_SPEC,
    TEST_SUITE_SPEC,
)
from ontology.models.quality import TestCaseEntity as CaseEntityModel
from ontology.services.quality import test_result_service as trs
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.quality.quality_service import parse_entity_link, quality_service, suite_case_condition

router = APIRouter()


def _400(error: Exception):
    raise HTTPException(status_code=400, detail=str(error)) from error


def _404(error: Exception):
    raise HTTPException(status_code=404, detail=str(error)) from error

STORAGE_PLANE_NOTE = {"semantic": "storage-plane", "note": "结果存储面：写入方为执行器或外部 runner，系统不内置执行"}

VENDOR_SINK_TESTER = "vendor-metadata-rest-sink"

# —— C5 vendor 契约读面（/dataQuality 前缀） ——
# vendored ometa 读取面按 OM 2.x 实体模型严格 model_validate（extra=forbid、
# EntityReference id 必填、testPlatforms/enum 大小写契约），平台原生 payload
# 直出不满足；此 router 只服务 vendor 链（先于 test_defs/工厂别名注册）。
data_quality_contract_router = APIRouter()

_VENDOR_TEST_PLATFORMS = ["OpenMetadata"]
# OM DataType 常用子集：seed 定义未存 supportedDataTypes 时给 COLUMN 定义
# 补契约面（vendor filter_incompatible 按 `column.dataType in supportedDataTypes` 判定）
_VENDOR_COLUMN_DATA_TYPES = [
    "NUMBER", "TINYINT", "SMALLINT", "INT", "BIGINT", "BYTEINT", "FLOAT",
    "DOUBLE", "DECIMAL", "NUMERIC", "TIMESTAMP", "TIMESTAMPZ", "DATE",
    "DATETIME", "STRING", "MEDIUMTEXT", "TEXT", "CHAR", "VARCHAR", "BOOLEAN",
]


def _param_values_list(params) -> list[dict]:
    """平台 parameterValues（dict 或 list）→ OM 契约列表形态（值一律字符串）"""
    if isinstance(params, dict):
        return [{"name": k, "value": str(v)} for k, v in params.items()]
    if isinstance(params, list):
        return [
            {"name": str(p.get("name")), "value": str(p.get("value"))}
            for p in params
            if isinstance(p, dict) and p.get("name") is not None
        ]
    return []


async def _definition_ref(session, name: str) -> dict | None:
    from ontology.entities import TEST_DEFINITION_SPEC

    definition = await EntityRepository(TEST_DEFINITION_SPEC).get_by_fqn(session, name)
    if definition is None:
        return None
    return {
        "id": definition.id,
        "type": "testDefinition",
        "name": definition.name,
        "fullyQualifiedName": definition.fully_qualified_name,
    }


async def _resolve_suite_ref(session, case_payload: dict) -> dict | None:
    """用例所属 basic 套件引用：payload.testSuite 优先，basic 套件 FQN 推导兜底"""
    ref = case_payload.get("testSuite")
    if isinstance(ref, dict) and ref.get("id"):
        return ref
    entity_link = str(case_payload.get("entityLink") or "")
    try:
        _entity_type, table_fqn = parse_entity_link(entity_link)
    except EntityNotFoundError:
        return None
    suite = await EntityRepository(TEST_SUITE_SPEC).get_by_fqn(
        session, f"{table_fqn}.testSuite"
    )
    if suite is None:
        return None
    return {
        "id": suite.id,
        "type": "testSuite",
        "name": suite.name,
        "fullyQualifiedName": suite.fully_qualified_name,
    }


async def _case_to_vendor_contract(session, case, suite=None) -> dict:
    payload = case.payload or {}
    definition_ref = await _definition_ref(session, str(payload.get("testDefinition") or ""))
    suite_ref = (
        {
            "id": suite.id,
            "type": "testSuite",
            "name": suite.name,
            "fullyQualifiedName": suite.fully_qualified_name,
        }
        if suite is not None
        else await _resolve_suite_ref(session, payload)
    )
    try:
        _link_type, entity_fqn = parse_entity_link(
            str(payload.get("entityLink") or "")
        )
    except EntityNotFoundError:
        entity_fqn = None
    summary = payload.get("testCaseResultSummary") or {}
    result = {
        "id": case.id,
        "name": case.name,
        "fullyQualifiedName": case.fully_qualified_name,
        "version": float(case.version),
        "deleted": case.deleted,
        "entityLink": str(payload.get("entityLink") or ""),
        "parameterValues": _param_values_list(payload.get("parameterValues")),
    }
    if entity_fqn:
        result["entityFQN"] = entity_fqn
    if definition_ref:
        result["testDefinition"] = definition_ref
    if suite_ref:
        result["testSuite"] = suite_ref
    if summary.get("status") in trs.VALID_TEST_CASE_STATUSES:
        result["testCaseStatus"] = summary["status"]
    return result


@data_quality_contract_router.get("/testCases")
async def list_test_cases_vendor_contract(
    session: AsyncSession = Depends(get_db_session),
    testSuiteId: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    after: str | None = Query(None),
    include: str | None = Query(None),
    fields: str | None = Query(None),
):
    """OM TestCase 列表契约（vendored TestSuiteSource 以 testSuiteId 拉套件用例）"""
    if isinstance(after, str) and after:
        offset = decode_cursor(after)
    suite = None
    if testSuiteId:
        suite = await EntityRepository(TEST_SUITE_SPEC).get_by_id(session, testSuiteId)
        if suite is None:
            _404(EntityNotFoundError(f"测试套件不存在: {testSuiteId}"))
    include_deleted = include in ("deleted", "all")
    try:
        if suite is not None:
            entities, total = await _list_cases_of_suite(
                session, testSuiteId, limit, offset, include_deleted
            )
        else:
            entities, total = await _list_with_total(
                EntityRepository(TEST_CASE_SPEC), session, limit, offset, include_deleted
            )
    except EntityNotFoundError as error:
        _404(error)
    return {
        "data": [
            await _case_to_vendor_contract(session, entity, suite) for entity in entities
        ],
        "paging": build_paging(offset=offset, limit=limit, total=total),
    }


@data_quality_contract_router.get("/testSuites/{suite_id}")
async def get_test_suite_vendor_contract(
    suite_id: str, session: AsyncSession = Depends(get_db_session)
):
    """OM TestSuite 契约：basicEntityReference 由存储的实体 FQN 富化为引用"""
    suite = await EntityRepository(TEST_SUITE_SPEC).get_by_id(session, suite_id)
    if suite is None:
        _404(EntityNotFoundError(f"测试套件不存在: {suite_id}"))
    payload = suite.payload or {}
    basic_ref = payload.get("basicEntityReference")
    if isinstance(basic_ref, str):
        table = await EntityRepository(ASSET_SPECS["table"]).get_by_fqn(session, basic_ref)
        basic_ref = (
            {
                "id": table.id,
                "type": "table",
                "name": table.name,
                "fullyQualifiedName": table.fully_qualified_name,
            }
            if table is not None
            else None
        )
    return {
        "id": suite.id,
        "name": suite.name,
        "fullyQualifiedName": suite.fully_qualified_name,
        "version": float(suite.version),
        "deleted": suite.deleted,
        "basic": True,
        "basicEntityReference": basic_ref,
    }


def _definition_contract_body(definition) -> dict:
    """OM TestDefinition 契约形态：testPlatforms 必填、entityType 大写枚举、validatorClass"""
    payload = dict(definition.payload or {})
    entity_type = str(payload.get("entityType") or "TABLE").upper()
    if entity_type not in ("TABLE", "COLUMN"):
        entity_type = "TABLE"
    # vendor ValidatorBuilder 以 validatorClass 动态导入 validations 目录内的
    # validator 类；平台定义未存该字段时按 OM 命名约定推导（首字母大写 + Validator）
    validator_class = payload.get("validatorClass")
    if not validator_class:
        validator_class = f"{definition.name[:1].upper()}{definition.name[1:]}Validator"
    result: dict = {
        "id": definition.id,
        "name": definition.name,
        "fullyQualifiedName": definition.fully_qualified_name,
        "version": float(definition.version),
        "deleted": definition.deleted,
        "entityType": entity_type,
        "testPlatforms": payload.get("testPlatforms") or _VENDOR_TEST_PLATFORMS,
        "parameterDefinition": payload.get("parameterDefinition") or [],
        "validatorClass": validator_class,
    }
    if payload.get("displayName"):
        result["displayName"] = payload["displayName"]
    if payload.get("description"):
        result["description"] = payload["description"]
    if entity_type == "COLUMN":
        result["supportedDataTypes"] = (
            payload.get("supportedDataTypes") or _VENDOR_COLUMN_DATA_TYPES
        )
    return result


@data_quality_contract_router.get("/testDefinitions/name/{definition_fqn:path}")
async def get_test_definition_by_name_vendor_contract(
    definition_fqn: str, session: AsyncSession = Depends(get_db_session)
):
    """按名读取面（vendor validator builder 走 get_by_name 取定义）"""
    definition = await EntityRepository(TEST_DEFINITION_SPEC).get_by_fqn(
        session, definition_fqn
    )
    if definition is None:
        _404(EntityNotFoundError(f"测试定义不存在: {definition_fqn}"))
    return _definition_contract_body(definition)


@data_quality_contract_router.get("/testDefinitions/{definition_id}")
async def get_test_definition_vendor_contract(
    definition_id: str, session: AsyncSession = Depends(get_db_session)
):
    """按 id 读取面（vendor filter_for_om_test_cases 走 get_by_id 取定义）"""
    definition = await EntityRepository(TEST_DEFINITION_SPEC).get_by_id(
        session, definition_id
    )
    if definition is None:
        _404(EntityNotFoundError(f"测试定义不存在: {definition_id}"))
    return _definition_contract_body(definition)


@router.get("/testCases/name/{case_fqn:path}/definition")
async def get_definition_by_fqn(case_fqn: str, session: AsyncSession = Depends(get_db_session)):
    case = await trs.require_case_by_fqn(session, case_fqn)
    return ApiResponse.success(data=await trs.get_case_definition(session, case))


@router.get("/testCases/{entity_id}/definition")
async def get_definition_by_id(entity_id: str, session: AsyncSession = Depends(get_db_session)):
    from ontology.entities import TEST_CASE_SPEC
    from ontology.services.entity.entity_repository import EntityRepository

    case = await EntityRepository(TEST_CASE_SPEC).get_by_id(session, entity_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"测试用例不存在: {entity_id}")
    return ApiResponse.success(data=await trs.get_case_definition(session, case))


# —— TestCaseResult 存储面（6 条 + C5 vendor 回写 2 条） ——
# 贪婪 path 参数会吞子路径：latest 必须先于同前缀路由注册


@router.post("/dataQuality/testCases/testCaseResults/{case_fqn:path}")
@router.post("/testCases/{case_fqn}/testCaseResult")
async def add_test_case_result(
    case_fqn: str, body: dict, session: AsyncSession = Depends(get_db_session)
):
    """OM CreateTestCaseResult 契约写入（C5 任务 6.2）

    主路径 /dataQuality/testCases/testCaseResults/{fqn} 为 vendored ometa
    add_test_case_results 的回写端点（vendor ROUTES 权威）；/testCases/{fqn}/testCaseResult
    为同 handler 别名。转 test_result_service.put_result 唯一入口，副作用链
    （incident/失败样本/用例状态摘要）同事务自动生效。响应为 OM 裸实体形态
    （无 code/data 包装，vendor client 按实体契约解析）。
    """
    try:
        result = await trs.put_result(
            session, case_fqn, {**body, "tester": body.get("tester") or VENDOR_SINK_TESTER}
        )
    except ValueError as error:
        _400(error)
    except EntityNotFoundError as error:
        _404(error)
    await session.commit()
    return result


@router.put("/testCases/name/{case_fqn:path}/testCaseResult")
async def put_result(case_fqn: str, body: dict, session: AsyncSession = Depends(get_db_session)):
    try:
        result = await trs.put_result(session, case_fqn, body)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    await session.commit()
    return ApiResponse.success(data={**result, **STORAGE_PLANE_NOTE})


@router.get("/testCases/name/{case_fqn:path}/testCaseResult/latest")
async def latest_result(case_fqn: str, session: AsyncSession = Depends(get_db_session)):
    result = await trs.latest_result(session, case_fqn)
    return ApiResponse.success(data={**STORAGE_PLANE_NOTE, "result": result})


@router.get("/testCases/name/{case_fqn:path}/testCaseResult")
async def list_results(
    case_fqn: str,
    startTs: str | None = None,
    endTs: str | None = None,
    limit: int = 100,
    session: AsyncSession = Depends(get_db_session),
):
    rows = await trs.list_results(
        session,
        case_fqn,
        start_ts=trs._parse_timestamp(startTs) if startTs else None,
        end_ts=trs._parse_timestamp(endTs) if endTs else None,
        limit=limit,
    )
    return ApiResponse.success(data={**STORAGE_PLANE_NOTE, "results": rows, "count": len(rows)})


@router.get("/testCases/name/{case_fqn:path}/testCaseResult/{timestamp}")
async def get_result(
    case_fqn: str, timestamp: str, session: AsyncSession = Depends(get_db_session)
):
    try:
        result = await trs.get_result(session, case_fqn, timestamp)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return ApiResponse.success(data={**result, **STORAGE_PLANE_NOTE})


@router.put("/testCases/name/{case_fqn:path}/testCaseResult/{timestamp}")
async def update_result(
    case_fqn: str, timestamp: str, body: dict, session: AsyncSession = Depends(get_db_session)
):
    try:
        result = await trs.update_result(session, case_fqn, timestamp, body)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    await session.commit()
    return ApiResponse.success(data={**result, **STORAGE_PLANE_NOTE})


@router.delete("/testCases/name/{case_fqn:path}/testCaseResult/{timestamp}")
async def delete_result(
    case_fqn: str, timestamp: str, session: AsyncSession = Depends(get_db_session)
):
    try:
        deleted = await trs.delete_result(session, case_fqn, timestamp)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    await session.commit()
    return ApiResponse.success(data={"deleted": deleted})


# —— incident 状态机（6 条） ——


def _handle_invalid(error: Exception):
    raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/testCases/resolutionStatus")
async def create_incident(body: dict, session: AsyncSession = Depends(get_db_session)):
    try:
        incident = await trs.create_incident(session, body)
    except (ValueError, EntityNotFoundError) as error:
        _handle_invalid(error)
    await session.commit()
    return ApiResponse.success(data=incident)


@router.get("/testCases/resolutionStatus")
async def list_incidents(
    limit: int = 50,
    offset: int = 0,
    state: str | None = None,
    session: AsyncSession = Depends(get_db_session),
):
    rows = await trs.list_incidents(session, limit=limit, offset=offset, state=state)
    return ApiResponse.success(data={"incidents": rows, "count": len(rows)})


@router.get("/testCases/resolutionStatus/{state_id}")
async def get_incident(state_id: str, session: AsyncSession = Depends(get_db_session)):
    try:
        rows = await trs.get_incident(session, state_id)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return ApiResponse.success(data={"stateId": state_id, "timeline": rows})


@router.put("/testCases/resolutionStatus/{state_id}/ack")
async def ack_incident(
    state_id: str, body: dict | None = None, session: AsyncSession = Depends(get_db_session)
):
    return await _transition(state_id, "Acknowledged", body or {}, session)


@router.put("/testCases/resolutionStatus/{state_id}/assign")
async def assign_incident(
    state_id: str, body: dict | None = None, session: AsyncSession = Depends(get_db_session)
):
    return await _transition(state_id, "Assigned", body or {}, session)


@router.put("/testCases/resolutionStatus/{state_id}/resolve")
async def resolve_incident(
    state_id: str, body: dict | None = None, session: AsyncSession = Depends(get_db_session)
):
    return await _transition(state_id, "Resolved", body or {}, session)


async def _transition(
    state_id: str, target: str, body: dict, session: AsyncSession
):
    try:
        incident = await trs.transition_incident(session, state_id, target, body)
    except ValueError as error:
        _handle_invalid(error)
    except EntityNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    await session.commit()
    return ApiResponse.success(data=incident)


# —— 维度结果（2 条，读取面） ——


@router.get("/testCases/name/{case_fqn:path}/dimensionResult/latest")
async def latest_dimension_results(
    case_fqn: str, session: AsyncSession = Depends(get_db_session)
):
    rows = await trs.latest_dimension_results(session, case_fqn)
    return ApiResponse.success(data={"results": rows, "count": len(rows)})


@router.get("/testCases/name/{case_fqn:path}/dimensionResult")
async def list_dimension_results(
    case_fqn: str, session: AsyncSession = Depends(get_db_session)
):
    rows = await trs.list_dimension_results(session, case_fqn)
    return ApiResponse.success(data={"results": rows, "count": len(rows)})


# —— 套件双形态与 logical 挂摘（C4，design D3） ——


@router.get("/testSuites/executionSummary")
async def get_execution_summary(
    testSuiteId: str = Query(...), session: AsyncSession = Depends(get_db_session)
):
    """套件执行摘要（design D4）：每用例最新结果读时聚合五计数，不落库"""
    suite = await EntityRepository(TEST_SUITE_SPEC).get_by_id(session, testSuiteId)
    if suite is None:
        _404(EntityNotFoundError(f"测试套件不存在: {testSuiteId}"))
    return ApiResponse.success(data=await trs.execution_summary(session, suite))


@router.post("/testSuites/basic")
async def create_basic_test_suite(body: dict, session: AsyncSession = Depends(get_db_session)):
    """basic 套件：FQN={实体FQN}.testSuite，重复创建幂等返回既有"""
    try:
        suite = await quality_service.create_basic_test_suite(session, body)
    except (ValueError, EntityValidationError) as error:
        _400(error)
    except EntityNotFoundError as error:
        _404(error)
    await session.commit()
    return ApiResponse.success(data=entity_to_om_dict(suite))


async def _mount_logical(body: dict, session: AsyncSession) -> dict:
    try:
        cases = await quality_service.mount_logical_test_cases(
            session,
            str(body.get("testSuiteId") or ""),
            list(body.get("testCaseIds") or []),
        )
    except (ValueError, EntityValidationError) as error:
        _400(error)
    except EntityNotFoundError as error:
        _404(error)
    await session.commit()
    return ApiResponse.success(
        data={
            "testSuiteId": body.get("testSuiteId"),
            "mounted": len(cases),
            "testCases": [entity_to_om_dict(case) for case in cases],
        }
    )


@router.put("/testCases/logicalTestCases/bulk")
async def mount_logical_test_cases_bulk(
    body: dict, session: AsyncSession = Depends(get_db_session)
):
    return await _mount_logical(body, session)


@router.put("/testCases/logicalTestCases")
async def mount_logical_test_cases_legacy(
    body: dict, session: AsyncSession = Depends(get_db_session)
):
    return await _mount_logical(body, session)


@router.delete("/testCases/logicalTestCases/{testSuiteId}/{case_id}")
async def unmount_logical_test_case(
    testSuiteId: str, case_id: str, session: AsyncSession = Depends(get_db_session)
):
    try:
        case = await quality_service.unmount_logical_test_case(session, testSuiteId, case_id)
    except EntityNotFoundError as error:
        _404(error)
    await session.commit()
    return ApiResponse.success(data=entity_to_om_dict(case))


async def _list_cases_of_suite(
    session: AsyncSession,
    test_suite_id: str,
    limit: int,
    offset: int,
    include_deleted: bool,
) -> tuple[list, int]:
    """套件成员用例（design D3 双形态判定）：basic=entityLink 匹配 / logical=payload.testSuite"""
    suite = await EntityRepository(TEST_SUITE_SPEC).get_by_id(session, test_suite_id)
    if suite is None:
        raise EntityNotFoundError(f"测试套件不存在: {test_suite_id}")
    condition = suite_case_condition(suite)
    query = select(CaseEntityModel).where(condition)
    count_query = select(func.count()).select_from(CaseEntityModel).where(condition)
    if not include_deleted:
        query = query.where(CaseEntityModel.deleted.is_(False))
        count_query = count_query.where(CaseEntityModel.deleted.is_(False))
    total = (await session.execute(count_query)).scalar_one()
    rows = (
        await session.execute(
            query.order_by(CaseEntityModel.name.asc()).offset(offset).limit(limit)
        )
    ).scalars().all()
    return list(rows), total


@router.get("/testCases")
async def list_test_cases(
    session: AsyncSession = Depends(get_db_session),
    testSuiteId: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    after: str | None = Query(None),
    include: str | None = Query(None),
    fields: str | None = Query(None),
):
    """套件列用例；无 testSuiteId 时契约与实体工厂列表一致（本路由先注册）"""
    include_deleted = include in ("deleted", "all")
    if after:
        offset = decode_cursor(after)
    expanded = {f.strip() for f in fields.split(",") if f.strip()} if fields else None
    try:
        if testSuiteId is None:
            entities, total = await _list_with_total(
                EntityRepository(TEST_CASE_SPEC), session, limit, offset, include_deleted
            )
        else:
            entities, total = await _list_cases_of_suite(
                session, testSuiteId, limit, offset, include_deleted
            )
    except EntityNotFoundError as error:
        _404(error)
    return {
        "data": [entity_to_om_dict(entity, fields=expanded) for entity in entities],
        "paging": build_paging(offset=offset, limit=limit, total=total),
    }
