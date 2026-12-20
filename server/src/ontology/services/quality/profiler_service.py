"""表画像周期服务（C4 任务组 5，design D2/D6；C10 余项 B4 增量）

扫描 payload.tableProfilerConfig 非空的 table 实体，经其 databaseService
连接（postgres 路径）对源库执行画像 SQL：表级 rowCount/columnCount + 逐列
nullCount/distinct/min/max，写 om_profile（profiled_at 批次统一值）。
单表/单列失败 log+continue，不中断批次（快照任务失败语义先例）。

C10 余项 B4：逐列附加直方图（数值列 width_bucket N=10，min==max 单桶退化）
与 valueCounts（低基数列 distinct≤200 取 top10 频次）；两项新增指标各自
独立 try/except，单指标失败不影响基础指标落库。
"""

from datetime import UTC, datetime
from decimal import Decimal

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ontology.models.asset import TableEntity
from ontology.services.quality import quality_execution_service as qes
from ontology.services.entity.data_plane_store import profile_store

_logger = logger.bind(name=__name__)

# 直方图桶数（OM 对齐 N=10）；valueCounts 低基数门槛与截断条数
HISTOGRAM_BUCKETS = 10
VALUE_COUNTS_MAX_DISTINCT = 200
VALUE_COUNTS_LIMIT = 10


def _is_quantifiable(value) -> bool:
    """数值可分桶判定（bool 是 int 子类需显式排除；str/None 不可）"""
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def _value_jsonable(value):
    """valueCounts 取值 JSON 归一：Decimal→float，其余原生标量保形，复杂类型降 str"""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def build_histogram(min_value, max_value, bucket_rows) -> dict:
    """width_bucket 聚合行 → OM 同形直方图（design §6）

    intervals 为 [start, end] 对 ×10、frequencies 对位频次；width_bucket
    对 value==max 返回 N+1 桶（postgres 语义）——并入末桶（末桶右闭），
    低于 min 的 0 桶忽略；min==max 单桶退化（桶频次=非空计数）；
    Decimal 入参归一 float（metrics JSONB 可序列化）。
    """
    low = float(min_value)
    high = float(max_value)
    if low == high:
        total = sum(int(row["count"]) for row in bucket_rows)
        return {"min": low, "max": high, "intervals": [[low, high]], "frequencies": [total]}
    width = (high - low) / HISTOGRAM_BUCKETS
    frequencies = [0] * HISTOGRAM_BUCKETS
    for row in bucket_rows:
        bucket = int(row["bucket"])
        if bucket < 1:
            continue
        frequencies[min(bucket, HISTOGRAM_BUCKETS) - 1] = int(row["count"])
    intervals = [
        [low + index * width, high if index == HISTOGRAM_BUCKETS - 1 else low + (index + 1) * width]
        for index in range(HISTOGRAM_BUCKETS)
    ]
    return {"min": low, "max": high, "intervals": intervals, "frequencies": frequencies}


def _profiler_enabled(table: TableEntity) -> bool:
    config = (table.payload or {}).get("tableProfilerConfig")
    if not config:
        return False
    if isinstance(config, dict):
        return bool(config.get("enabled", True))
    return True


async def _source_columns(conn, table_fqn: str) -> list[str]:
    rows = await conn.fetch(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = $1 AND table_name = $2 ORDER BY ordinal_position",
        *qes._schema_table_names(table_fqn),
    )
    return [row["column_name"] for row in rows]


async def _profile_column(conn, session, table_fqn: str, column: str, profiled_at: datetime) -> None:
    table = qes._table_identifier(table_fqn)
    try:
        quoted = qes._quote(column)
        null_count = await conn.fetchval(
            f"SELECT COUNT(*)::bigint FROM {table} WHERE {quoted} IS NULL"
        )
        distinct_count = await conn.fetchval(
            f"SELECT COUNT(DISTINCT {quoted})::bigint FROM {table}"
        )
        min_max = await conn.fetchrow(
            f"SELECT MIN({quoted}) AS min, MAX({quoted}) AS max FROM {table}"
        )
    except Exception as error:
        # 单列不支持（如 jsonb min/max、异常标识符）不中断批次
        _logger.warning(f"列画像跳过: {table_fqn}.{column} ({error})")
        return
    metrics = {
        "nullCount": int(null_count or 0),
        "distinctCount": int(distinct_count or 0),
        "min": qes._jsonable(min_max["min"]),
        "max": qes._jsonable(min_max["max"]),
    }
    # C10 余项 B4：低基数列 valueCounts（distinct≤200 取 top10 频次，design §6）
    if distinct_count is not None and int(distinct_count) <= VALUE_COUNTS_MAX_DISTINCT:
        try:
            value_rows = await conn.fetch(
                f"SELECT {quoted} AS value, COUNT(*)::bigint AS count "
                f"FROM {table} WHERE {quoted} IS NOT NULL "
                f"GROUP BY 1 ORDER BY 2 DESC LIMIT {VALUE_COUNTS_LIMIT}"
            )
            metrics["valueCounts"] = [
                {"value": _value_jsonable(row["value"]), "count": int(row["count"])}
                for row in value_rows
            ]
        except Exception as error:
            _logger.warning(f"列画像 valueCounts 跳过: {table_fqn}.{column} ({error})")
    # 数值列直方图（width_bucket N=10；min==max 时 width 为 0 会除零，单桶退化直取非空计数）
    min_value, max_value = min_max["min"], min_max["max"]
    if _is_quantifiable(min_value) and _is_quantifiable(max_value):
        try:
            if min_value == max_value:
                non_null_count = await conn.fetchval(
                    f"SELECT COUNT(*)::bigint FROM {table} WHERE {quoted} IS NOT NULL"
                )
                metrics["histogram"] = build_histogram(
                    min_value, max_value, [{"bucket": 1, "count": int(non_null_count or 0)}]
                )
            else:
                bucket_rows = await conn.fetch(
                    f"SELECT WIDTH_BUCKET({quoted}::numeric, $1, $2, {HISTOGRAM_BUCKETS}) "
                    f"AS bucket, COUNT(*)::bigint AS count FROM {table} "
                    f"WHERE {quoted} IS NOT NULL GROUP BY 1 ORDER BY 1",
                    float(min_value),
                    float(max_value),
                )
                metrics["histogram"] = build_histogram(min_value, max_value, bucket_rows)
        except Exception as error:
            _logger.warning(f"列画像直方图跳过: {table_fqn}.{column} ({error})")
    await profile_store.add(
        session,
        profile_type="column",
        fqn=table_fqn,
        profiled_at=profiled_at,
        column_name=column,
        metrics=metrics,
    )


async def _profile_table(session: AsyncSession, table: TableEntity, profiled_at: datetime) -> bool:
    """单表画像：连接/解析失败记日志返回 False（调用方跳过）"""
    table_fqn = table.fully_qualified_name
    try:
        service = await qes._get_database_service(session, table_fqn.split(".", 1)[0])
        if service is None:
            _logger.warning(f"画像跳过（databaseService 不存在）: {table_fqn}")
            return False
        conn = await qes._connect_pg(qes._connection_config(service))
    except ValueError as error:
        _logger.warning(f"画像跳过（{error}）: {table_fqn}")
        return False
    try:
        columns = await _source_columns(conn, table_fqn)
        row_count = await conn.fetchval(
            f"SELECT COUNT(*)::bigint FROM {qes._table_identifier(table_fqn)}"
        )
        await profile_store.add(
            session,
            profile_type="table",
            fqn=table_fqn,
            profiled_at=profiled_at,
            metrics={"rowCount": int(row_count or 0), "columnCount": len(columns)},
        )
        for column in columns:
            await _profile_column(conn, session, table_fqn, column, profiled_at)
    finally:
        await conn.close()
    return True


async def run_profiling(session: AsyncSession) -> dict:
    """扫描启用画像的表逐表产出（批次 profiled_at 统一；单表失败跳过）"""
    tables = (
        await session.execute(
            select(TableEntity).where(TableEntity.deleted.is_(False))
        )
    ).scalars().all()
    enabled = [t for t in tables if _profiler_enabled(t)]
    profiled_at = datetime.now(UTC)
    profiled = 0
    for table in enabled:
        try:
            if await _profile_table(session, table, profiled_at):
                profiled += 1
        except Exception as error:
            _logger.warning(f"画像跳过（{error}）: {table.fully_qualified_name}")
    return {
        "enabled": len(enabled),
        "profiled": profiled,
        "skipped": len(enabled) - profiled,
        "profiledAt": profiled_at.isoformat(),
    }
