/**
 * 能力问题（CQ）页单元测试（差异补齐批 E）：
 * 双模式列表（legacy 徽标不出现编辑入口）、stale 判定（指纹/版本不匹配）、
 * 统计卡、必测导出禁用、详情弹窗打开。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/governance/workspaceCompetency", () => ({
  listCompetencyQuestions: vi.fn(),
  competencyContext: vi.fn(),
  createCompetencyQuestion: vi.fn(),
  updateCompetencyQuestion: vi.fn(),
  deleteCompetencyQuestion: vi.fn(),
  runCompetencyQuestion: vi.fn(),
  competencyRunHistory: vi.fn(),
}));

vi.mock("@/ontology/components/ontology-console/use-ontology-workspace", () => ({
  useOntologyWorkspace: () => ({
    application: { value: "app1" },
    store: { loading: false, error: "", applications: [{ name: "app1" }] },
  }),
  useOntologyConfirm: () => async () => true,
}));

vi.mock("vue-sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

import {
  competencyContext,
  deleteCompetencyQuestion,
  listCompetencyQuestions,
} from "@/ontology/api/governance/workspaceCompetency";
import OntologyCompetencyQuestionsPage from "@/ontology/pages/console/competency-questions.vue";

const FINGERPRINT = "f".repeat(64);

const legacyQuestion = {
  id: "legacy-1",
  name: "旧 SPARQL 问题",
  description: null,
  mode: "SPARQL",
  sparql: "SELECT ?x WHERE { ?x ?y ?z }",
  appId: "default",
  version: 1,
  updatedAt: "2026-11-01T00:00:00Z",
  latestRun: {
    at: "2026-11-01T01:00:00Z",
    rowCount: 3,
    fingerprint: FINGERPRINT,
    questionVersion: 1,
  },
};

const structuredQuestion = {
  id: "cq-1",
  name: "客户清单非空",
  description: "必测",
  mode: "STRUCTURED",
  kind: "list",
  classUri: "https://kcloudy.ai/ontology/resource/cls1",
  propertyUri: null,
  operator: null,
  value: null,
  assertion: "nonempty",
  expectedCount: null,
  expected: null,
  purpose: "验收",
  required: true,
  appId: "default",
  version: 2,
  updatedAt: "2026-11-01T02:00:00Z",
  latestRun: {
    at: "2026-11-01T03:00:00Z",
    status: "passed",
    passed: true,
    rowCount: 5,
    fingerprint: FINGERPRINT,
    questionVersion: 1,
  },
};

function mockBackend(contextFingerprint: string): void {
  vi.mocked(listCompetencyQuestions).mockResolvedValue([
    legacyQuestion,
    structuredQuestion,
  ] as never);
  vi.mocked(competencyContext).mockResolvedValue({
    graph: "http://g",
    fingerprint: contextFingerprint,
    counts: { CLASS: 1, PROPERTY: 1, INDIVIDUAL: 2 },
    maxResults: 100,
    classes: [],
    properties: [],
    individuals: [],
  });
}

describe("competency-questions 页（差异补齐批 E）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockBackend(FINGERPRINT);
  });

  async function mountPage() {
    const wrapper = mount(OntologyCompetencyQuestionsPage, {
      global: {
        stubs: {
          teleport: true,
          OntologyPage: { template: "<div><slot /></div>" },
        },
      },
    });
    await flushPromises();
    return wrapper;
  }

  it("渲染 legacy 徽标且 legacy 行无编辑按钮", async () => {
    const wrapper = await mountPage();
    expect(wrapper.text()).toContain("旧 SPARQL 问题");
    wrapper.find('[data-testid="cq-list"]');
    expect(wrapper.text()).toContain("legacy");
    // 结构化行有编辑，legacy 行只有 运行/详情/删除
    const editButtons = wrapper.findAll("button").filter((b) => b.text() === "编辑");
    expect(editButtons.length).toBe(1);
    wrapper.unmount();
  });

  it("指纹不匹配时结构化问题标记 stale 且统计卡计数", async () => {
    mockBackend("0".repeat(64));
    const wrapper = await mountPage();
    expect(wrapper.find('[data-testid="cq-stale"]').exists()).toBe(true);
    const outputs = wrapper.findAll("output");
    const values = outputs.map((o) => o.text());
    expect(values).toEqual(["1", "1", "0", "0", "1"]);
    wrapper.unmount();
  });

  it("必测未通过时导出禁用并提示", async () => {
    structuredQuestion.latestRun = {
      at: "2026-11-01T03:00:00Z",
      status: "failed",
      passed: false,
      rowCount: 0,
      fingerprint: FINGERPRINT,
      questionVersion: 2,
    };
    const wrapper = await mountPage();
    const exportButton = wrapper.find('[data-testid="cq-export"]');
    expect((exportButton.element as HTMLButtonElement).disabled).toBe(true);
    expect(wrapper.find('[data-testid="cq-export-blocked"]').text()).toContain("必测");
    structuredQuestion.latestRun = {
      at: "2026-11-01T03:00:00Z",
      status: "passed",
      passed: true,
      rowCount: 5,
      fingerprint: FINGERPRINT,
      questionVersion: 1,
    };
    wrapper.unmount();
  });

  it("删除调用确认后请求删除接口", async () => {
    vi.mocked(deleteCompetencyQuestion).mockResolvedValue({ deleted: "cq-1" });
    const wrapper = await mountPage();
    const deleteButtons = wrapper.findAll("button").filter((b) => b.text() === "删除");
    await deleteButtons[0].trigger("click");
    await flushPromises();
    expect(deleteCompetencyQuestion).toHaveBeenCalled();
    wrapper.unmount();
  });
});
