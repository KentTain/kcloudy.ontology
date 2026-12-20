/**
 * 管线运维面板单元测试（二期 6.3）：run 列表/日志抽屉/终止/进度流。
 * Modal/Sheet 走 Radix Portal：open + attachTo(document.body) + flushPromises
 * 后从 document.body 查询（jsdom 测试法）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/catalog/pipeline", () => ({
  listPipelineStatus: vi.fn(),
  deletePipelineRun: vi.fn(),
  deployPipeline: vi.fn(),
  getPipelineLog: vi.fn(),
  killPipelineRuns: vi.fn(),
  pipelineProgressStreamPath: vi.fn(
    (fqn: string, runId: string) =>
      `/ontology/api/v1/ingestionPipelines/progress/${fqn}/stream/${runId}`
  ),
  togglePipelineIngestion: vi.fn(),
}));

vi.mock("@/framework/api/sse", () => ({
  consumeSse: vi.fn((_path: string, options: { onEvent: (message: unknown) => void }) => {
    options.onEvent({
      event: "progress",
      data: { runId: "r9", progress: { progress: 0.42, stage: "scanning" } },
      id: "5",
    });
    // 长连接挂起不 resolve，组件关闭时经 abort 退出
    return new Promise<void>(() => {});
  }),
}));

vi.mock("@/framework/utils/feedback", async () => {
  const actual = await vi.importActual("@/framework/utils/feedback");
  return { ...actual, confirmAction: vi.fn(async () => true) };
});

import {
  deletePipelineRun,
  getPipelineLog,
  killPipelineRuns,
  listPipelineStatus,
} from "@/ontology/api/catalog/pipeline";
import PipelineOpsDialog from "@/ontology/components/catalog/PipelineOpsDialog.vue";

const PIPELINE = {
  id: "p1",
  name: "pg_crm_daily",
  fullyQualifiedName: "svc.pg.pg_crm_daily",
  enabled: true,
};

function _mount() {
  return mount(PipelineOpsDialog, {
    props: { pipeline: PIPELINE, open: true, onChanged: vi.fn() },
    attachTo: document.body,
  });
}

function body() {
  return document.body;
}

async function clickBodyButton(testId: string) {
  const button = body().querySelector(`[data-testid="${testId}"]`);
  expect(button, `button ${testId} 应渲染`).toBeTruthy();
  (button as HTMLElement).click();
  await flushPromises();
  await flushPromises();
}

describe("PipelineOpsDialog 运维面板", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  it("渲染运维操作与 run 列表", async () => {
    vi.mocked(listPipelineStatus).mockResolvedValueOnce([
      {
        runId: "r1",
        executionStatus: [{ executionStatus: "success", startTime: 1, endTime: 2 }],
      },
    ]);
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    const text = body().textContent ?? "";
    expect(text).toContain("运维面板");
    expect(text).toContain("部署");
    expect(text).toContain("r1");
    expect(text).toContain("success");
    wrapper.unmount();
  });

  it("日志抽屉读取日志正文", async () => {
    vi.mocked(listPipelineStatus).mockResolvedValueOnce([
      { runId: "r1", executionStatus: [{ executionStatus: "success" }] },
    ]);
    vi.mocked(getPipelineLog).mockResolvedValueOnce("hello pipeline log");
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    await clickBodyButton("run-log-r1");
    expect(getPipelineLog).toHaveBeenCalledWith("svc.pg.pg_crm_daily", "r1");
    expect(body().textContent).toContain("hello pipeline log");
    wrapper.unmount();
  });

  it("日志缺失时降级提示", async () => {
    vi.mocked(listPipelineStatus).mockResolvedValueOnce([
      { runId: "r1", executionStatus: [{ executionStatus: "success" }] },
    ]);
    vi.mocked(getPipelineLog).mockRejectedValueOnce(new Error("404"));
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    await clickBodyButton("run-log-r1");
    expect(body().textContent).toContain("日志已过期或不存在");
    wrapper.unmount();
  });

  it("终止运行经确认后调用 kill", async () => {
    vi.mocked(listPipelineStatus).mockResolvedValue([]);
    const onChanged = vi.fn();
    const wrapper = mount(PipelineOpsDialog, {
      props: { pipeline: PIPELINE, open: true, onChanged },
      attachTo: document.body,
    });
    await flushPromises();
    await flushPromises();
    await clickBodyButton("ops-kill");
    expect(killPipelineRuns).toHaveBeenCalledWith("p1");
    expect(onChanged).toHaveBeenCalled();
    wrapper.unmount();
  });

  it("删除运行记录调用 DELETE 端点", async () => {
    vi.mocked(listPipelineStatus).mockResolvedValue([
      { runId: "r1", executionStatus: [{ executionStatus: "success" }] },
    ]);
    vi.mocked(deletePipelineRun).mockResolvedValueOnce(undefined);
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    await clickBodyButton("run-delete-r1");
    expect(deletePipelineRun).toHaveBeenCalledWith("svc.pg.pg_crm_daily", "r1");
    wrapper.unmount();
  });

  it("运行中 run 订阅 SSE 进度流并渲染百分比", async () => {
    vi.mocked(listPipelineStatus).mockResolvedValue([
      { runId: "r9", executionStatus: [{ executionStatus: "running" }] },
    ]);
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    await flushPromises();
    expect(body().textContent).toContain("42%");
    expect(body().textContent).toContain("scanning");
    wrapper.unmount();
  });
});
