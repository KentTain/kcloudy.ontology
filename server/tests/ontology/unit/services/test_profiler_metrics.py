"""profiler 直方图/valueCounts 单元测试（C10 余项 B4，add-ontology-c10-remaining 组 5）

width_bucket 分桶（N=10、min==max 单桶退化、越界桶忽略）、低基数 valueCounts
（distinct≤200 top10 截断）、单列新增指标失败 log+continue 不影响基础指标。
mock 连接 + profile_store 桩。
"""

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from ontology.services.quality import profiler_service
from ontology.services.quality.profiler_service import _is_quantifiable, build_histogram


class _FakeConn:
    """asyncpg 连接桩：按调用序返回 fetchval/fetchrow/fetch 结果"""

    def __init__(self, *, fetchvals=None, fetchrow=None, fetch_results=None):
        self._fetchvals = list(fetchvals or [])
        self._fetchrow = fetchrow
        self._fetch_results = list(fetch_results or [])
        self.fetch_calls: list[tuple] = []

    async def fetchval(self, *args):
        return self._fetchvals.pop(0) if self._fetchvals else 0

    async def fetchrow(self, *args):
        return self._fetchrow

    async def fetch(self, *args):
        self.fetch_calls.append(args)
        return self._fetch_results.pop(0) if self._fetch_results else []


def _capture_store(monkeypatch):
    captured: list[dict] = []

    class _StubStore:
        async def add(self, session, **kwargs):
            captured.append(kwargs)

    monkeypatch.setattr(profiler_service, "profile_store", _StubStore())
    return captured


@pytest.mark.unit
class TestIsQuantifiable:
    def test_numeric_types(self):
        assert _is_quantifiable(3) is True
        assert _is_quantifiable(2.5) is True
        assert _is_quantifiable(Decimal("1.5")) is True

    def test_non_numeric(self):
        assert _is_quantifiable(True) is False
        assert _is_quantifiable("5") is False
        assert _is_quantifiable(None) is False


@pytest.mark.unit
class TestBuildHistogram:
    def test_ten_buckets_positioned(self):
        rows = [
            {"bucket": 1, "count": 2},
            {"bucket": 3, "count": 5},
            {"bucket": 10, "count": 7},
        ]
        histogram = build_histogram(0, 100, rows)
        assert histogram["min"] == 0
        assert histogram["max"] == 100
        assert len(histogram["frequencies"]) == 10
        assert histogram["frequencies"] == [2, 0, 5, 0, 0, 0, 0, 0, 0, 7]
        assert len(histogram["intervals"]) == 10
        assert histogram["intervals"][0] == [0.0, 10.0]
        # 末桶右边界钉在 max（浮点误差免疫）
        assert histogram["intervals"][-1][1] == 100.0

    def test_below_min_ignored_max_clamped_to_last(self):
        # postgres 语义：value==max 落 N+1 桶——并入末桶（右闭）；
        # 低于 min 的 0 桶忽略（正常 min/max 驱动下不会出现）
        rows = [
            {"bucket": 0, "count": 99},
            {"bucket": 11, "count": 3},
            {"bucket": 5, "count": 1},
        ]
        histogram = build_histogram(0, 10, rows)
        assert histogram["frequencies"] == [0, 0, 0, 0, 1, 0, 0, 0, 0, 3]

    def test_min_equals_max_single_bucket(self):
        rows = [{"bucket": 1, "count": 42}]
        histogram = build_histogram(7, 7, rows)
        assert histogram["intervals"] == [[7, 7]]
        assert histogram["frequencies"] == [42]

    def test_decimal_inputs_jsonable(self):
        histogram = build_histogram(Decimal("1"), Decimal("2"), [{"bucket": 1, "count": 3}])
        assert histogram["min"] == 1.0
        assert histogram["max"] == 2.0


@pytest.mark.unit
@pytest.mark.asyncio
class TestProfileColumnMetrics:
    async def test_numeric_column_gets_histogram_and_value_counts(self, monkeypatch):
        captured = _capture_store(monkeypatch)
        conn = _FakeConn(
            fetchvals=[3, 4],  # null_count, distinct_count
            fetchrow={"min": 0, "max": 100},
            fetch_results=[
                [{"value": "50", "count": 8}, {"value": "10", "count": 2}],  # valueCounts top10
                [{"bucket": 1, "count": 8}, {"bucket": 10, "count": 2}],  # 直方图分桶
            ],
        )
        await profiler_service._profile_column(conn, None, "pg.s.t", "amount", None)
        metrics = captured[0]["metrics"]
        assert metrics["nullCount"] == 3
        assert metrics["distinctCount"] == 4
        assert metrics["valueCounts"] == [
            {"value": "50", "count": 8},
            {"value": "10", "count": 2},
        ]
        assert metrics["histogram"]["frequencies"] == [8, 0, 0, 0, 0, 0, 0, 0, 0, 2]
        assert len(metrics["histogram"]["intervals"]) == 10

    async def test_high_cardinality_skips_value_counts(self, monkeypatch):
        captured = _capture_store(monkeypatch)
        conn = _FakeConn(
            fetchvals=[0, 500],  # distinct > 200
            fetchrow={"min": "a", "max": "z"},  # 非数值 → 无直方图
        )
        await profiler_service._profile_column(conn, None, "pg.s.t", "name", None)
        metrics = captured[0]["metrics"]
        assert "valueCounts" not in metrics
        assert "histogram" not in metrics
        assert conn.fetch_calls == []  # 未发起任何附加查询

    async def test_histogram_failure_keeps_base_metrics(self, monkeypatch):
        captured = _capture_store(monkeypatch)

        class _BoomConn(_FakeConn):
            async def fetch(self, *args):
                if "WIDTH_BUCKET" in args[0]:
                    raise RuntimeError("numeric cast failed")
                return await super().fetch(*args)

        conn = _BoomConn(
            fetchvals=[1, 2],
            fetchrow={"min": 0, "max": 10},
            fetch_results=[[{"value": 1, "count": 5}]],
        )
        await profiler_service._profile_column(conn, None, "pg.s.t", "flag", None)
        metrics = captured[0]["metrics"]
        assert "histogram" not in metrics
        assert metrics["valueCounts"] == [{"value": 1, "count": 5}]
        assert metrics["nullCount"] == 1
