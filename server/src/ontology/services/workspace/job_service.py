"""本体异步任务服务（双中心批 E）

job 行为状态源（终态不可逆），framework/tasks 消息仅触发执行；cancel 走
Redis 旗标（执行循环周期检查），retry 创建新 job 关联 parent（不改旧状态）。
执行器按 job_type 分发到既有 workspace 同步服务：INFERENCE→inference_service
（物化）、INDIVIDUAL_GENERATION→individual_service.generate、
SHACL_VALIDATION→shacl_service、RELEASE_PUBLISH→release_service.publish。
"""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from framework.cache.dependencies import get_redis_client
from framework.tasks.service import task_service
from framework.tenant.context import TenantContext

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.models import JOB_TERMINAL_STATUSES, JOB_TYPES, OmOntologyApplication, OmOntologyJob
from ontology.services.workspace.graph_naming import (
    CURRENT_APPLICATION,
    DEFAULT_APPLICATION,
    set_current_application,
)

JOB_TASK_TYPE = "ontology_job"
JOB_TASK_QUEUE = "ontology_job_tasks"
CANCEL_KEY_PREFIX = "ontology:job:cancel:"


def _require_tenant() -> str:
    tenant_id = TenantContext.get_tenant_id()
    if not tenant_id:
        raise EntityValidationError("本体任务要求租户上下文")
    return tenant_id


def _row_to_dict(row: OmOntologyJob) -> dict[str, Any]:
    return {
        "id": row.id,
        "jobType": row.job_type,
        "applicationId": row.application_id,
        "status": row.status,
        "params": row.params or {},
        "result": row.result,
        "error": row.error,
        "processed": row.processed,
        "total": row.total,
        "parentJobId": row.parent_job_id,
        "jobId": row.id,
        "submittedAt": row.submitted_at.isoformat() if row.submitted_at else None,
        "startedAt": row.started_at.isoformat() if row.started_at else None,
        "finishedAt": row.finished_at.isoformat() if row.finished_at else None,
    }


class OntologyJobService:
    """本体异步任务：提交/查询/取消/重试 + 消费侧执行器分发"""

    async def list_jobs(
        self,
        session: AsyncSession,
        application_name: str | None = None,
        job_type: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        tenant_id = _require_tenant()
        stmt = select(OmOntologyJob).where(OmOntologyJob.tenant_id == tenant_id)
        # 审查发现⑤：路径挂应用段但未过滤——页面承诺「当前应用的任务」
        if application_name:
            app = (
                await session.execute(
                    select(OmOntologyApplication.id).where(
                        OmOntologyApplication.tenant_id == tenant_id,
                        OmOntologyApplication.name == application_name,
                    )
                )
            ).scalar_one_or_none()
            stmt = stmt.where(OmOntologyJob.application_id == (app or "__none__"))
        if job_type:
            stmt = stmt.where(OmOntologyJob.job_type == job_type)
        if status:
            stmt = stmt.where(OmOntologyJob.status == status)
        rows = (
            (await session.execute(stmt.order_by(OmOntologyJob.submitted_at.desc()).limit(limit)))
            .scalars()
            .all()
        )
        return [_row_to_dict(row) for row in rows]

    async def get_job(self, session: AsyncSession, job_id: str, application_name: str | None = None) -> dict[str, Any]:
        row = await self._get_row(session, job_id)
        await self._check_application(session, row, application_name)
        return _row_to_dict(row)

    async def _check_application(self, session: AsyncSession, row: OmOntologyJob, application_name: str | None) -> None:
        """审查发现⑤：路径挂应用段的端点须校验任务归属（应用 A 页不可见/操作
        应用 B 的任务）；缺省（默认应用直通场景）不校验"""
        if not application_name or application_name == DEFAULT_APPLICATION:
            return
        from ontology.services.workspace.application_service import ontology_application_service

        app = await ontology_application_service.get_application_row(session, application_name)
        if row.application_id != app.id:
            raise EntityNotFoundError(f"任务不存在于应用 {application_name}: {row.id}")

    async def submit_job(
        self,
        session: AsyncSession,
        application_name: str,
        job_type: str,
        params: dict[str, Any],
        user_id: str,
        parent_job_id: str | None = None,
    ) -> dict[str, Any]:
        """事务内写 job 行 + 任务行/消息原子一致（framework/tasks 纪律）"""
        if job_type not in JOB_TYPES:
            raise EntityValidationError(f"未知任务类型: {job_type}")
        tenant_id = _require_tenant()
        # 审查发现⑩：复用 application_service 既有查询（语义与 404 文案同源）
        from ontology.services.workspace.application_service import ontology_application_service

        app = await ontology_application_service.get_application_row(session, application_name)
        row = OmOntologyJob(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            job_type=job_type,
            application_id=app.id,
            status="QUEUED",
            params=params,
            parent_job_id=parent_job_id,
        )
        row.created_by = user_id
        session.add(row)
        await session.flush()

        # 任务行与消息原子一致（framework/tasks 纪律）
        await task_service.submit(
            session,
            task_type=JOB_TASK_TYPE,
            queue=JOB_TASK_QUEUE,
            config_snapshot={"jobId": row.id, "applicationName": application_name, "jobType": job_type},
            tenant_id=tenant_id,
            created_by=user_id,
            resource_type="ontology_job",
            resource_id=row.id,
        )
        return _row_to_dict(row)

    async def cancel_job(self, session: AsyncSession, job_id: str, application_name: str | None = None) -> dict[str, Any]:
        """请求取消：CAS 置 CANCELLED 或挂 Redis 旗标（RUNNING 由执行循环收口）。
        审查发现⑪：QUEUED 直写与消费者延迟提交构成 last-writer-wins——改 CAS
        （UPDATE ... WHERE status IN (QUEUED,RUNNING)），抢占失败说明消费者已拾取，
        转挂旗标路径"""
        row = await self._get_row(session, job_id)
        await self._check_application(session, row, application_name)
        if row.status in JOB_TERMINAL_STATUSES:
            raise EntityValidationError(f"任务已终态（{row.status}），不可取消")
        from sqlalchemy import update

        # CAS 仅抢占 QUEUED（消费者未拾取）；RUNNING 由消费者执行循环检查
        # 旗标收口（消费者内存对象在事务提交时最后写赢，直写会被覆盖）
        result = await session.execute(
            update(OmOntologyJob)
            .where(OmOntologyJob.id == job_id, OmOntologyJob.status == "QUEUED")
            .values(status="CANCELLED")
        )
        if result.rowcount:
            await session.flush()
            await self._mark_finished(row)
            row.status = "CANCELLED"
            return _row_to_dict(row)
        # RUNNING：挂取消旗标，执行循环检查后收口
        redis = await get_redis_client()
        await redis.set(f"{CANCEL_KEY_PREFIX}{row.tenant_id}:{row.id}", "1", ex=3600)
        return _row_to_dict(row)

    async def retry_job(self, session: AsyncSession, job_id: str, user_id: str, application_name: str | None = None) -> dict[str, Any]:
        """终态任务重提原参数（创建新 job 关联 parent，不改旧状态）"""
        row = await self._get_row(session, job_id)
        await self._check_application(session, row, application_name)
        if row.status not in JOB_TERMINAL_STATUSES:
            raise EntityValidationError("仅终态任务可重试")
        app = await session.get(OmOntologyApplication, row.application_id)
        if app is None:
            raise EntityNotFoundError("原任务所属应用不存在")
        return await self.submit_job(
            session, app.name, row.job_type, dict(row.params or {}), user_id, parent_job_id=row.id
        )

    # ---------- 消费侧 ----------

    async def execute_job(self, job_id: str, session: AsyncSession) -> dict[str, Any]:
        """消费者入口：状态机推进 + 分发执行 + 终态收口（取消检查贯穿）

        从 job 行解析所属应用并压请求级应用上下文（审查发现①：消费者运行在
        listener 进程，无 HTTP 依赖压栈，不压栈则非默认应用任务静默写 default 图）。
        """
        row = await session.get(OmOntologyJob, job_id)
        if row is None:
            raise EntityNotFoundError(f"任务不存在: {job_id}")
        if row.status != "QUEUED":
            return _row_to_dict(row)  # 幂等：重复投递直接跳过
        app = await session.get(OmOntologyApplication, row.application_id)
        app_name = app.name if app is not None else DEFAULT_APPLICATION
        token = set_current_application(app_name)
        # 审查发现⑫：QUEUED→RUNNING 用 CAS 抢占（非原子检查在 relay 超时重投时
        # 会让第二消费者并发双重执行）
        from sqlalchemy import update

        claimed = await session.execute(
            update(OmOntologyJob)
            .where(OmOntologyJob.id == job_id, OmOntologyJob.status == "QUEUED")
            .values(status="RUNNING", started_at=func.now())
        )
        if not claimed.rowcount:
            CURRENT_APPLICATION.reset(token)
            return _row_to_dict(row)  # 已被其他消费者拾取/终态——幂等跳过
        await session.refresh(row)
        try:
            result = await self._dispatch(row, session)
            if await self._is_cancel_requested(row):
                row.status = "CANCELLED"
            else:
                row.status = "SUCCEEDED"
                row.result = result
            row.processed = int((result or {}).get("total", 0)) or row.processed
        except Exception as exc:  # noqa: BLE001 失败收口后重抛交由框架重试策略
            if await self._is_cancel_requested(row):
                row.status = "CANCELLED"
            else:
                row.status = "FAILED"
                row.error = f"{type(exc).__name__}: {exc}"[:2000]
            await session.flush()
            await self._mark_finished(row)
            raise
        finally:
            CURRENT_APPLICATION.reset(token)
        await session.flush()
        await self._mark_finished(row)
        return _row_to_dict(row)

    async def mark_failed(self, session: AsyncSession, job_id: str, error: str) -> dict[str, Any] | None:
        """独立事务标 FAILED（审查发现②：消费者异常路径原会话回滚会吞掉
        FAILED 落库，任务永停排队——消费者捕获后另开会话兜底收口）。幂等：
        仅 QUEUED/RUNNING 可标，终态/不存在返回 None。"""
        row = await session.get(OmOntologyJob, job_id)
        if row is None or row.status in JOB_TERMINAL_STATUSES:
            return None
        row.status = "FAILED"
        row.error = error[:2000]
        await session.flush()
        await self._mark_finished(row)
        return _row_to_dict(row)

    async def _dispatch(self, row: OmOntologyJob, session: AsyncSession) -> dict[str, Any]:
        # 延迟 import：执行器均为 workspace 域服务（Fuseki/Postgres 依赖惰性化）
        params = dict(row.params or {})
        if row.job_type == "INFERENCE":
            from ontology.services.workspace.inference_service import ontology_inference_service

            return await ontology_inference_service.run(params)
        if row.job_type == "INDIVIDUAL_GENERATION":
            from ontology.services.workspace.individual_service import ontology_individual_service

            return await ontology_individual_service.generate_individuals(params)
        if row.job_type == "SHACL_VALIDATION":
            from ontology.services.workspace.shacl_service import ontology_shacl_service

            return await ontology_shacl_service.validate(params)
        if row.job_type == "RELEASE_PUBLISH":
            from ontology.services.workspace.release_service import ontology_release_service

            release_id = str(params.get("releaseId") or "")
            if not release_id:
                raise EntityValidationError("RELEASE_PUBLISH 任务缺 releaseId")
            return await ontology_release_service.publish_release(release_id)
        raise EntityValidationError(f"未知任务类型: {row.job_type}")

    async def _get_row(self, session: AsyncSession, job_id: str) -> OmOntologyJob:
        tenant_id = _require_tenant()
        row = (
            await session.execute(
                select(OmOntologyJob).where(
                    OmOntologyJob.tenant_id == tenant_id,
                    OmOntologyJob.id == job_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise EntityNotFoundError(f"任务不存在: {job_id}")
        return row

    async def _is_cancel_requested(self, row: OmOntologyJob) -> bool:
        redis = await get_redis_client()
        return bool(await redis.get(f"{CANCEL_KEY_PREFIX}{row.tenant_id}:{row.id}"))

    async def _mark_finished(self, row: OmOntologyJob) -> None:
        from datetime import datetime, timezone

        if row.status in JOB_TERMINAL_STATUSES and row.finished_at is None:
            row.finished_at = datetime.now(timezone.utc)


ontology_job_service = OntologyJobService()
