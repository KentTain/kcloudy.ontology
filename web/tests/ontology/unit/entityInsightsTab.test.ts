/**
 * 洞察 tab 单元测试（C2 任务 3.5，D6 聚合）
 * 关联管线逐条 metrics/executionTrend/pipelineStatus 前端合并 /
 * 成功率与趋势合并 / 最近运行截取 / 无管线与无运行双空态 / 部分失败容错
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/catalog/pipeline", () => ({
  listIngestionPipelines: vi.fn(),
  getPipelineMetrics: vi.fn(),
  getPipelineExecutionTrend: vi.fn(),
  listPipelineStatus: vi.fn(),
}));

import {
  getPipelineExecutionTrend,
  getPipelineMetrics,
  listIngestionPipelines,
  listPipelineStatus,
} from "@/ontology/api/catalog/pipeline";
import EntityInsightsTab from "@/ontology/components/detail/EntityInsightsTab.vue";

function mountTab() {
  return mount(EntityInsightsTab, {
    props: {
      entityType: "databaseService",
      fqn: "postgres.prod",
      entity: { id: "s1", name: "postgres.prod" },
    },
  });
}

const PIPELINES = [
  {
    id: "p1",
    name: "pg_crm_daily",
    fullyQualifiedName: "postgres.prod.pg_crm_daily",
    displayName: "CRM 日常摄取",
    service: { name: "postgres.prod" },
  },
  {
    id: "p2",
    name: "pg_finance",
    fullyQualifiedName: "postgres.prod.pg_finance",
    service: { name: "postgres.prod" },
  },
];

function mockAggregates() {
  vi.mocked(listIngestionPipelines).mockResolvedValue(PIPELINES as never);
  vi.mocked(getPipelineMetrics).mockImplementation(async (fqn: string) =>
    fqn.endsWith("pg_crm_daily")
      ? { totalRuns: 10, successful: 8, failed: 1, pending: 1, skipped: 0 }
      : { totalRuns: 5, successful: 3, failed: 2, pending: 0, skipped: 0 }
  );
  vi.mocked(getPipelineExecutionTrend).mockImplementation(async (fqn: string) =>
    fqn.endsWith("pg_crm_daily")
      ? {
          data: [
            { date: "2026-09-26", totalRuns: 4, successful: 3, failed: 1, pending: 0, skipped: 0 },
            { date: "2026-09-25", totalRuns: 6, successful: 5, failed: 0, pending: 1, skipped: 0 },
          ],
          dataAvailable: true,
        }
      : {
          data: [
            { date: "2026-09-26", totalRuns: 2, successful: 1, failed: 1, pending: 0, skipped: 0 },
          ],
          dataAvailable: true,
        }
  );
  vi.mocked(listPipelineStatus).mockImplementation((async (fqn: string, _limit?: number) =>
    fqn.endsWith("pg_crm_daily")
      ? [
          {
            runId: "r1",
            executionStatus: [{ executionStatus: "success", startTime: "2026-09-26T10:00:00Z" }],
          },
          { runId: "r2", executionStatus: [{ executionStatus: "failed" }] },
        ]
      : [{ runId: "r3", executionStatus: [{ executionStatus: "success" }] }]) as never);
}

describe("EntityInsightsTab 洞察 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("无关联管线时空态且不发统计查询", async () => {
    vi.mocked(listIngestionPipelines).mockResolvedValue([]);
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.find('[data-testid="insights-empty"]').exists()).toBe(true);
    expect(getPipelineMetrics).not.toHaveBeenCalled();
  });

  it("三卡片聚合：跨管线成功率/按天趋势合并/最近运行列表", async () => {
    mockAggregates();
    const wrapper = mountTab();
    await flushPromises();

    // 成功率 = (8+3)/(10+5) = 73%
    const rate = wrapper.find('[data-testid="insights-success-rate"]');
    expect(rate.text()).toContain("73%");
    expect(rate.text()).toContain("总运行 15");
    expect(rate.text()).toContain("成功 11");
    expect(rate.text()).toContain("失败 3");

    // 趋势按天合并：09-26 = 4+2 条，09-25 = 6 条，升序
    const day1 = wrapper.find('[data-testid="insights-trend-row-2026-09-25"]');
    const day2 = wrapper.find('[data-testid="insights-trend-row-2026-09-26"]');
    expect(day1.exists()).toBe(true);
    expect(day2.exists()).toBe(true);
    expect(day2.text()).toContain("6");

    // 最近运行两管线合计 3 条
    for (const runId of ["r1", "r2", "r3"]) {
      expect(wrapper.find(`[data-testid="insights-run-row-${runId}"]`).exists()).toBe(true);
    }
    expect(wrapper.find('[data-testid="insights-run-row-r1"]').text()).toContain("CRM 日常摄取");
  });

  it("有关联管线但零运行时展示无记录空态", async () => {
    vi.mocked(listIngestionPipelines).mockResolvedValue(PIPELINES as never);
    vi.mocked(getPipelineMetrics).mockResolvedValue({
      totalRuns: 0,
      successful: 0,
      failed: 0,
      pending: 0,
      skipped: 0,
    });
    vi.mocked(getPipelineExecutionTrend).mockResolvedValue({ data: [], dataAvailable: false });
    vi.mocked(listPipelineStatus).mockResolvedValue([]);
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.find('[data-testid="insights-no-runs"]').exists()).toBe(true);
  });

  it("单管线统计端点失败时其余管线数据照常聚合", async () => {
    mockAggregates();
    vi.mocked(getPipelineMetrics).mockImplementation(async (fqn: string) => {
      if (fqn.endsWith("pg_crm_daily")) throw new Error("500");
      return { totalRuns: 5, successful: 3, failed: 2, pending: 0, skipped: 0 };
    });
    const wrapper = mountTab();
    await flushPromises();

    // p1 metrics 失败仅跳过，p2 数据照常计入
    const rate = wrapper.find('[data-testid="insights-success-rate"]');
    expect(rate.text()).toContain("总运行 5");
    expect(wrapper.find('[data-testid="insights-trend-row-2026-09-26"]').exists()).toBe(true);
  });
});
