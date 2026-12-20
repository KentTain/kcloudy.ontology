"""ontology inner 定时任务触发面（task/listener 瘦身：任务 inner 化）

task 进程薄壳按周期 POST 本面触发；业务执行在本进程（api 侧）后台运行，
分布式锁在任务函数内防重入。无认证（/*/inner/* 惯例）、无审计，触发
立即返回（对齐 APScheduler fire 语义）。
"""

from fastapi import APIRouter, HTTPException

from framework.tasks.background import spawn_background
from ontology.tasks.setup import (
    daily_snapshot_task,
    kpi_evaluation_task,
    profiler_task,
    web_analytics_aggregation_task,
)

router = APIRouter()

_TASK_FUNCS = {
    "daily-snapshot": ("ontology_daily_snapshot", daily_snapshot_task),
    "kpi-evaluation": ("ontology_kpi_evaluation", kpi_evaluation_task),
    "profiler": ("ontology_profiler", profiler_task),
    "web-analytics": ("ontology_web_analytics", web_analytics_aggregation_task),
}


@router.post(
    "/{task_name}",
    tags=["ontology-tasks"],
    summary="触发定时任务（后台执行立即返回；任务名白名单）。",
)
async def trigger_task(task_name: str) -> dict:
    entry = _TASK_FUNCS.get(task_name)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"未知任务: {task_name}")
    task_id, func = entry
    spawn_background(task_id, func())
    return {"task": task_id, "triggered": True}
