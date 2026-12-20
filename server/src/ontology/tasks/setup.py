"""ontology 模块定时任务（三期 3.1/3.4；C4 任务组 5）

- 每日资产统计快照（om_report_data 幂等覆盖）
- KPI 周期评估（om_kpi_result 产出，produced_at 标示新鲜度）
- 表画像周期产出（om_profile，profiled_at 批次标示；单表失败跳过）

失败语义：任务函数抛错由 APScheduler 记录告警，不影响下次调度；
KPI 定义 CRUD 不依赖任务可用（design D3 降级语义）。
"""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger

_logger = logger.bind(name=__name__)

_local_scheduler: AsyncIOScheduler | None = None


async def daily_snapshot_task() -> None:
    from framework.database.core.engine import get_session

    from ontology.services.insights.insights_kpi_service import run_daily_snapshot

    async with get_session() as session:
        result = await run_daily_snapshot(session)
        await session.commit()
        _logger.info(f"每日资产快照完成: {result}")


async def kpi_evaluation_task() -> None:
    from framework.database.core.engine import get_session

    from ontology.services.insights.insights_kpi_service import evaluate_kpis

    async with get_session() as session:
        results = await evaluate_kpis(session)
        await session.commit()
        _logger.info(f"KPI 评估完成: {len(results)} 项")


async def profiler_task() -> None:
    from framework.database.core.engine import get_session

    from ontology.services.quality.profiler_service import run_profiling

    async with get_session() as session:
        result = await run_profiling(session)
        await session.commit()
        _logger.info(f"表画像批次完成: {result}")


async def web_analytics_aggregation_task() -> None:
    from framework.database.core.engine import get_session

    from ontology.services.insights.analytics_service import aggregate_daily_events

    async with get_session() as session:
        result = await aggregate_daily_events(session)
        await session.commit()
        _logger.info(f"Web 使用分析聚合完成: {result}")


# 采集扫描任务迁 metadata_ingestion/tasks/setup.py（MI 底座化批 B8）；
# 远程调度经 /metadata_ingestion/inner/v1/tasks/schedule-scan 触发

local_tasks = [
    (daily_snapshot_task, "ontology_daily_snapshot", {"hours": 24}),
    (kpi_evaluation_task, "ontology_kpi_evaluation", {"hours": 1}),
    (profiler_task, "ontology_profiler_task", {"hours": 24}),
    (web_analytics_aggregation_task, "ontology_web_analytics_aggregation", {"hours": 24}),
]


async def setup_tasks() -> None:
    global _local_scheduler

    _local_scheduler = AsyncIOScheduler(
        timezone="Asia/Shanghai",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=60,
    )
    for func, task_id, trigger_args in local_tasks:
        _local_scheduler.add_job(
            func, "interval", id=task_id, replace_existing=True,
            max_instances=1, coalesce=True, **trigger_args,
        )
    _local_scheduler.start()
    _logger.info(f"ontology 本地调度器已启动，共 {len(local_tasks)} 个任务")


async def cleanup_tasks() -> None:
    if _local_scheduler and _local_scheduler.running:
        _local_scheduler.shutdown(wait=True)
    _logger.info("ontology 调度器已停止")
