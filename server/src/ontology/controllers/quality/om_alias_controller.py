"""可观测域 OM 形态别名层（批4 Q1/Q2：Alon 前端 /dataQuality/* 消费面）

- GET/POST /dataQuality/testCases[/search/list]、DELETE by-fqn：用例面
- GET/POST /dataQuality/testSuites[/search/list]、logicalTestCases 族：套件面
- GET/POST/PATCH/DELETE /dataQuality/testDefinitions[...]：定义面（工厂别名）
- GET /dataQuality/testSuites/dataQualityReport：看板聚合（terms/cardinality，
  支持 status 过滤与 mustNot exists dataQualityDimension，其余 ES 过滤忽略——登记）
- /dataQuality/testCases/testCaseIncidentStatus 族（Q2）：incident 列表/详情/
  创建/PATCH（severity 以流转消息近似，登记）

挂载次序：/dataQuality/* 与既有 data_quality_contract_router（同前缀）无路径
交集；单段贪婪仅存在于工厂 /{collection}/{entity_id}——本控制器不走该形态。
"""

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import ORJSONResponse

from iam.dependencies import require_permission
from sqlalchemy import and_, func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.database.dependencies import get_db_session
from ontology.common.exceptions import EntityNotFoundError
from ontology.common.paging import build_paging
from ontology.controllers.entity.entity_controller_factory import _run
from ontology.entities import TEST_CASE_SPEC, TEST_DEFINITION_SPEC, TEST_SUITE_SPEC
from ontology.models.quality import OmIncidentStatus, OmTestCaseResult
from ontology.services.entity.entity_repository import EntityRepository
from ontology.services.entity.entity_serializer import entity_to_om_dict
from ontology.services.quality import test_result_service
from ontology.services.quality.quality_service import quality_service, suite_case_condition

router = APIRouter()


def _400(error: Exception):
    raise HTTPException(status_code=400, detail=str(error)) from error


def _404(error: Exception):
    raise HTTPException(status_code=404, detail=str(error)) from error


# ------------------------------------------------------------------
# 用例面（Q1）
# ------------------------------------------------------------------


async def _list_cases(
    session: AsyncSession, *, limit: int, offset: int, test_suite_id: str | None
) -> dict:
    repository = EntityRepository(TEST_CASE_SPEC)
    conditions = [TEST_CASE_SPEC.model.deleted.is_(False)]
    if test_suite_id:
        conditions.append(suite_case_condition(test_suite_id))
    rows = (
        (
            await session.execute(
                select(TEST_CASE_SPEC.model)
                .where(*conditions)
                .order_by(TEST_CASE_SPEC.model.name)
                .offset(offset)
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    total = (
        await session.execute(
            select(func.count())
            .select_from(TEST_CASE_SPEC.model)
            .where(*conditions)
        )
    ).scalar_one()
    return {
        "data": [entity_to_om_dict(row) for row in rows],
        "paging": build_paging(offset=offset, limit=limit, total=int(total)),
    }


@router.get("/dataQuality/testCases/search/list", response_class=ORJSONResponse)
async def search_list_test_cases(
    session: AsyncSession = Depends(get_db_session),
    fields: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    testSuiteId: str | None = Query(None),
    _perm: None = Depends(require_permission("ontology:quality:read")),
):
    return await _list_cases(
        session, limit=limit, offset=offset, test_suite_id=testSuiteId
    )


@router.post("/dataQuality/testCases", response_class=ORJSONResponse)
async def create_test_case_om(
    body: dict = Body(...), session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    try:
        case = await _run(lambda: quality_service.create_test_case(session, body))
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    return entity_to_om_dict(case)


@router.put("/dataQuality/testCases", response_class=ORJSONResponse)
async def upsert_test_case_om(
    body: dict = Body(...), session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    """vendor create_or_update 写面（ometa PUT /dataQuality/testCases，dbt 管线）"""
    try:
        case = await _run(lambda: quality_service.upsert_test_case(session, body))
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    return entity_to_om_dict(case)


@router.get("/dataQuality/testCases/name/{case_fqn:path}", response_class=ORJSONResponse)
async def get_test_case_by_name_om(
    case_fqn: str,
    session: AsyncSession = Depends(get_db_session),
    fields: str | None = Query(None),
    _perm: None = Depends(require_permission("ontology:quality:read")),
):
    """vendor get_by_name 读面（dbt 复跑按 {tableFQN}.{caseName} 查既有用例）"""
    case = await EntityRepository(TEST_CASE_SPEC).get_by_fqn(session, case_fqn)
    if case is None:
        raise HTTPException(status_code=404, detail=f"测试用例不存在: {case_fqn}")
    return entity_to_om_dict(case)


@router.delete("/dataQuality/testCases/name/{case_fqn:path}")
async def delete_test_case_by_fqn(
    case_fqn: str, session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    repository = EntityRepository(TEST_CASE_SPEC)
    entity = await repository.get_by_fqn(session, case_fqn)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"测试用例不存在: {case_fqn}")
    await repository.delete(session, entity)
    return {"deleted": True}


# ------------------------------------------------------------------
# 套件面（Q1）
# ------------------------------------------------------------------


@router.get("/dataQuality/testSuites/search/list", response_class=ORJSONResponse)
async def search_list_test_suites(
    session: AsyncSession = Depends(get_db_session),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    _perm: None = Depends(require_permission("ontology:quality:read")),
):
    repository = EntityRepository(TEST_SUITE_SPEC)
    rows = (
        (
            await session.execute(
                select(TEST_SUITE_SPEC.model)
                .where(TEST_SUITE_SPEC.model.deleted.is_(False))
                .order_by(TEST_SUITE_SPEC.model.name)
                .offset(offset)
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    total = (
        await session.execute(
            select(func.count())
            .select_from(TEST_SUITE_SPEC.model)
            .where(TEST_SUITE_SPEC.model.deleted.is_(False))
        )
    ).scalar_one()
    return {
        "data": [entity_to_om_dict(row) for row in rows],
        "paging": build_paging(offset=offset, limit=limit, total=int(total)),
    }


@router.post("/dataQuality/testSuites", response_class=ORJSONResponse)
async def create_test_suite_om(
    body: dict = Body(...), session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    try:
        suite = await _run(lambda: quality_service.create_test_suite(session, body))
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    return entity_to_om_dict(suite)


@router.put("/dataQuality/testSuites/executable", response_class=ORJSONResponse)
async def upsert_executable_test_suite_om(
    body: dict = Body(...), session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    """vendor create_or_update_executable_test_suite 写面（basic 套件幂等
    get-or-create，质量工作流 bulkSink 消费）"""
    try:
        suite = await _run(lambda: quality_service.create_basic_test_suite(session, body))
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    return entity_to_om_dict(suite)


@router.put("/dataQuality/testCases/logicalTestCases/bulk", response_class=ORJSONResponse)
async def mount_logical_cases_om(
    body: dict = Body(...), session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    """逻辑套件批量挂载：selection.ids 直选或 selection.filter 检索解析
    （OM 2.0.7 filter 语义：解析集合=挂载集合，排除项剔除、原子生效）"""
    selection = body.get("selection") or {}
    ids = selection.get("ids")
    case_filter = selection.get("filter")
    if not ids and not case_filter:
        raise HTTPException(status_code=400, detail="selection 须含 ids 或 filter")
    try:
        if ids:
            result = await _run(
                lambda: quality_service.mount_logical_test_cases(
                    session,
                    suite_id=body.get("testSuiteId"),
                    case_ids=ids,
                )
            )
        else:
            cases = await _run(
                lambda: quality_service.resolve_filter_test_cases(session, case_filter)
            )
            result = await _run(
                lambda: quality_service.mount_logical_test_cases(
                    session,
                    suite_id=body.get("testSuiteId"),
                    case_ids=[case.id for case in cases],
                )
            )
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    return result


@router.delete(
    "/dataQuality/testCases/logicalTestCases/{test_suite_id}/{case_id}"
)
async def unmount_logical_case_om(
    test_suite_id: str,
    case_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    try:
        await _run(
            lambda: quality_service.unmount_logical_test_case(session, test_suite_id, case_id)
        )
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    return {"deleted": True}


# ------------------------------------------------------------------
# 定义面（Q1：工厂别名；by-name 读走既有 data_quality_contract_router vendor 面）
# ------------------------------------------------------------------


@router.get("/dataQuality/testDefinitions", response_class=ORJSONResponse)
async def list_test_definitions_om(
    session: AsyncSession = Depends(get_db_session),
    limit: int = Query(10, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    _perm: None = Depends(require_permission("ontology:quality:read")),
):
    repository = EntityRepository(TEST_DEFINITION_SPEC)
    rows = (
        (
            await session.execute(
                select(TEST_DEFINITION_SPEC.model)
                .where(TEST_DEFINITION_SPEC.model.deleted.is_(False))
                .order_by(TEST_DEFINITION_SPEC.model.name)
                .offset(offset)
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    total = (
        await session.execute(
            select(func.count())
            .select_from(TEST_DEFINITION_SPEC.model)
            .where(TEST_DEFINITION_SPEC.model.deleted.is_(False))
        )
    ).scalar_one()
    return {
        "data": [entity_to_om_dict(row) for row in rows],
        "paging": build_paging(offset=offset, limit=limit, total=int(total)),
    }


@router.post("/dataQuality/testDefinitions", response_class=ORJSONResponse)
async def create_test_definition_om(
    body: dict = Body(...), session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    repository = EntityRepository(TEST_DEFINITION_SPEC)
    name = str(body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name 必填")
    try:
        entity = await _run(
            lambda: repository.create(
                session, name=name, payload=body, fully_qualified_name=body.get("fullyQualifiedName")
            )
        )
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    return entity_to_om_dict(entity)


@router.put("/dataQuality/testDefinitions", response_class=ORJSONResponse)
async def upsert_test_definition_om(
    body: dict = Body(...), session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:quality:write")),
):
    """vendor create_or_update 写面（ometa PUT /dataQuality/testDefinitions，
    dbt 管线按 name 幂等建定义；根级实体 FQN=name）"""
    repository = EntityRepository(TEST_DEFINITION_SPEC)
    name = str(body.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name 必填")
    try:
        entity = await _run(lambda: repository.get_by_fqn(session, name))

        def _upsert():
            if entity is not None:
                payload = {
                    k: v for k, v in body.items() if k not in ("name", "fullyQualifiedName")
                }
                return repository.update_entity(session, entity.id, payload=payload)
            return repository.create(
                session,
                name=name,
                payload=body,
                fully_qualified_name=body.get("fullyQualifiedName"),
            )

        result = await _run(_upsert)
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    return entity_to_om_dict(result)


# ------------------------------------------------------------------
# 看板聚合（Q1：dataQualityReport）
# ------------------------------------------------------------------


def _parse_aggregation_query(raw: str | None) -> list[dict]:
    """OM aggregationQuery 串解析：'bucketName=x:aggType=terms:field=y' 多段

    段内允许内联 & 选项（Alon 串形态：field=timestamp&calendar_interval=day），
    剥离为独立键，避免污染 field 值。
    """
    buckets = []
    for chunk in (raw or "").split(","):
        spec: dict = {}
        for part in chunk.split(":"):
            if "=" not in part:
                continue
            key, _, value = part.partition("=")
            value = value.strip()
            if "&" in value:
                head, *extras = value.split("&")
                value = head
                for extra in extras:
                    extra_key, _, extra_value = extra.partition("=")
                    if extra_key.strip():
                        spec[extra_key.strip()] = extra_value.strip()
            spec[key.strip()] = value
        if spec.get("field"):
            buckets.append(spec)
    return buckets


def _parse_report_q(q: str | None) -> tuple[list[str], bool]:
    """buildReportQuery 的 ES bool 串 → (status 过滤值, mustNot exists dimension)"""
    statuses: list[str] = []
    no_dimension = False
    if not q:
        return statuses, no_dimension
    try:
        parsed = json.loads(q)
    except (json.JSONDecodeError, TypeError):
        return statuses, no_dimension
    bool_node = parsed.get("query", {}).get("bool", {}) if isinstance(parsed, dict) else {}

    def _walk(clauses: list, target: list[str]) -> None:
        for clause in clauses or []:
            if not isinstance(clause, dict):
                continue
            term = clause.get("term") or {}
            if isinstance(term, dict):
                for key, value in term.items():
                    if key.endswith("testCaseStatus"):
                        target.append(str(value))
            terms = clause.get("terms") or {}
            if isinstance(terms, dict):
                for key, value in terms.items():
                    if key.endswith("testCaseStatus"):
                        target.extend(str(v) for v in (value or []))

    _walk(bool_node.get("must") or [], statuses)
    for clause in bool_node.get("must_not") or []:
        if isinstance(clause, dict) and "exists" in clause:
            if (clause["exists"] or {}).get("field") == "dataQualityDimension":
                no_dimension = True
    return statuses, no_dimension


def _parse_metric_q(q: str | None) -> tuple[dict[str, str], tuple[int, int] | None]:
    """date_histogram 路径 q 解析：term/range 过滤 → (term 键值, (start_ms, end_ms))"""
    terms: dict[str, str] = {}
    rng: tuple[int, int] | None = None
    if not q:
        return terms, rng
    try:
        parsed = json.loads(q)
    except (json.JSONDecodeError, TypeError):
        return terms, rng
    bool_node = parsed.get("query", {}).get("bool", {}) if isinstance(parsed, dict) else {}
    for clause in bool_node.get("must") or []:
        if not isinstance(clause, dict):
            continue
        term = clause.get("term")
        if isinstance(term, dict):
            for key, value in term.items():
                terms[key] = str(value)
        range_node = clause.get("range")
        if isinstance(range_node, dict):
            for _field, bounds in range_node.items():
                if isinstance(bounds, dict):
                    start = bounds.get("gte") or bounds.get("gt")
                    end = bounds.get("lte") or bounds.get("lt")
                    if start is not None and end is not None:
                        rng = (int(start), int(end))
    return terms, rng


# date_histogram 支持的 index → (模型, 时间列, OM term 字段→模型列映射, 第二桶去重列映射)
# OM 字段名与模型列名不同名（testCaseStatus→status、testCaseResolutionStatusType→state），
# 直接拿 OM 名 getattr 必炸（2026-11-09 监视轮 dataQualityReport 500×6）
_DATE_HISTOGRAM_SOURCES = {
    "testCaseResult": ("OmTestCaseResult", "timestamp", {"testCaseStatus": "status"}, "testCase.fullyQualifiedName"),
    "testCaseResolutionStatus": ("OmIncidentStatus", "created_at", {"testCaseResolutionStatusType": "state"}, "stateId"),
}


async def _date_histogram_rows(
    session: AsyncSession,
    buckets: list[dict],
    index: str,
    terms: dict[str, str],
    rng: tuple[int, int] | None,
) -> list[dict]:
    """date_histogram 近似聚合（登记口径）：

    - 仅支持 timestamp/created_at 主桶 + 单个 cardinality 第二桶；
    - 第二桶嵌套/avg 形态（事件指标 avg）无对应数据源，返回空行不阻塞概要；
    - 每天桶键为毫秒时间戳，cardinality 结果按 bucketName 键暴露（前端
      getMetricCount 消费 row[bucketName]）。
    """
    source = _DATE_HISTOGRAM_SOURCES.get(index)
    if source is None:
        return []
    model_name, ts_field, term_map, distinct_field = source
    model = {"OmTestCaseResult": OmTestCaseResult, "OmIncidentStatus": OmIncidentStatus}[model_name]
    ts_col = getattr(model, ts_field)

    second = buckets[1] if len(buckets) > 1 else None
    if not second or second.get("aggType") != "cardinality":
        # 嵌套/avg 指标序列暂无数据源（登记），空行即可（前端曲线为空不报错）
        return []
    distinct_col = getattr(model, "case_fqn" if second.get("field") == distinct_field else "state_id")

    conds = []
    for key, value in terms.items():
        col_name = term_map.get(key)
        if col_name:
            conds.append(getattr(model, col_name) == value)
    if rng:
        start = datetime.fromtimestamp(rng[0] / 1000, tz=UTC)
        end = datetime.fromtimestamp(rng[1] / 1000, tz=UTC)
        conds.extend([ts_col >= start, ts_col <= end])

    day = func.date_trunc("day", ts_col)
    rows = (
        await session.execute(
            select(day.label("day"), func.count(func.distinct(distinct_col)).label("cnt"))
            .where(*conds)
            .group_by(day)
            .order_by(day)
        )
    ).all()
    bucket_name = str(second.get("bucketName") or "newIncidents")
    return [
        {"key": int(row.day.timestamp() * 1000), bucket_name: int(row.cnt)}
        for row in rows
    ]


@router.get("/dataQuality/testSuites/dataQualityReport", response_class=ORJSONResponse)
async def data_quality_report(
    session: AsyncSession = Depends(get_db_session),
    aggregationQuery: str | None = Query(None),
    index: str | None = Query(None),
    q: str | None = Query(None),
    _perm: None = Depends(require_permission("ontology:quality:read")),
):
    """看板聚合：terms（status/dimension）与 cardinality（实体覆盖）两类

    近似口径（登记）：must/mustNot 仅支持 status 过滤与 mustNot exists
    dataQualityDimension；index=table 的实体总量按 table 实体计数。
    """
    statuses, no_dimension = _parse_report_q(q)
    buckets = _parse_aggregation_query(aggregationQuery)
    if not buckets:
        raise HTTPException(status_code=400, detail="aggregationQuery 缺失或不可解析")
    primary = buckets[0]
    agg_type = primary.get("aggType", "terms")
    field = primary["field"]

    if agg_type == "date_histogram":
        terms, rng = _parse_metric_q(q)
        return {"data": await _date_histogram_rows(session, buckets, index or "", terms, rng)}

    dimensionless_case_fqns: set[str] = set()
    if no_dimension:
        dimensionless_case_fqns = {
            row.fully_qualified_name
            for row in (
                await session.execute(
                    select(TEST_CASE_SPEC.model).where(
                        TEST_CASE_SPEC.model.deleted.is_(False),
                        not_(
                            TEST_CASE_SPEC.model.payload.has_key(
                                "dataQualityDimension"
                            )
                        ),
                    )
                )
            ).scalars()
        }

    if agg_type == "cardinality":
        if field == "fullyQualifiedName":
            from framework.entity.registry import ENTITY_REGISTRY

            table_spec = ENTITY_REGISTRY.get("table")
            if table_spec is None:
                raise HTTPException(status_code=500, detail="table 实体 spec 未注册")
            count = (
                await session.execute(
                    select(func.count())
                    .select_from(table_spec.model)
                    .where(table_spec.model.deleted.is_(False))
                )
            ).scalar_one()
        else:
            # originEntityFQN：有用例的实体去重计数
            count = (
                await session.execute(
                    select(func.count(func.distinct(OmTestCaseResult.case_fqn)))
                )
            ).scalar_one()
        return {"data": [{field if field != "originEntityFQN" else "originEntityFQN": int(count)}]}

    # terms 聚合：每用例最新结果（SQLAlchemy 2.x 的 Over 对象 order_by 是数据成员
    # 而非链式方法，排序须作为 over() 参数传入）
    latest_sq = (
        select(
            OmTestCaseResult.case_fqn,
            OmTestCaseResult.status,
            func.row_number()
            .over(
                partition_by=OmTestCaseResult.case_fqn,
                order_by=OmTestCaseResult.timestamp.desc(),
            )
            .label("rn"),
        )
        .subquery()
    )
    rows = (
        await session.execute(
            select(latest_sq.c.case_fqn, latest_sq.c.status).where(latest_sq.c.rn == 1)
        )
    ).all()
    if statuses:
        rows = [row for row in rows if row[1] in statuses]
    if no_dimension and dimensionless_case_fqns:
        rows = [row for row in rows if row[0] in dimensionless_case_fqns]

    if field.endswith("testCaseStatus"):
        counts: dict[str, int] = {}
        for _, status in rows:
            counts[status] = counts.get(status, 0) + 1
        return {
            "data": [
                {"bucketName": "status", "key": key, "doc_count": count, key: count}
                for key, count in sorted(counts.items())
            ]
        }
    if field == "dataQualityDimension":
        # 双桶：dimension × status（嵌套 terms）——definition payload 维度近似为 Unknown
        dim_counts: dict[str, dict[str, int]] = {}
        for _, status in rows:
            bucket = dim_counts.setdefault("Unknown", {})
            bucket[status] = bucket.get(status, 0) + 1
        data = []
        for dim, status_map in sorted(dim_counts.items()):
            for status, count in sorted(status_map.items()):
                data.append(
                    {
                        "bucketName": "dimension",
                        "key": f"{dim}:{status}",
                        "doc_count": count,
                        dim: count,
                    }
                )
        return {"data": data}
    raise HTTPException(status_code=400, detail=f"不支持的聚合字段: {field}")


# ------------------------------------------------------------------
# incident 族（Q2）
# ------------------------------------------------------------------


@router.get(
    "/dataQuality/testCases/testCaseIncidentStatus/search/list",
    response_class=ORJSONResponse,
)
async def list_incidents_om(
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:incident:read")),
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    latest: bool = True,
    testCaseResolutionStatusType: str | None = Query(None),
    assignee: str | None = Query(None),
    testCaseFQN: str | None = Query(None),
):
    from ontology.models.quality import OmIncidentStatus

    conditions = []
    if assignee:
        conditions.append(OmIncidentStatus.assignee == assignee)
    if testCaseFQN:
        conditions.append(OmIncidentStatus.case_fqn == testCaseFQN)
    query = select(OmIncidentStatus).order_by(OmIncidentStatus.created_at.desc())
    if conditions:
        query = query.where(*conditions)
    rows = (
        (await session.execute(query.offset(offset).limit(limit))).scalars().all()
    )
    by_state: dict[str, OmIncidentStatus] = {}
    for row in rows:
        by_state.setdefault(row.state_id, row)
    data = [
        {
            "stateId": row.state_id,
            "testCaseFQN": row.case_fqn,
            "testCaseResolutionStatusType": row.state,
            "assignee": row.assignee,
            "updatedAt": row.created_at.isoformat() if row.created_at else None,
            "status": row.state,
        }
        for row in by_state.values()
    ]
    if testCaseResolutionStatusType:
        data = [item for item in data if item["status"] == testCaseResolutionStatusType]
    await _enrich_incident_om_fields(session, data)
    return {
        "data": data,
        "paging": build_paging(offset=offset, limit=limit, total=len(data)),
    }


async def _enrich_incident_om_fields(session, data: list[dict]) -> None:
    """补齐 OM 契约字段：testCaseReference（引用对象）/ details（assignee 对象 +
    comment）/ id / severity。前端状态机（IncidentStatusSelect）以
    testCaseReference.fullyQualifiedName 为流转前置校验，缺失即整链不可用。"""
    from ontology.entities import TEST_CASE_SPEC

    model = TEST_CASE_SPEC.model
    case_fqns = [item.get("testCaseFQN") for item in data if item.get("testCaseFQN")]
    display_names: dict[str, str] = {}
    if case_fqns:
        case_rows = (
            await session.execute(
                select(model.fully_qualified_name, model.name, model.payload).where(
                    model.fully_qualified_name.in_(case_fqns)
                )
            )
        ).all()
        for fqn_, name_, payload_ in case_rows:
            if isinstance(payload_, str):
                try:
                    payload_ = json.loads(payload_)
                except ValueError:
                    payload_ = {}
            display_names[fqn_] = (payload_ or {}).get("displayName") or name_

    for item in data:
        fqn_ = item.get("testCaseFQN") or ""
        short_name = fqn_.rsplit(".", 1)[-1] if fqn_ else fqn_
        assignee_name = item.get("assignee")
        item["id"] = item.get("stateId")
        item["severity"] = None
        item["testCaseReference"] = {
            "name": short_name,
            "displayName": display_names.get(fqn_, short_name),
            "fullyQualifiedName": fqn_,
            "type": "testCase",
        }
        item["testCaseResolutionStatusDetails"] = {
            "assignee": {
                "name": assignee_name,
                "displayName": assignee_name,
                "fullyQualifiedName": assignee_name,
                "type": "user",
            }
            if assignee_name
            else None,
            "testCaseFailureComment": item.get("message"),
            "testCaseFailureReason": None,
        }
async def get_incident_om(
    state_id: str,
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:incident:read")),
):
    from ontology.models.quality import OmIncidentStatus

    rows = (
        await session.execute(
            select(OmIncidentStatus)
            .where(OmIncidentStatus.state_id == state_id)
            .order_by(OmIncidentStatus.created_at)
        )
    ).scalars().all()
    if not rows:
        raise HTTPException(status_code=404, detail=f"事件不存在: {state_id}")
    latest = rows[-1]
    return {
        "stateId": state_id,
        "testCaseFQN": latest.case_fqn,
        "testCaseResolutionStatusType": latest.state,
        "assignee": latest.assignee,
        "status": latest.state,
        "history": [
            {"state": row.state, "message": row.message, "updatedAt": row.created_at.isoformat()}
            for row in rows
        ],
    }


@router.post(
    "/dataQuality/testCases/testCaseIncidentStatus", response_class=ORJSONResponse
)
async def create_incident_om(
    body: dict = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:incident:write")),
):
    try:
        result = await _run(lambda: test_result_service.create_incident(session, body))
    except Exception as error:  # noqa: BLE001
        raise _400(error)
    # 返回补齐 OM 字段（前端 emit updated 以返回替换行数据）
    item = {
        "stateId": result.get("stateId"),
        "testCaseFQN": result.get("caseFQN"),
        "testCaseResolutionStatusType": result.get("state"),
        "assignee": result.get("assignee"),
        "message": result.get("message"),
        "status": result.get("state"),
    }
    await _enrich_incident_om_fields(session, [item])
    return item[0]


@router.patch(
    "/dataQuality/testCases/testCaseIncidentStatus/{state_id}",
    response_class=ORJSONResponse,
)
async def patch_incident_om(
    state_id: str,
    body: list = Body(...),
    session: AsyncSession = Depends(get_db_session),
    _perm: None = Depends(require_permission("ontology:incident:write")),
):
    """incident 通用 PATCH：severity 近似为流转消息（数据模型无 severity 列，登记）"""
    from datetime import datetime, timezone

    from ontology.models.quality import OmIncidentStatus

    latest_rows = (
        await session.execute(
            select(OmIncidentStatus)
            .where(OmIncidentStatus.state_id == state_id)
            .order_by(OmIncidentStatus.created_at.desc())
        )
    ).scalars().all()
    if not latest_rows:
        raise HTTPException(status_code=404, detail=f"事件不存在: {state_id}")
    latest = latest_rows[0]
    updates: dict = {}
    for operation in body:
        path = str(operation.get("path", "")).lstrip("/")
        if operation.get("op") in {"add", "replace"} and "value" in operation:
            updates[path] = operation["value"]
    row = OmIncidentStatus(
        state_id=state_id,
        case_fqn=latest.case_fqn,
        state=str(updates.get("testCaseResolutionStatusType", latest.state)),
        assignee=updates.get("assignee") or latest.assignee,
        message=(
            f"severity={updates['severity']}" if "severity" in updates else None
        ),
    )
    session.add(row)
    await session.flush()
    item = {
        "stateId": state_id,
        "testCaseFQN": row.case_fqn,
        "testCaseResolutionStatusType": row.state,
        "assignee": row.assignee,
        "message": row.message,
        "status": row.state,
    }
    # 返回补齐 OM 字段（前端 emit updated 以返回替换行数据，裁剪形态会致两列退化 --）
    await _enrich_incident_om_fields(session, [item])
    return item[0]
