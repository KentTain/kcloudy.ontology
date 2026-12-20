"""本体异步任务服务单元测试（双中心批 E）

状态机（QUEUED→RUNNING→终态不可逆）、QUEUED 直接取消、RUNNING 挂旗标、
retry 创建新 job 关联 parent、提交校验任务类型与应用存在。session 走轻量
内存替身，Redis 旗标 monkeypatch。
"""

import pytest

from ontology.common.exceptions import EntityNotFoundError, EntityValidationError
from ontology.models import OmOntologyApplication, OmOntologyJob
from ontology.services.workspace.job_service import ontology_job_service


class StubSession:
    def __init__(self, rows=None):
        self.rows = {row.id: row for row in (rows or [])}
        self.added = []
        self.flushed = 0

    async def execute(self, stmt):
        class Result:
            def __init__(self, row=None, rowcount=0):
                self._row = row
                self.rowcount = rowcount

            def scalar_one_or_none(self):
                return self._row

        # Update 语句（审查修复 CAS）：模拟 WHERE status='QUEUED' 条件——仅
        # QUEUED 行被抢占写新 status（RUNNING 不受影响，返回对应 rowcount）
        if type(stmt).__name__ in ("Update", "UpdateImpl"):
            try:
                params = stmt.compile().params
            except Exception:  # noqa: BLE001
                params = {}
            new_status = next((v for k, v in params.items() if "status" in k), None)
            hit = 0
            if new_status:
                for row in self.rows.values():
                    if getattr(row, "status", None) == "QUEUED":
                        row.status = new_status
                        hit += 1
            return Result(rowcount=hit)

        # Select：单行（测试控制 rows 内容）
        return Result(self.rows.get(getattr(self, "_current_key", None)))

    async def refresh(self, obj):
        pass  # 内存对象即最新

    async def flush(self):
        self.flushed += 1

    def add(self, row):
        self.added.append(row)

    async def get(self, model, pk):
        return self.rows.get(pk)


def _app_row(name="default"):
    return OmOntologyApplication(id="app-1", tenant_id="t1", name=name, config={})


def _job_row(job_id="job-1", status="QUEUED", job_type="INFERENCE"):
    row = OmOntologyJob(
        id=job_id,
        tenant_id="t1",
        job_type=job_type,
        application_id="app-1",
        status=status,
        params={"k": 1},
    )
    return row


@pytest.fixture
def tenant(monkeypatch):
    from framework.tenant.context import TenantContext

    TenantContext.set_tenant_id("t1")
    yield "t1"
    TenantContext.clear()


@pytest.mark.asyncio
async def test_submit_validates_job_type(tenant):
    with pytest.raises(EntityValidationError, match="未知任务类型"):
        await ontology_job_service.submit_job(StubSession([_app_row()]), "default", "BAD", {}, "u1")


@pytest.mark.asyncio
async def test_submit_requires_existing_application(tenant):
    session = StubSession([])  # 无应用行
    with pytest.raises(EntityNotFoundError, match="本体应用不存在"):
        await ontology_job_service.submit_job(session, "nope", "INFERENCE", {}, "u1")


@pytest.mark.asyncio
async def test_cancel_queued_directly(tenant):
    session = StubSession([_job_row(status="QUEUED")])
    session._current_key = "job-1"
    result = await ontology_job_service.cancel_job(session, "job-1")
    assert result["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_cancel_terminal_rejected(tenant):
    session = StubSession([_job_row(status="SUCCEEDED")])
    session._current_key = "job-1"
    with pytest.raises(EntityValidationError, match="终态"):
        await ontology_job_service.cancel_job(session, "job-1")


@pytest.mark.asyncio
async def test_cancel_running_sets_flag(monkeypatch, tenant):
    session = StubSession([_job_row(status="RUNNING")])
    session._current_key = "job-1"
    captured = {}

    async def fake_get_redis():
        class FakeRedis:
            async def set(self, key, value, ex=None):
                captured["key"] = key

        return FakeRedis()

    import ontology.services.workspace.job_service as js

    monkeypatch.setattr(js, "get_redis_client", fake_get_redis, raising=False)
    result = await ontology_job_service.cancel_job(session, "job-1")
    assert result["status"] == "RUNNING"
    assert "ontology:job:cancel:t1:job-1" in captured["key"]


@pytest.mark.asyncio
async def test_retry_creates_child(tenant, monkeypatch):
    session = StubSession([_app_row(), _job_row(status="FAILED")])
    session._current_key = "job-1"

    async def fake_submit(s2, **kwargs):
        return {"parentJobId": kwargs.get("parent_job_id")}

    import ontology.services.workspace.job_service as js

    monkeypatch.setattr(js.task_service, "submit", fake_submit, raising=False)
    result = await ontology_job_service.retry_job(session, "job-1", "u1")
    assert result["parentJobId"] == "job-1"


@pytest.mark.asyncio
async def test_retry_non_terminal_rejected(tenant):
    session = StubSession([_job_row(status="RUNNING")])
    session._current_key = "job-1"
    with pytest.raises(EntityValidationError, match="终态任务可重试"):
        await ontology_job_service.retry_job(session, "job-1", "u1")


@pytest.mark.asyncio
async def test_execute_idempotent_skip_non_queued(tenant):
    session = StubSession([_job_row(status="SUCCEEDED")])
    session._current_key = "job-1"
    result = await ontology_job_service.execute_job("job-1", session)
    assert result["status"] == "SUCCEEDED"  # 直接返回不重跑


@pytest.mark.asyncio
async def test_execute_pushes_application_context(tenant):
    """审查发现①：消费者无 HTTP 依赖压栈，execute_job 须从 job 行解析应用并压
    CURRENT_APPLICATION——否则非默认应用任务静默写 default 图"""
    from ontology.services.workspace.graph_naming import (
        CURRENT_APPLICATION,
        current_workspace_graph,
    )

    app = OmOntologyApplication(id="app-1", tenant_id="t1", name="crm-app", config={})
    row = OmOntologyJob(
        id="job-9",
        tenant_id="t1",
        job_type="INDIVIDUAL_GENERATION",
        application_id="app-1",
        status="QUEUED",
        params={"rows": []},
    )
    session = StubSession([app, row])
    # _dispatch 缺 rows 校验失败也行——只验证压栈发生在执行期
    seen = {}

    import ontology.services.workspace.job_service as js

    original_dispatch = js.OntologyJobService._dispatch
    original_cancel = js.OntologyJobService._is_cancel_requested

    async def spy_dispatch(self, r, s):
        seen["app"] = CURRENT_APPLICATION.get()
        seen["graph"] = current_workspace_graph()
        return {"total": 0}

    async def no_cancel(self, r):
        return False

    js.OntologyJobService._dispatch = spy_dispatch
    js.OntologyJobService._is_cancel_requested = no_cancel
    try:
        await ontology_job_service.execute_job("job-9", session)
    finally:
        js.OntologyJobService._dispatch = original_dispatch
        js.OntologyJobService._is_cancel_requested = original_cancel
    assert seen["app"] == "crm-app"
    assert seen["graph"].endswith("/crm-app")
    # 执行完复位（finally）
    assert CURRENT_APPLICATION.get() == "default"


@pytest.mark.asyncio
async def test_mark_failed_idempotent_and_terminal_guard(tenant):
    """审查发现②：mark_failed 独立会话兜底收口——仅 QUEUED/RUNNING 可标，终态不动"""
    done = OmOntologyJob(
        id="job-done",
        tenant_id="t1",
        job_type="INFERENCE",
        application_id="app-1",
        status="SUCCEEDED",
        params={},
    )
    session = StubSession([done])
    session._current_key = "job-done"
    assert await ontology_job_service.mark_failed(session, "job-done", "x") is None

    running = OmOntologyJob(
        id="job-run",
        tenant_id="t1",
        job_type="INFERENCE",
        application_id="app-1",
        status="RUNNING",
        params={},
    )
    session2 = StubSession([running])
    session2._current_key = "job-run"
    result = await ontology_job_service.mark_failed(session2, "job-run", "boom")
    assert result["status"] == "FAILED"
    assert result["error"] == "boom"
