/**
 * EntitySuiteExecutionsTab 套件执行历史 tab 单元测试（C8 任务 5.3）
 * 五计数徽标 + 用例结果行点击弹窗（复用 C4 执行结果弹窗组件）+ 失败样本入口
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/quality/quality", () => ({
  listTestCases: vi.fn(async () => []),
  getExecutionSummary: vi.fn(async () => ({
    success: 0,
    failed: 0,
    aborted: 0,
    queued: 0,
    total: 0,
  })),
  getLatestTestCaseResult: vi.fn(async () => ({ result: null })),
  getFailedRowsSample: vi.fn(async () => ({})),
}));
vi.mock("@/framework/utils/feedback", () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn(
    (error: { response?: { data?: { detail?: string } } }, fallback: string) =>
      error?.response?.data?.detail ?? fallback
  ),
}));

import {
  getExecutionSummary,
  getFailedRowsSample,
  getLatestTestCaseResult,
  listTestCases,
} from "@/ontology/api/quality/quality";
import EntitySuiteExecutionsTab from "@/ontology/components/detail/EntitySuiteExecutionsTab.vue";

const LOGICAL_ENTITY = { id: "s2", fullyQualifiedName: "logical-suite" };

const CASES = [
  {
    id: "c2",
    name: "row_count",
    fullyQualifiedName: "logical-suite.row_count",
    testSuite: { fullyQualifiedName: "logical-suite" },
  },
];

function mountTab(entity: Record<string, unknown> = LOGICAL_ENTITY) {
  return mount(EntitySuiteExecutionsTab, {
    props: { entityType: "testSuite", fqn: String(entity.fullyQualifiedName), entity },
  });
}

describe("EntitySuiteExecutionsTab 套件执行历史 tab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listTestCases).mockResolvedValue(CASES as never);
  });

  it("五计数徽标 + 结果行状态渲染", async () => {
    vi.mocked(getExecutionSummary).mockResolvedValue({
      success: 2,
      failed: 1,
      aborted: 0,
      queued: 0,
      total: 3,
    });
    vi.mocked(getLatestTestCaseResult).mockResolvedValue({
      result: { testCaseStatus: "Success", testResultValue: 0 },
    });
    const wrapper = mountTab();
    await flushPromises();

    const summary = wrapper.find('[data-testid="suite-execution-summary"]');
    expect(summary.exists()).toBe(true);
    expect(summary.text()).toContain("2");
    expect(summary.text()).toContain("1");
    expect(summary.text()).toContain("3");
    expect(getExecutionSummary).toHaveBeenCalledWith("s2");

    const row = wrapper.find('[data-testid="execution-row-logical-suite.row_count"]');
    expect(row.exists()).toBe(true);
    expect(row.text()).toContain("Success");
  });

  it("点击结果行打开 C4 结果弹窗展示 testResultValue", async () => {
    vi.mocked(getLatestTestCaseResult).mockResolvedValue({
      result: { testCaseStatus: "Success", testResultValue: 7 },
    });
    const wrapper = mountTab();
    await flushPromises();

    await wrapper.find('[data-testid="execution-row-logical-suite.row_count"]').trigger("click");
    await flushPromises();
    const value = document.body.querySelector('[data-testid="result-test-value"]');
    expect(value?.textContent).toBe("7");
    wrapper.unmount();
  });

  it("Failed 行弹窗内拉取失败行样本", async () => {
    vi.mocked(getLatestTestCaseResult).mockResolvedValue({
      result: { testCaseStatus: "Failed", testResultValue: 3 },
    });
    vi.mocked(getFailedRowsSample).mockResolvedValue({
      columns: [{ name: "code" }],
      rows: [["X1"]],
    });
    const wrapper = mountTab();
    await flushPromises();

    await wrapper.find('[data-testid="execution-row-logical-suite.row_count"]').trigger("click");
    await flushPromises();
    const sampleButton = [...document.body.querySelectorAll("button")].find((button) =>
      button.textContent?.includes("查看失败样本")
    );
    expect(sampleButton).toBeTruthy();
    (sampleButton as HTMLButtonElement).click();
    await flushPromises();
    expect(getFailedRowsSample).toHaveBeenCalledWith("c2");
    const table = document.body.querySelector('[data-testid="failed-sample-table"]');
    expect(table?.textContent).toContain("X1");
    wrapper.unmount();
  });
});
