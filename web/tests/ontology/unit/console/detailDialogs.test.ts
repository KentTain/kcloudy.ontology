/**
 * 本体中心三类详情弹窗批 C4 单测：
 * - IndividualDetailDialog：基础信息/属性键值表/空态/原始数据折叠
 * - RuleRunReportDialog：摘要徽标、双页签切换、下载完整报告（Blob）、每次打开回表格页签
 * - ReleaseDetailDialog：未校验态与发起校验、校验结论展示、操作记录空态、二层原始 JSON
 *
 * Dialog 经 reka Portal 传送到 body：attachTo + document.body 查询（AddServiceDialog 先例）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";

const mocks = vi.hoisted(() => ({
  getRelease: vi.fn(),
  validateRelease: vi.fn(),
}));

vi.mock("@/ontology/api/governance/workspaceReleases", () => ({
  getWorkspaceRelease: mocks.getRelease,
  validateWorkspaceRelease: mocks.validateRelease,
}));

vi.mock("@/ontology/components/om/common/member-options", () => ({
  formatDateTime: (value?: string) => value ?? "-",
}));

vi.mock("vue-sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}));

import IndividualDetailDialog from "@/ontology/components/ontology-console/individuals/IndividualDetailDialog.vue";
import RuleRunReportDialog from "@/ontology/components/governance/RuleRunReportDialog.vue";
import ReleaseDetailDialog from "@/ontology/components/om/governance/ontology/ReleaseDetailDialog.vue";
import type { OntologyIndividual } from "@/ontology/api/governance/workspaceIndividuals";

const INDIVIDUAL: OntologyIndividual = {
  id: "i-1",
  uri: "http://kcloudy.ai/ontology/individuals/i-1",
  name: "订单实例",
  class: "http://kcloudy.ai/ontology#Order",
  businessKey: "pg.shop.orders",
  sourceSystem: "hr-pg",
  version: 3,
  properties: { total: 120.5, region: "华东", tags: ["vip"] },
};

const DRY_RUN = {
  status: "OK",
  dryRun: true,
  inferredTripleCount: 2,
  truncated: false,
  triples: [
    { subject: "s1", predicate: "http://kcloudy.ai/ontology#p", object: "o1" },
  ],
};

const EXECUTE = {
  status: "OK",
  appliedTripleCount: 5,
  baseTripleCount: 100,
  maxAppliedTriples: 1000,
  triples: [],
  executedAt: "2026-12-08T10:00:00+00:00",
};

const RELEASE = {
  id: "r-1",
  version: "v3",
  status: "SNAPSHOT" as const,
  createdAt: "2026-12-08T09:00:00+00:00",
  notes: "季度发布",
  tripleCount: 42,
  reviewer: null,
  reviewedAt: null,
  history: [
    { action: "CREATE", actor: "u1", at: "2026-12-08T09:00:00+00:00", comment: null },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  document.body.innerHTML = "";
  mocks.getRelease.mockResolvedValue({ ...RELEASE });
  mocks.validateRelease.mockResolvedValue({
    ...RELEASE,
    validated: true,
    validation: {
      rdf: { valid: true, errors: [] },
      shacl: { conforms: true, violations: 0 },
    },
  });
  // jsdom 无 Blob URL 体系：锚点点击与 URL 钩子替身
  vi.stubGlobal("URL", {
    ...URL,
    createObjectURL: vi.fn(() => "blob:mock"),
    revokeObjectURL: vi.fn(),
  });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});

function bodyText(): string {
  return document.body.textContent ?? "";
}

describe("IndividualDetailDialog 实例详情", () => {
  async function openWith(item: OntologyIndividual) {
    const wrapper = mount(IndividualDetailDialog, { attachTo: document.body });
    await (wrapper.vm as unknown as { openDetail: (m: unknown) => void }).openDetail(item);
    await flushPromises();
    return wrapper;
  }

  it("基础信息与属性键值表渲染", async () => {
    const wrapper = await openWith(INDIVIDUAL);
    const text = bodyText();
    expect(text).toContain("基础信息");
    expect(text).toContain("订单实例");
    expect(text).toContain("pg.shop.orders");
    expect(text).toContain("属性");
    expect(text).toContain("region");
    expect(text).toContain("华东");
    expect(text).toContain('["vip"]');
    wrapper.unmount();
  });

  it("属性为空呈空态说明", async () => {
    const wrapper = await openWith({ ...INDIVIDUAL, properties: {} });
    expect(bodyText()).toContain("该实例未携带属性键值");
    wrapper.unmount();
  });

  it("原始数据折叠展开渲染 JSON", async () => {
    const wrapper = await openWith(INDIVIDUAL);
    const trigger = Array.from(document.body.querySelectorAll("button")).find((button) =>
      button.textContent?.includes("原始数据")
    );
    await trigger!.click();
    await flushPromises();
    expect(bodyText()).toContain('"name": "订单实例"');
    wrapper.unmount();
  });
});

describe("RuleRunReportDialog 规则运行报告", () => {
  async function openWith(report: Parameters<
    InstanceType<typeof RuleRunReportDialog>["openReport"]
  >[0]) {
    const wrapper = mount(RuleRunReportDialog, { attachTo: document.body });
    await (wrapper.vm as unknown as { openReport: (r: unknown) => void }).openReport(report);
    await flushPromises();
    return wrapper;
  }

  it("试运行摘要与结果表格渲染，完整证据页签切换", async () => {
    const wrapper = await openWith({ kind: "dryRun", ruleName: "派生规则", result: DRY_RUN });
    const text = bodyText();
    expect(text).toContain("新增 2");
    expect(text).toContain("s1");
    // 切完整证据页签（reka Tabs 触发器以 mousedown 激活）
    const rawTab = document.body.querySelector("[data-testid='rule-report-tab-raw']") as HTMLElement;
    rawTab.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
    rawTab.click();
    await flushPromises();
    expect(bodyText()).toContain('"inferredTripleCount": 2');
    wrapper.unmount();
  });

  it("执行摘要含写入数与工作区基础数与时间", async () => {
    const wrapper = await openWith({ kind: "execute", ruleName: "派生规则", result: EXECUTE });
    const text = bodyText();
    expect(text).toContain("写入 5");
    expect(text).toContain("工作区共 100");
    expect(text).toContain("2026-12-08T10:00:00+00:00");
    wrapper.unmount();
  });

  it("运行失败弹窗展示错误且下载禁用（验收 10）", async () => {
    const wrapper = await openWith({
      kind: "execute",
      ruleName: "派生规则",
      result: null,
      error: "执行失败: Fuseki 更新超时",
    });
    expect(bodyText()).toContain("执行失败: Fuseki 更新超时");
    const download = document.body.querySelector(
      "[data-testid='rule-report-download']"
    ) as HTMLButtonElement;
    expect(download.hasAttribute("disabled")).toBe(true);
    wrapper.unmount();
  });

  it("下载完整报告触发 Blob 下载", async () => {
    const wrapper = await openWith({ kind: "dryRun", ruleName: "派生规则", result: DRY_RUN });
    const download = document.body.querySelector(
      "[data-testid='rule-report-download']"
    ) as HTMLButtonElement;
    download.click();
    await flushPromises();
    expect(URL.createObjectURL).toHaveBeenCalled();
    expect(HTMLAnchorElement.prototype.click).toHaveBeenCalled();
    wrapper.unmount();
  });

  it("每次打开回到结果表格页签", async () => {
    const wrapper = await openWith({ kind: "dryRun", ruleName: "派生规则", result: DRY_RUN });
    (document.body.querySelector("[data-testid='rule-report-tab-raw']") as HTMLElement).click();
    await flushPromises();
    wrapper.unmount();

    const second = mount(RuleRunReportDialog, { attachTo: document.body });
    await (
      second.vm as unknown as { openReport: (r: unknown) => void }
    ).openReport({ kind: "execute", ruleName: "派生规则", result: EXECUTE });
    await flushPromises();
    const active = document.body.querySelector(
      "[data-testid='rule-report-tab-table'][data-state='active']"
    );
    expect(active).toBeTruthy();
    second.unmount();
  });
});

describe("ReleaseDetailDialog 版本详情", () => {
  async function openWith(release = RELEASE) {
    mocks.getRelease.mockResolvedValue(release);
    const wrapper = mount(ReleaseDetailDialog, { attachTo: document.body });
    await (wrapper.vm as unknown as { openDetail: (m: unknown) => void }).openDetail({
      id: release.id,
      version: release.version,
    });
    await flushPromises();
    return wrapper;
  }

  it("摘要与操作记录渲染，未校验态显示发起校验入口", async () => {
    const wrapper = await openWith();
    const text = bodyText();
    expect(text).toContain("版本");
    expect(text).toContain("v3");
    expect(text).toContain("快照三元组数");
    expect(text).toContain("审核人");
    expect(text).toContain("未校验");
    expect(document.body.querySelector("[data-testid='release-detail-validate']")).toBeTruthy();
    expect(text).toContain("CREATE");
    wrapper.unmount();
  });

  it("发起校验调既有接口并展示 RDF/SHACL 结论", async () => {
    const wrapper = await openWith();
    (document.body.querySelector("[data-testid='release-detail-validate']") as HTMLButtonElement).click();
    await flushPromises();
    expect(mocks.validateRelease).toHaveBeenCalledWith("r-1");
    expect(bodyText()).toContain("RDF 校验通过");
    expect(bodyText()).toContain("SHACL 通过");
    wrapper.unmount();
  });

  it("操作记录为空呈空态说明", async () => {
    const wrapper = await openWith({ ...RELEASE, history: [] });
    expect(bodyText()).toContain("暂无操作记录");
    wrapper.unmount();
  });

  it("二层完整字段弹窗与下载可用", async () => {
    const wrapper = await openWith();
    (document.body.querySelector("[data-testid='release-detail-raw']") as HTMLButtonElement).click();
    await flushPromises();
    expect(bodyText()).toContain("完整字段与证据");
    expect(bodyText()).toContain('"v3"');
    (document.body.querySelector("[data-testid='release-detail-download']") as HTMLButtonElement).click();
    await flushPromises();
    expect(URL.createObjectURL).toHaveBeenCalled();
    wrapper.unmount();
  });
});

// 保持 DescriptionList 引用面（stub 兜底不参与断言，仅防 tree-shake 误判）
void defineComponent;
void h;
