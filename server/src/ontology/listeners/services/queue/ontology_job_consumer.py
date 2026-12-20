"""本体异步任务消费者（双中心批 E）

job 行为状态源（QUEUED→RUNNING→终态），消息仅触发；幂等钩子按 job 行状态
（非 QUEUED 直接 ACK 跳过重复投递）。执行分发在 job_service.execute_job
（四类型：推理/实例生成/SHACL/发布），执行依赖全惰性导入（离线环境可启动）。
"""

import logging

from framework.tasks.consumer import TaskConsumer
from framework.tasks.store_protocol import TaskRecord

from ontology.models import OmOntologyJob

from ontology.services.workspace.job_service import JOB_TASK_QUEUE, JOB_TASK_TYPE, ontology_job_service

_logger = logging.getLogger(__name__)


class OntologyJobTaskConsumer(TaskConsumer):
    """本体异步任务消费者（四类型执行器分发见 job_service._dispatch）"""

    task_type = JOB_TASK_TYPE
    queue = JOB_TASK_QUEUE

    async def acquire(self, task: TaskRecord) -> bool:
        """幂等钩子按 job 行状态实现（审查发现⑫：空壳钩子 + 无心跳时 relay
        超时重投会让第二消费者并发双重执行）"""
        import asyncio

        from framework.database.dependencies import get_listener_session

        config = task.config_snapshot or {}
        job_id = str(config.get("jobId") or task.id)
        async with get_listener_session() as session:
            row = await session.get(OmOntologyJob, job_id)
            return row is not None and row.status == "QUEUED"

    async def execute(self, task: TaskRecord, ctx) -> None:
        import asyncio

        from framework.database.dependencies import get_listener_session

        config = task.config_snapshot or {}
        job_id = str(config.get("jobId") or task.id)
        try:
            # 心跳旁路（审查发现⑫）：长任务不喂心跳会被 relay 按超时重置重投
            heartbeat_task = None
            if ctx is not None:

                async def _heartbeat_loop():
                    import asyncio

                    while True:
                        await ctx.heartbeat()
                        await asyncio.sleep(60)

                heartbeat_task = asyncio.ensure_future(_heartbeat_loop())
            try:
                async with get_listener_session() as session:
                    result = await ontology_job_service.execute_job(job_id, session)
                    await session.commit()
            finally:
                if heartbeat_task is not None:
                    heartbeat_task.cancel()
        except Exception as exc:
            # 审查发现②：原会话在异常路径回滚，FAILED 落库被吞——另开会话兜底
            # 收口（幂等：仅 QUEUED/RUNNING 可标），任务不永停排队
            try:
                async with get_listener_session() as session:
                    await ontology_job_service.mark_failed(
                        session, job_id, f"{type(exc).__name__}: {exc}"
                    )
                    await session.commit()
            except Exception:  # noqa: BLE001 兜底失败仅记日志，交框架重试策略
                _logger.exception(f"本体任务失败收口落库失败: job={job_id}")
            raise
        _logger.info(f"本体任务完成: {config.get('jobType')} job={job_id} status={result.get('status')}")


ontology_job_task_consumer = OntologyJobTaskConsumer()


async def setup_ontology_job_consumer() -> None:
    await ontology_job_task_consumer.start()


async def cleanup_ontology_job_consumer() -> None:
    await ontology_job_task_consumer.stop()
