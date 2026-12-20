"""质量域扩展服务（三期 4.2-4.5，design D4；C4 结果副作用 design D5）

- TestCaseResult 存储面：FQN + timestamp 唯一，写入方为内置执行器/外部 runner，
  全字段（OM CreateTestCaseResult）进 result_data JSONB
- 写入副作用（单事务）：Failed 建/复用开放 incident 回填 incidentId；
  Success 清失败样本 + 开放 incident 自动 Resolved；用例 payload 状态摘要
  同步（直更 payload，不经版本递增）
- incident 状态机：stateId 分组，New→Acknowledged→Assigned→Resolved 不可跳序，
  assignee 引 iam 用户
- TestCaseDimensionResult 读取
- testCase 详情展开定义引用（response transformer）
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.common.exceptions import EntityNotFoundError
from ontology.entities import TEST_DEFINITION_SPEC
from ontology.models.entity_data_plane import OmSampleData
from ontology.models.quality import (
    OmDimensionResult,
    OmIncidentStatus,
    OmTestCaseResult,
)
from ontology.services.entity.entity_repository import EntityRepository

# 状态机：线性流转，index 单调 +1
INCIDENT_FLOW = ("New", "Acknowledged", "Assigned", "Resolved")

# OM CreateTestCaseResult.testCaseStatus 合法值
VALID_TEST_CASE_STATUSES = ("Success", "Failed", "Aborted", "Queued")

# 全字段键（status/timestamp 走核心列，其余原样进 result_data JSONB）
_RESULT_FIELD_KEYS = (
    "result",
    "sampleData",
    "testResultValue",
    "passedRows",
    "failedRows",
    "passedRowsPercentage",
    "failedRowsPercentage",
    "maxBound",
    "minBound",
    "incidentId",
)


def _now() -> datetime:
    return datetime.now(UTC)


def _parse_timestamp(value) -> datetime:
    if isinstance(value, datetime):
        return value
    if (
        isinstance(value, (int, float))
        or (isinstance(value, str) and value.isdigit())
    ):
        # OM Timestamp 契约：epoch 毫秒（vendored sink model_dump_json 形态）
        seconds, millis = divmod(float(value), 1000)
        return datetime.fromtimestamp(seconds, tz=UTC).replace(
            microsecond=int(millis * 1000)
        )
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"非法时间戳: {value}") from error


async def require_case_by_fqn(session: AsyncSession, case_fqn: str):
    from ontology.entities import TEST_CASE_SPEC

    case = await EntityRepository(TEST_CASE_SPEC).get_by_fqn(session, case_fqn)
    if case is None:
        raise EntityNotFoundError(f"测试用例不存在: {case_fqn}")
    return case


# —— TestCaseResult 存储面 ——


def _extract_result_data(body: dict) -> dict:
    """OM CreateTestCaseResult 全字段提取（旧 resultData 自由 JSON 兼容保留）"""
    data: dict = {}
    for key in _RESULT_FIELD_KEYS:
        if body.get(key) is not None:
            data[key] = body[key]
    if body.get("resultData") is not None:
        data["resultData"] = body["resultData"]
    return data


def _result_to_dict(row: OmTestCaseResult) -> dict:
    """回读：核心列 + result_data 全字段平铺；OM 键 testCaseFQN/testCaseStatus 与
    既有简化键 caseFQN/status 并存（前端两代消费方兼容）"""
    return {
        "id": str(row.id),
        "testCaseFQN": row.case_fqn,
        "caseFQN": row.case_fqn,
        "timestamp": row.timestamp.isoformat(),
        "testCaseStatus": row.status,
        "status": row.status,
        "tester": row.tester,
        **(row.result_data or {}),
    }


async def put_result(
    session: AsyncSession, case_fqn: str, body: dict
) -> dict:
    """写入/覆盖结果（upsert：同 FQN+timestamp 覆盖）+ 副作用链（design D5 单事务）"""
    case = await require_case_by_fqn(session, case_fqn)
    timestamp = _parse_timestamp(body.get("timestamp") or _now())
    status = body.get("testCaseStatus") or body.get("status") or "Success"
    if status not in VALID_TEST_CASE_STATUSES:
        raise ValueError(
            f"非法结果状态: {status}（合法值: {'/'.join(VALID_TEST_CASE_STATUSES)}）"
        )
    result_data = _extract_result_data(body)
    # 副作用先于结果行落库：副作用内 select 会触发 autoflush，若结果行已 add
    # 则 incidentId 回填发生在 INSERT 之后，原地字典变更不会被再次写入
    await _apply_result_side_effects(session, case_fqn, status, result_data)
    existing = (
        await session.execute(
            select(OmTestCaseResult).where(
                OmTestCaseResult.case_fqn == case_fqn,
                OmTestCaseResult.timestamp == timestamp,
            )
        )
    ).scalars().first()
    if existing is not None:
        existing.status = status
        existing.result_data = result_data
        existing.tester = body.get("tester")
        row = existing
    else:
        row = OmTestCaseResult(
            case_fqn=case_fqn,
            case_id=str(case.id),
            timestamp=timestamp,
            status=status,
            result_data=result_data,
            tester=body.get("tester"),
        )
        session.add(row)
    if body.get("dimensionResults"):
        await _upsert_dimension_results(session, case_fqn, timestamp, body["dimensionResults"])
    await _sync_case_summary(session, case_fqn, status, timestamp)
    await session.flush()
    return _result_to_dict(row)


async def _apply_result_side_effects(
    session: AsyncSession, case_fqn: str, status: str, result_data: dict
) -> None:
    """结果写入副作用（与结果同事务）：incident 联动 + 失败样本清理"""
    if status == "Failed":
        state_id = await _open_incident_state_id(session, case_fqn)
        if state_id is None:
            state_id = str(uuid.uuid4())
            session.add(
                OmIncidentStatus(
                    state_id=state_id,
                    case_fqn=case_fqn,
                    state="New",
                    message="auto-created by Failed result",
                )
            )
        result_data["incidentId"] = state_id
    elif status == "Success":
        await session.execute(
            delete(OmSampleData).where(
                OmSampleData.entity_type == "testCase",
                OmSampleData.entity_fqn == case_fqn,
            )
        )
        state_id = await _open_incident_state_id(session, case_fqn)
        if state_id is not None:
            session.add(
                OmIncidentStatus(
                    state_id=state_id,
                    case_fqn=case_fqn,
                    state="Resolved",
                    message="auto-resolved by Success result",
                )
            )


async def _open_incident_state_id(session: AsyncSession, case_fqn: str) -> str | None:
    """该用例开放（最新状态非 Resolved）incident 的 stateId；无则 None"""
    rows = (
        await session.execute(
            select(OmIncidentStatus)
            .where(OmIncidentStatus.case_fqn == case_fqn)
            .order_by(OmIncidentStatus.created_at.desc())
        )
    ).scalars().all()
    latest_by_group: dict[str, OmIncidentStatus] = {}
    for row in rows:
        latest_by_group.setdefault(str(row.state_id), row)
    for state_id, row in latest_by_group.items():
        if row.state != "Resolved":
            return state_id
    return None


async def _sync_case_summary(
    session: AsyncSession, case_fqn: str, status: str, timestamp: datetime
) -> None:
    """用例 payload 最新状态摘要直更（不经版本递增，时序面不污染定义链）"""
    from ontology.entities import TEST_CASE_SPEC

    case = await EntityRepository(TEST_CASE_SPEC).get_by_fqn(session, case_fqn)
    if case is None:
        return
    case.payload = {
        **(case.payload or {}),
        "testCaseResultSummary": {"status": status, "timestamp": timestamp.isoformat()},
    }
    await session.flush([case])


async def _upsert_dimension_results(
    session: AsyncSession, case_fqn: str, timestamp: datetime, entries: list
) -> None:
    """body.dimensionResults 独立维度结果表存储（同键覆盖）"""
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        dimension = entry.get("dimension") or entry.get("name")
        if not dimension:
            continue
        entry_ts = _parse_timestamp(entry["timestamp"]) if entry.get("timestamp") else timestamp
        entry_data = {
            k: v for k, v in entry.items()
            if k not in ("dimension", "name", "timestamp", "score")
        }
        existing = (
            await session.execute(
                select(OmDimensionResult).where(
                    OmDimensionResult.case_fqn == case_fqn,
                    OmDimensionResult.dimension == dimension,
                    OmDimensionResult.timestamp == entry_ts,
                )
            )
        ).scalars().first()
        if existing is not None:
            existing.score = entry.get("score")
            existing.result_data = entry_data
        else:
            session.add(
                OmDimensionResult(
                    case_fqn=case_fqn,
                    dimension=dimension,
                    timestamp=entry_ts,
                    score=entry.get("score"),
                    result_data=entry_data,
                )
            )


async def update_result(
    session: AsyncSession, case_fqn: str, timestamp, body: dict
) -> dict:
    row = await _require_result(session, case_fqn, timestamp)
    if "status" in body:
        row.status = body["status"]
    if "resultData" in body:
        row.result_data = body["resultData"] or {}
    if "tester" in body:
        row.tester = body["tester"]
    await session.flush()
    return _result_to_dict(row)


async def _require_result(session: AsyncSession, case_fqn: str, timestamp) -> OmTestCaseResult:
    row = (
        await session.execute(
            select(OmTestCaseResult).where(
                OmTestCaseResult.case_fqn == case_fqn,
                OmTestCaseResult.timestamp == _parse_timestamp(timestamp),
            )
        )
    ).scalars().first()
    if row is None:
        raise EntityNotFoundError(f"用例结果不存在: {case_fqn}@{timestamp}")
    return row


async def list_results(
    session: AsyncSession,
    case_fqn: str,
    *,
    start_ts: datetime | None = None,
    end_ts: datetime | None = None,
    limit: int = 100,
) -> list[dict]:
    await require_case_by_fqn(session, case_fqn)
    query = (
        select(OmTestCaseResult)
        .where(OmTestCaseResult.case_fqn == case_fqn)
        .order_by(OmTestCaseResult.timestamp.desc())
    )
    if start_ts is not None:
        query = query.where(OmTestCaseResult.timestamp >= start_ts)
    if end_ts is not None:
        query = query.where(OmTestCaseResult.timestamp <= end_ts)
    rows = (await session.execute(query.limit(limit))).scalars().all()
    return [_result_to_dict(row) for row in rows]


async def get_result(session: AsyncSession, case_fqn: str, timestamp) -> dict:
    return _result_to_dict(await _require_result(session, case_fqn, timestamp))


async def latest_result(session: AsyncSession, case_fqn: str) -> dict | None:
    await require_case_by_fqn(session, case_fqn)
    row = (
        await session.execute(
            select(OmTestCaseResult)
            .where(OmTestCaseResult.case_fqn == case_fqn)
            .order_by(OmTestCaseResult.timestamp.desc())
            .limit(1)
        )
    ).scalars().first()
    return _result_to_dict(row) if row else None


async def delete_result(session: AsyncSession, case_fqn: str, timestamp) -> bool:
    row = await _require_result(session, case_fqn, timestamp)
    await session.delete(row)
    await session.flush()
    return True


async def execution_summary(session: AsyncSession, suite) -> dict:
    """套件执行摘要（design D4 读时聚合）：成员用例每用例最新结果五计数，不落库"""
    from ontology.models.quality import TestCaseEntity
    from ontology.services.quality.quality_service import suite_case_condition

    fqns = (
        await session.execute(
            select(TestCaseEntity.fully_qualified_name).where(
                suite_case_condition(suite), TestCaseEntity.deleted.is_(False)
            )
        )
    ).scalars().all()
    counts = {"success": 0, "failed": 0, "aborted": 0, "queued": 0}
    if not fqns:
        return {**counts, "total": 0}
    latest = (
        await session.execute(
            select(
                OmTestCaseResult.case_fqn,
                func.max(OmTestCaseResult.timestamp).label("ts"),
            )
            .where(OmTestCaseResult.case_fqn.in_(fqns))
            .group_by(OmTestCaseResult.case_fqn)
        )
    ).all()
    pairs = [(row.case_fqn, row.ts) for row in latest]
    rows = (
        await session.execute(
            select(OmTestCaseResult.case_fqn, OmTestCaseResult.status).where(
                tuple_(OmTestCaseResult.case_fqn, OmTestCaseResult.timestamp).in_(pairs)
            )
        )
    ).all()
    for _, status in rows:
        key = str(status).lower()
        if key in counts:
            counts[key] += 1
    return {**counts, "total": len(fqns)}


# —— incident 状态机 ——


async def _validate_assignee(session: AsyncSession, assignee: str | None) -> None:
    """assignee 引 iam 用户：存在性校验（跨模块直读 iam 模型，延迟 import）"""
    if not assignee:
        return
    from iam.models.user import User

    exists = (
        await session.execute(
            select(func.count())
            .select_from(User)
            .where(User.username == assignee)
        )
    ).scalar_one()
    if not exists:
        raise ValueError(f"assignee 用户不存在: {assignee}")


async def _current_state(session: AsyncSession, state_id: str) -> str | None:
    row = (
        await session.execute(
            select(OmIncidentStatus)
            .where(OmIncidentStatus.state_id == state_id)
            .order_by(OmIncidentStatus.created_at.desc())
            .limit(1)
        )
    ).scalars().first()
    return row.state if row else None


def _result_to_incident_dict(row: OmIncidentStatus) -> dict:
    return {
        "id": str(row.id),
        "stateId": str(row.state_id),
        "caseFQN": row.case_fqn,
        "state": row.state,
        "assignee": row.assignee,
        "message": row.message,
        "updatedBy": row.updated_by,
        "timestamp": row.created_at.isoformat() if row.created_at else None,
    }


def _extract_incident_fields(body: dict) -> tuple[str, str, str | None, str]:
    """双契约提取：OM CreateTestCaseResolutionStatus（testCaseReference 字符串
    FQN + testCaseResolutionStatusType 目标态 + details.assignee/comment/reason）
    与自研形态（caseFQN/state/assignee/message）。返回 (case_fqn, target, assignee, message)"""
    case_fqn = body.get("caseFQN") or body.get("testCaseReference")
    if isinstance(case_fqn, dict):
        case_fqn = case_fqn.get("fullyQualifiedName")
    case_fqn = str(case_fqn or "").strip()
    if not case_fqn:
        raise ValueError("缺少 caseFQN/testCaseReference")

    details = body.get("testCaseResolutionStatusDetails") or {}
    assignee = (
        body.get("assignee")
        or (details.get("assignee") or {}).get("name")
        or (details.get("assignee") or {}).get("displayName")
    )
    message = body.get("message") or details.get("testCaseFailureComment") or ""
    reason = details.get("testCaseFailureReason")
    if reason:
        message = f"{message}；原因={reason}" if message else f"原因={reason}"
    return case_fqn, str(body.get("state") or body.get("testCaseResolutionStatusType") or "New"), assignee or None, message or None


async def create_incident(session: AsyncSession, body: dict) -> dict:
    """创建/流转 incident：双契约兼容（OM 状态机 + 自研首建）

    OM 契约（前端状态机）：testCaseReference=FQN 字符串 +
    testCaseResolutionStatusType=目标态（Ack/Assigned/Resolved）+
    details(assignee/comment/reason)；自研契约：caseFQN + state + assignee +
    message。事件已存在时按线性序列校验流转（New→Ack→Assigned→Resolved），
    不存在时目标态必须为 New。
    """
    case_fqn, target, assignee, message = _extract_incident_fields(body)
    if target not in INCIDENT_FLOW:
        raise ValueError(f"非法状态: {target}")
    await require_case_by_fqn(session, case_fqn)
    await _validate_assignee(session, assignee)
    latest = (
        await session.execute(
            select(OmIncidentStatus)
            .where(OmIncidentStatus.case_fqn == case_fqn)
            .order_by(OmIncidentStatus.created_at.desc())
            .limit(1)
        )
    ).scalars().first()
    if latest is None:
        if target != "New":
            raise ValueError("新 incident 首条状态必须为 New")
    else:
        current = latest.state
        if current == "Resolved":
            raise ValueError("incident 已 Resolved（终态），禁止继续流转")
        if INCIDENT_FLOW.index(target) != INCIDENT_FLOW.index(current) + 1:
            raise ValueError(
                f"非法状态流转: {current} → {target}（合法序列 New→Acknowledged→Assigned→Resolved）"
            )
    state_id = str(uuid.uuid4())
    row = OmIncidentStatus(
        state_id=state_id,
        case_fqn=case_fqn,
        state=target,
        assignee=assignee,
        message=message,
        updated_by=body.get("updatedBy"),
    )
    session.add(row)
    await session.flush()
    return _result_to_incident_dict(row)


async def list_incidents(
    session: AsyncSession, *, limit: int = 50, offset: int = 0, state: str | None = None
) -> list[dict]:
    """incident 列表：按 stateId 分组取最新状态记录"""
    query = (
        select(OmIncidentStatus)
        .order_by(OmIncidentStatus.created_at.desc())
    )
    rows = (await session.execute(query)).scalars().all()
    latest_by_group: dict[str, OmIncidentStatus] = {}
    for row in rows:
        latest_by_group.setdefault(str(row.state_id), row)
    result = [
        _result_to_incident_dict(row)
        for row in latest_by_group.values()
        if state is None or row.state == state
    ]
    return result[offset : offset + limit]


async def get_incident(session: AsyncSession, state_id: str) -> list[dict]:
    """stateId 分组完整状态回放"""
    rows = (
        await session.execute(
            select(OmIncidentStatus)
            .where(OmIncidentStatus.state_id == state_id)
            .order_by(OmIncidentStatus.created_at.asc())
        )
    ).scalars().all()
    if not rows:
        raise EntityNotFoundError(f"incident 不存在: {state_id}")
    return [_result_to_incident_dict(row) for row in rows]


async def transition_incident(
    session: AsyncSession, state_id: str, target_state: str, body: dict
) -> dict:
    """状态流转：线性序列校验（禁止跳序）；Resolved 为终态"""
    current = await _current_state(session, state_id)
    if current is None:
        raise EntityNotFoundError(f"incident 不存在: {state_id}")
    if current == "Resolved":
        raise ValueError("incident 已 Resolved（终态），禁止继续流转")
    if INCIDENT_FLOW.index(target_state) != INCIDENT_FLOW.index(current) + 1:
        raise ValueError(
            f"非法状态流转: {current} → {target_state}（合法序列 New→Acknowledged→Assigned→Resolved）"
        )
    assignee = body.get("assignee")
    await _validate_assignee(session, assignee)
    row = OmIncidentStatus(
        state_id=state_id,
        case_fqn=(await _incident_case_fqn(session, state_id)),
        state=target_state,
        assignee=assignee,
        message=body.get("message"),
        updated_by=body.get("updatedBy"),
    )
    session.add(row)
    await session.flush()
    return _result_to_incident_dict(row)


async def _incident_case_fqn(session: AsyncSession, state_id: str) -> str:
    row = (
        await session.execute(
            select(OmIncidentStatus.case_fqn)
            .where(OmIncidentStatus.state_id == state_id)
            .limit(1)
        )
    ).scalar_one()
    return row


# —— 维度结果 ——


def _dimension_to_dict(row: OmDimensionResult) -> dict:
    return {
        "id": str(row.id),
        "caseFQN": row.case_fqn,
        "dimension": row.dimension,
        "timestamp": row.timestamp.isoformat(),
        "score": float(row.score) if row.score is not None else None,
        "resultData": row.result_data,
    }


async def list_dimension_results(session: AsyncSession, case_fqn: str) -> list[dict]:
    await require_case_by_fqn(session, case_fqn)
    rows = (
        await session.execute(
            select(OmDimensionResult)
            .where(OmDimensionResult.case_fqn == case_fqn)
            .order_by(OmDimensionResult.timestamp.desc())
            .limit(100)
        )
    ).scalars().all()
    return [_dimension_to_dict(row) for row in rows]


async def latest_dimension_results(session: AsyncSession, case_fqn: str) -> list[dict]:
    """每个维度取最新一条"""
    rows = (
        await session.execute(
            select(OmDimensionResult)
            .where(OmDimensionResult.case_fqn == case_fqn)
            .order_by(OmDimensionResult.timestamp.desc())
        )
    ).scalars().all()
    latest_by_dimension: dict[str, OmDimensionResult] = {}
    for row in rows:
        latest_by_dimension.setdefault(row.dimension, row)
    return [_dimension_to_dict(row) for row in latest_by_dimension.values()]


# —— testCase 定义引用展开（子资源查询面） ——


async def get_case_definition(session: AsyncSession, case) -> dict:
    """testCase 的 testDefinition 名称引用展开为定义库记录

    定义缺失时返回引用原名（不产生孤儿引用，执行态裁定维持）。
    """
    payload = case.payload or {}
    ref = payload.get("testDefinition")
    if not isinstance(ref, str) or not ref:
        return {"testDefinition": ref, "reference": None}
    definition = await EntityRepository(TEST_DEFINITION_SPEC).get_by_fqn(session, ref)
    reference = (
        {
            "name": definition.name,
            "fullyQualifiedName": definition.fully_qualified_name,
            "entityType": (definition.payload or {}).get("entityType"),
            "displayName": (definition.payload or {}).get("displayName"),
            "description": (definition.payload or {}).get("description"),
            "parameterDefinition": (definition.payload or {}).get("parameterDefinition", []),
        }
        if definition is not None
        else None
    )
    return {"testDefinition": ref, "reference": reference}
