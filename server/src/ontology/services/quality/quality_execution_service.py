"""质量用例内置执行器（design D1/D2）

链路：用例 -> entityLink(table) -> databaseService 原始 connection ->
asyncpg 源库连接 -> validator 参数化 SQL -> status/testResultValue/
passedRows/failedRows -> 失败样本入 om_sample_data -> 复用 put_result
副作用链（incident 联动 + payload 状态摘要）。

执行器接口与结果提交解耦：C5 vendor runner 可整体替换执行器而不动契约。

安全约束（D2）：表/列名经 identifier 正则白名单 + 双引号包裹；值一律绑定
参数（$N）；statement timeout 上限；只读 SELECT（校验计数 / 失败样本）。
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable

import asyncpg

from ontology.common.exceptions import EntityNotFoundError
from framework.entity.registry import get_entity_spec
from ontology.entities import ASSET_SPECS, TEST_CASE_SPEC
from ontology.services.quality import test_result_service as trs
from ontology.services.entity.data_plane_store import sample_data_store
from ontology.services.entity.entity_repository import EntityRepository

# D2 identifier 白名单：字母/数字/下划线，字母或下划线开头
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

SUPPORTED_SERVICE_TYPES = frozenset({"postgres"})
STATEMENT_TIMEOUT_MS = 30_000
FAILED_SAMPLE_LIMIT = 25
EXECUTOR_NAME = "ontology-builtin-executor"


class ExecutionUnsupportedError(ValueError):
    """定义类型/服务类型/参数不被内置执行器支持（控制器 400）"""


def _quote(identifier: str) -> str:
    if not _IDENTIFIER_RE.match(identifier):
        raise ExecutionUnsupportedError(f"非法 identifier: {identifier!r}")
    return f'"{identifier}"'


def _param(params: dict, *names, default=None):
    for name in names:
        if params.get(name) is not None:
            return params[name]
    return default


def _require_param(params: dict, name: str):
    value = params.get(name)
    if value is None:
        raise ExecutionUnsupportedError(f"缺少必填参数: {name}")
    return value


def _pct(part: int, total: int) -> float:
    return round(part * 100.0 / total, 1) if total else 100.0


@dataclass
class ValidatorPlan:
    """单条校验执行计划：主查询 SQL + 判定 + 可选失败样本查询"""

    sql: str
    params: list = field(default_factory=list)
    evaluate: Callable[[list], tuple] = None  # (rows) -> (status, trv, passed, failed)
    failure_sql: str | None = None
    failure_params: list = field(default_factory=list)


def _table_identifier(table_fqn: str) -> str:
    """源库内 schema.table 标识（平台 FQN 末两段），逐段白名单+引号包裹"""
    parts = str(table_fqn).split(".")
    if len(parts) < 3:
        raise ExecutionUnsupportedError(
            f"table FQN 层级不足（需 service.database.schema.table）: {table_fqn}"
        )
    return ".".join(_quote(part) for part in parts[-2:])


def _column_sql(params: dict, table_fqn: str) -> str:
    return _quote(_require_param(params, "columnName"))


def _information_schema_sql(*extra: str) -> str:
    where = " AND ".join(
        ["table_schema = $1", "table_name = $2", *extra]
    )
    return (
        "SELECT column_name FROM information_schema.columns "
        f"WHERE {where} ORDER BY ordinal_position"
    )


def _schema_table_names(table_fqn: str) -> list[str]:
    parts = str(table_fqn).split(".")
    for part in parts[-2:]:
        if not _IDENTIFIER_RE.match(part):
            raise ExecutionUnsupportedError(f"非法 identifier: {part!r}")
    return parts[-2:]


def _metric_evaluate(ok: Callable[[Any], bool], name: str):
    """表级指标判定：testResultValue 单指标，passed/failed 不适用（None）"""

    def _run(rows):
        value = rows[0][0] if rows else None
        ok_value = ok(value)
        return (
            "Success" if ok_value else "Failed",
            [{"name": name, "value": "null" if value is None else str(value)}],
            None,
            None,
        )

    return _run


def _violations_evaluate(name: str):
    """行级违规判定：rows[0] = (total, failed)"""

    def _run(rows):
        total = int(rows[0][0] or 0)
        failed = int(rows[0][1] or 0)
        status = "Success" if failed == 0 else "Failed"
        return (
            status,
            [{"name": name, "value": str(failed)}],
            total - failed,
            failed,
        )

    return _run


def _range_condition(column: str, bound: list, min_value, max_value) -> str:
    """列外值条件（边界绑定参数，追加进 bound）"""
    if min_value is None and max_value is None:
        raise ExecutionUnsupportedError("缺少值域参数（min/max 至少一项）")
    conditions = []
    if min_value is not None:
        bound.append(min_value)
        conditions.append(f"{column} < ${len(bound)}")
    if max_value is not None:
        bound.append(max_value)
        conditions.append(f"{column} > ${len(bound)}")
    return " OR ".join(conditions)


def _scalar_in_range(value, min_value, max_value) -> bool:
    if value is None:
        return False
    if min_value is not None and value < min_value:
        return False
    if max_value is not None and value > max_value:
        return False
    return True


def _build_scalar_range(name: str, agg: str, *, min_keys, max_keys):
    def builder(params: dict, table_fqn: str) -> ValidatorPlan:
        column = _column_sql(params, table_fqn)
        min_value = _param(params, *min_keys)
        max_value = _param(params, *max_keys)
        if min_value is None and max_value is None:
            raise ExecutionUnsupportedError("缺少值域参数（min/max 至少一项）")

        def evaluate(rows):
            value = rows[0][0] if rows else None
            ok_value = _scalar_in_range(value, min_value, max_value)
            display = "null" if value is None else str(value)
            return (
                "Success" if ok_value else "Failed",
                [{"name": name, "value": display}],
                None,
                None,
            )

        return ValidatorPlan(
            sql=f"SELECT {agg}({column}) FROM {_table_identifier(table_fqn)}",
            evaluate=evaluate,
        )

    return builder


def _build_violations(
    name: str,
    *,
    filter_sql: Callable[[str, list], str],
    failure_where: Callable[[str, list], str] | None,
):
    """行级违规校验骨架：filter_sql 生成违规过滤条件（绑定参数）"""

    def builder(params: dict, table_fqn: str) -> ValidatorPlan:
        column = _column_sql(params, table_fqn)
        table = _table_identifier(table_fqn)
        bound: list = []
        condition = filter_sql(column, bound)
        sql = (
            f"SELECT COUNT(*)::bigint AS total, "
            f"COUNT(*) FILTER (WHERE {condition})::bigint AS failed FROM {table}"
        )
        plan = ValidatorPlan(sql=sql, params=bound, evaluate=_violations_evaluate(name))
        if failure_where is not None:
            failure_bound: list = []
            plan.failure_sql = (
                f"SELECT * FROM {table} WHERE {failure_where(column, failure_bound)} "
                f"LIMIT {FAILED_SAMPLE_LIMIT}"
            )
            plan.failure_params = failure_bound
        return plan

    return builder


def _text_set_filter(column: str, bound: list, *, in_set: bool) -> str:
    values = bound.pop()  # 由调用方先压入
    if not isinstance(values, list) or not values:
        raise ExecutionUnsupportedError("集合参数需为非空列表")
    bound.extend(str(value) for value in values)
    placeholders = ", ".join(f"${index + 1}" for index in range(len(values)))
    operator = "IN" if in_set else "NOT IN"
    return f"{column}::text {operator} ({placeholders})"


# —— 各内置 validator 构建（覆盖种子库常用类型：行数/非空/唯一/值域类） ——


def _v_table_row_count_equal(params: dict, table_fqn: str) -> ValidatorPlan:
    expected = _require_param(params, "value")
    return ValidatorPlan(
        sql=f"SELECT COUNT(*)::bigint FROM {_table_identifier(table_fqn)}",
        evaluate=_metric_evaluate(lambda count: count == expected, "rowCount"),
    )


def _v_table_row_count_between(params: dict, table_fqn: str) -> ValidatorPlan:
    min_value = _param(params, "minValue")
    max_value = _param(params, "maxValue")
    if min_value is None and max_value is None:
        raise ExecutionUnsupportedError("缺少值域参数（min/max 至少一项）")
    return ValidatorPlan(
        sql=f"SELECT COUNT(*)::bigint FROM {_table_identifier(table_fqn)}",
        evaluate=_metric_evaluate(
            lambda count: _scalar_in_range(count, min_value, max_value), "rowCount"
        ),
    )


def _v_table_column_count_equal(params: dict, table_fqn: str) -> ValidatorPlan:
    expected = _require_param(params, "columnCount")
    return ValidatorPlan(
        sql=(
            "SELECT COUNT(*)::bigint FROM information_schema.columns "
            "WHERE table_schema = $1 AND table_name = $2"
        ),
        params=_schema_table_names(table_fqn),
        evaluate=_metric_evaluate(lambda count: count == expected, "columnCount"),
    )


def _v_table_column_count_between(params: dict, table_fqn: str) -> ValidatorPlan:
    min_value = _param(params, "minValue", "minColumnCount")
    max_value = _param(params, "maxValue", "maxColumnCount")
    if min_value is None and max_value is None:
        raise ExecutionUnsupportedError("缺少值域参数（min/max 至少一项）")
    return ValidatorPlan(
        sql=(
            "SELECT COUNT(*)::bigint FROM information_schema.columns "
            "WHERE table_schema = $1 AND table_name = $2"
        ),
        params=_schema_table_names(table_fqn),
        evaluate=_metric_evaluate(
            lambda count: _scalar_in_range(count, min_value, max_value), "columnCount"
        ),
    )


def _v_table_column_name_to_exist(params: dict, table_fqn: str) -> ValidatorPlan:
    column_name = _require_param(params, "columnName")
    return ValidatorPlan(
        sql=(
            "SELECT COUNT(*)::bigint FROM information_schema.columns "
            "WHERE table_schema = $1 AND table_name = $2 AND column_name = $3"
        ),
        params=[*_schema_table_names(table_fqn), column_name],
        evaluate=_metric_evaluate(lambda count: count >= 1, "existsCount"),
    )


def _v_table_column_to_match_set(params: dict, table_fqn: str) -> ValidatorPlan:
    expected = _require_param(params, "columnNames")
    ordered = bool(_param(params, "ordered", default=False))

    def evaluate(rows):
        actual = [row[0] for row in rows]
        if ordered:
            ok_value = actual == list(expected)
        else:
            ok_value = set(actual) == set(expected)
        missing = sorted(set(expected) - set(actual))
        return (
            "Success" if ok_value else "Failed",
            [{"name": "missingColumns", "value": ",".join(missing)}],
            None,
            None,
        )

    return ValidatorPlan(
        sql=_information_schema_sql(), params=_schema_table_names(table_fqn), evaluate=evaluate
    )


def _not_null_filter(column: str, bound: list) -> str:
    return f"{column} IS NULL"


def _v_not_null(params: dict, table_fqn: str) -> ValidatorPlan:
    return _build_violations(
        "nullCount",
        filter_sql=_not_null_filter,
        failure_where=_not_null_filter,
    )(params, table_fqn)


def _v_unique(params: dict, table_fqn: str) -> ValidatorPlan:
    column = _column_sql(params, table_fqn)
    table = _table_identifier(table_fqn)
    sql = (
        f"SELECT COUNT({column})::bigint AS total, "
        f"(COUNT({column}) - COUNT(DISTINCT {column}))::bigint AS failed FROM {table}"
    )
    failure_sql = (
        f"SELECT * FROM {table} WHERE {column} IS NOT NULL AND {column} IN "
        f"(SELECT {column} FROM {table} WHERE {column} IS NOT NULL "
        f"GROUP BY {column} HAVING COUNT(*) > 1) LIMIT {FAILED_SAMPLE_LIMIT}"
    )

    def evaluate(rows):
        total = int(rows[0]["total"] or 0)
        failed = int(rows[0]["failed"] or 0)
        return (
            "Success" if failed == 0 else "Failed",
            [{"name": "duplicateCount", "value": str(failed)}],
            total - failed,
            failed,
        )

    return ValidatorPlan(sql=sql, evaluate=evaluate, failure_sql=failure_sql)


def _v_between(params: dict, table_fqn: str) -> ValidatorPlan:
    column = _column_sql(params, table_fqn)
    table = _table_identifier(table_fqn)
    min_value = _param(params, "minValue")
    max_value = _param(params, "maxValue")

    def _condition(bound: list) -> str:
        return (
            f"{column} IS NOT NULL AND "
            f"({_range_condition(column, bound, min_value, max_value)})"
        )

    main_bound: list = []
    failure_bound: list = []
    return ValidatorPlan(
        sql=(
            f"SELECT COUNT(*)::bigint AS total, "
            f"COUNT(*) FILTER (WHERE {_condition(main_bound)})::bigint AS failed FROM {table}"
        ),
        params=main_bound,
        evaluate=_violations_evaluate("failedCount"),
        failure_sql=(
            f"SELECT * FROM {table} WHERE {_condition(failure_bound)} LIMIT {FAILED_SAMPLE_LIMIT}"
        ),
        failure_params=failure_bound,
    )


def _v_missing_count(params: dict, table_fqn: str) -> ValidatorPlan:
    missing = _param(params, "missingValues", "missingValueMatch")
    single = _param(params, "missingValue")
    values = list(missing or [])
    if single is not None and single not in values:
        values.append(single)
    threshold = int(_param(params, "missingCountValue", "threshold", default=0))
    column = _column_sql(params, table_fqn)
    table = _table_identifier(table_fqn)
    if values:
        bound = [str(value) for value in values]
        placeholders = ", ".join(f"${i + 1}" for i in range(len(bound)))
        condition = f"({column} IS NULL OR {column}::text IN ({placeholders}))"
        failure_condition = condition
        params_list = list(bound)
        failure_params = list(bound)
    else:
        condition = f"{column} IS NULL"
        failure_condition = condition
        params_list = []
        failure_params = []
    sql = (
        f"SELECT COUNT(*)::bigint AS total, "
        f"COUNT(*) FILTER (WHERE {condition})::bigint AS failed FROM {table}"
    )

    def evaluate(rows):
        total = int(rows[0]["total"] or 0)
        failed = int(rows[0]["failed"] or 0)
        return (
            "Success" if failed <= threshold else "Failed",
            [{"name": "missingCount", "value": str(failed)}],
            total - failed,
            failed,
        )

    return ValidatorPlan(
        sql=sql,
        params=params_list,
        evaluate=evaluate,
        failure_sql=f"SELECT * FROM {table} WHERE {failure_condition} LIMIT {FAILED_SAMPLE_LIMIT}",
        failure_params=failure_params,
    )


def _v_in_set(is_allowed_constraint: bool):
    """值集约束：allowedValues（违规=不在集合内）/ forbiddenValues（违规=命中集合）"""
    param_name = "allowedValues" if is_allowed_constraint else "forbiddenValues"
    name = "notAllowedCount" if is_allowed_constraint else "forbiddenCount"

    def builder(params: dict, table_fqn: str) -> ValidatorPlan:
        column = _column_sql(params, table_fqn)
        table = _table_identifier(table_fqn)
        values = _require_param(params, param_name)
        condition, bound = _text_set_violation_condition(column, values, is_allowed_constraint)
        sql = (
            f"SELECT COUNT(*)::bigint AS total, "
            f"COUNT(*) FILTER (WHERE {column} IS NOT NULL AND {condition})::bigint AS failed "
            f"FROM {table}"
        )
        return ValidatorPlan(
            sql=sql,
            params=list(bound),
            evaluate=_violations_evaluate(name),
            failure_sql=(
                f"SELECT * FROM {table} WHERE {column} IS NOT NULL AND {condition} "
                f"LIMIT {FAILED_SAMPLE_LIMIT}"
            ),
            failure_params=list(bound),
        )

    return builder


def _text_set_violation_condition(column: str, values, is_allowed_constraint: bool):
    if not isinstance(values, list) or not values:
        raise ExecutionUnsupportedError("集合参数需为非空列表")
    placeholders = ", ".join(f"${i + 1}" for i in range(len(values)))
    operator = "NOT IN" if is_allowed_constraint else "IN"
    bound = [str(value) for value in values]
    return f"{column}::text {operator} ({placeholders})", bound


def _v_match_regex(negated: bool):
    def builder(params: dict, table_fqn: str) -> ValidatorPlan:
        column = _column_sql(params, table_fqn)
        table = _table_identifier(table_fqn)
        regex = _require_param(params, "regex")
        operator = "!~" if negated else "~"
        name = "notMatchingCount" if negated else "matchingCount"
        sql = (
            f"SELECT COUNT(*)::bigint AS total, "
            f"COUNT(*) FILTER (WHERE {column} IS NOT NULL AND {column} {operator} $1)::bigint AS failed "
            f"FROM {table}"
        )
        return ValidatorPlan(
            sql=sql,
            params=[str(regex)],
            evaluate=_violations_evaluate(name),
            failure_sql=(
                f"SELECT * FROM {table} WHERE {column} IS NOT NULL "
                f"AND {column} {operator} $1 LIMIT {FAILED_SAMPLE_LIMIT}"
            ),
            failure_params=[str(regex)],
        )

    return builder


_VALIDATORS: dict[str, Callable[[dict, str], ValidatorPlan]] = {
    # 行数类
    "tableRowCountToEqual": _v_table_row_count_equal,
    "tableRowCountToBeBetween": _v_table_row_count_between,
    "tableColumnCountToEqual": _v_table_column_count_equal,
    "tableColumnCountToBeBetween": _v_table_column_count_between,
    "tableColumnNameToExist": _v_table_column_name_to_exist,
    "tableColumnToMatchSet": _v_table_column_to_match_set,
    # 非空/缺失类
    "columnValuesToBeNotNull": _v_not_null,
    "columnValuesMissingCount": _v_missing_count,
    # 唯一类
    "columnValuesToBeUnique": _v_unique,
    # 值域类
    "columnValuesToBeBetween": _v_between,
    "columnValueMinToBeBetween": _build_scalar_range(
        "min", "MIN", min_keys=("minValue",), max_keys=("maxValue",)
    ),
    "columnValueMaxToBeBetween": _build_scalar_range(
        "max", "MAX", min_keys=("minValue",), max_keys=("maxValue",)
    ),
    "columnValuesToMatchRegex": _v_match_regex(negated=False),
    "columnValuesToNotMatchRegex": _v_match_regex(negated=True),
    "columnValuesToBeInSet": _v_in_set(is_allowed_constraint=True),
    "columnValuesToBeNotInSet": _v_in_set(is_allowed_constraint=False),
}


def build_validator(definition_name: str, params: dict, table_fqn: str) -> ValidatorPlan:
    builder = _VALIDATORS.get(definition_name)
    if builder is None:
        raise ExecutionUnsupportedError(
            f"内置执行器不支持的定义类型: {definition_name}"
            "（支持行数/非空/唯一/值域常用类）"
        )
    return builder(params or {}, table_fqn)


# —— 连接解析（D2：服务端读原始配置，非脱敏视图） ——


def _connection_config(service) -> dict:
    payload = service.payload or {}
    service_type = str(payload.get("serviceType") or "").lower()
    if service_type not in SUPPORTED_SERVICE_TYPES:
        raise ExecutionUnsupportedError(
            f"内置执行器不支持的服务类型: {service_type or '(空)'}（本批仅 postgres）"
        )
    connection = payload.get("connection")
    if not isinstance(connection, dict):
        raise ExecutionUnsupportedError("databaseService 缺少 connection 配置")
    config = connection.get("config")
    if not isinstance(config, dict):
        config = connection
    return config


def _split_host_port(host_port: str) -> tuple[str, int]:
    text = str(host_port)
    if ":" in text:
        host, _, port = text.rpartition(":")
        if host and port.isdigit():
            return host, int(port)
    return text, 5432


async def _connect_pg(config: dict):
    host, port = _split_host_port(config.get("hostPort") or "localhost:5432")
    auth = config.get("authType") if isinstance(config.get("authType"), dict) else {}
    user_pass = auth.get("usernamePassword") if isinstance(auth, dict) else None
    if isinstance(user_pass, dict):
        username = user_pass.get("username") or config.get("username")
        password = user_pass.get("password") or config.get("password")
    else:
        username = config.get("username")
        password = config.get("password")
    try:
        return await asyncpg.connect(
            host=host,
            port=port,
            user=username,
            password=password,
            database=config.get("database"),
            server_settings={"statement_timeout": str(STATEMENT_TIMEOUT_MS)},
        )
    except (OSError, asyncpg.PostgresError) as error:
        raise ValueError(f"源库连接失败: {error}") from error


# —— 执行入口 ——


async def _require_case(session, entity_id: str):
    case = await EntityRepository(TEST_CASE_SPEC).get_by_id(session, entity_id)
    if case is None:
        raise EntityNotFoundError(f"测试用例不存在: {entity_id}")
    return case


async def _get_table(session, table_fqn: str):
    return await EntityRepository(ASSET_SPECS["table"]).get_by_fqn(session, table_fqn)


async def _get_database_service(session, service_fqn: str):
    return await EntityRepository(get_entity_spec("databaseService")).get_by_fqn(
        session, service_fqn
    )


def _definition_name(payload: dict) -> str:
    ref = (payload or {}).get("testDefinition")
    if isinstance(ref, dict):
        ref = ref.get("name")
    if not isinstance(ref, str) or not ref:
        raise ExecutionUnsupportedError("用例缺少 testDefinition 引用")
    return ref.rsplit(".", 1)[-1]


def _jsonable(value):
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def _rows_to_sample(rows) -> dict:
    if not rows:
        return {"columns": [], "rows": []}
    columns = list(rows[0].keys())
    return {"columns": columns, "rows": [[_jsonable(v) for v in row] for row in rows]}


async def execute_test_case(session, entity_id: str, *, timestamp: datetime | None = None) -> dict:
    """执行单条用例：源库跑 validator -> 结果落库（复用副作用链）-> 返回结果对象"""
    case = await _require_case(session, entity_id)
    payload = case.payload or {}
    definition_name = _definition_name(payload)

    entity_link = payload.get("entityLink")
    if not entity_link:
        raise ExecutionUnsupportedError("用例缺少 entityLink（执行器需挂载表资产）")
    from ontology.services.quality.quality_service import parse_entity_link

    entity_type, table_fqn = parse_entity_link(entity_link)
    if entity_type != "table":
        raise ExecutionUnsupportedError(f"本批执行器仅支持 table 用例（当前: {entity_type}）")

    table = await _get_table(session, table_fqn)
    if table is None:
        raise EntityNotFoundError(f"table 不存在: {table_fqn}")
    service_fqn = table_fqn.split(".")[0]
    service = await _get_database_service(session, service_fqn)
    if service is None:
        raise EntityNotFoundError(f"databaseService 不存在: {service_fqn}")

    plan = build_validator(definition_name, payload.get("parameterValues") or {}, table_fqn)

    conn = await _connect_pg(_connection_config(service))
    try:
        rows = await conn.fetch(plan.sql, *plan.params)
        status, test_result_value, passed, failed = plan.evaluate(rows)
        sample_data = None
        if status == "Failed" and plan.failure_sql is not None:
            sample_rows = await conn.fetch(plan.failure_sql, *plan.failure_params)
            sample_data = _rows_to_sample(sample_rows)
    finally:
        await conn.close()

    body: dict = {
        "timestamp": timestamp or datetime.now(trs.UTC),
        "testCaseStatus": status,
        "testResultValue": test_result_value,
        "tester": EXECUTOR_NAME,
    }
    if passed is not None:
        total = passed + failed
        body.update(
            passedRows=passed,
            failedRows=failed,
            passedRowsPercentage=_pct(passed, total),
            failedRowsPercentage=_pct(failed, total),
        )
    if sample_data is not None:
        body["sampleData"] = sample_data
        await sample_data_store.put(session, "testCase", case.fully_qualified_name, sample_data)

    result = await trs.put_result(session, case.fully_qualified_name, body)
    return {**result, "executedBy": EXECUTOR_NAME, "testDefinition": definition_name}
