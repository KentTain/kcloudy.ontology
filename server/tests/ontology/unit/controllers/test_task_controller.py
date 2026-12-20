"""ontology inner 任务触发面单元测试（task/listener 瘦身）。

Controller 层测试规范：白名单命中返回触发回执、未知任务 404；
任务函数以 AsyncMock 替身注入，不触网、不落库。
"""

import pytest
from fastapi import HTTPException
from unittest.mock import AsyncMock

from ontology.controllers.inner import task_controller


@pytest.mark.asyncio
class TestTriggerTask:
    async def test_known_task_returns_ack(self, monkeypatch):
        stub = AsyncMock()
        monkeypatch.setitem(
            task_controller._TASK_FUNCS, "daily-snapshot", ("ontology_daily_snapshot", stub)
        )
        result = await task_controller.trigger_task("daily-snapshot")
        assert result == {"task": "ontology_daily_snapshot", "triggered": True}

    async def test_unknown_task_returns_404(self):
        with pytest.raises(HTTPException) as exc_info:
            await task_controller.trigger_task("no-such-task")
        assert exc_info.value.status_code == 404

    async def test_schedule_scan_whitelisted(self, monkeypatch):
        stub = AsyncMock()
        monkeypatch.setitem(
            task_controller._TASK_FUNCS,
            "schedule-scan",
            ("metadata_ingestion_schedule_scan", stub),
        )
        result = await task_controller.trigger_task("schedule-scan")
        assert result == {"task": "metadata_ingestion_schedule_scan", "triggered": True}
