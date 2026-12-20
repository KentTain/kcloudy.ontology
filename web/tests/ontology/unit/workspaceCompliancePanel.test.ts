/**
 * 质量合规工作台单元测试（T21）：
 * 挂载加载校验历史、RDF 校验（空内容传 undefined）、SHACL 校验（成功后刷新
 * 历史）、质量报告、历史详情点击加载、推理 payload（level/materialize/max）
 * 与结果渲染。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/governance/workspaceCompliance", () => ({
  validateWorkspaceRdf: vi.fn(),
  validateWorkspaceShacl: vi.fn(),
  listWorkspaceShaclHistory: vi.fn(),
  getWorkspaceShaclHistory: vi.fn(),
  getWorkspaceQualityReport: vi.fn(),
  runWorkspaceInference: vi.fn(),
}));

vi.mock("@/framework/utils/feedback", () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
}));

import { notifySuccess } from "@/framework/utils/feedback";
import {
  getWorkspaceQualityReport,
  getWorkspaceShaclHistory,
  listWorkspaceShaclHistory,
  runWorkspaceInference,
  validateWorkspaceRdf,
  validateWorkspaceShacl,
} from "@/ontology/api/governance/workspaceCompliance";
import CompliancePanel from "@/ontology/components/governance/CompliancePanel.vue";

const HISTORY = {
  historyId: "c0000000-0000-4000-8000-000000000001",
  generatedAt: "2026-10-14T00:00:00+00:00",
  conforms: false,
  violations: 2,
  warnings: 1,
  resultCount: 3,
  checkedTriples: 12,
  shapeSource: "SHARED_SHAPES",
  dataSource: "APPLICATION_WORKSPACE",
};

const SHACL_REPORT = {
  ...HISTORY,
  shapeCount: 5,
  results: [
    {
      severity: "Violation",
      focusNode: "http://example.org/alice",
      path: "http://example.org/name",
      message: "少于 1 个值",
    },
  ],
};

function mountPanel() {
  return mount(CompliancePanel, { attachTo: document.body });
}

async function clickTestId(wrapper: ReturnType<typeof mountPanel>, testId: string) {
  await wrapper.find(`[data-testid="${testId}"]`).trigger("click");
  await flushPromises();
}

describe("CompliancePanel 质量合规工作台（T21）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    vi.mocked(listWorkspaceShaclHistory).mockResolvedValue([HISTORY]);
  });

  it("挂载加载校验历史", async () => {
    const wrapper = mountPanel();
    await flushPromises();
    expect(listWorkspaceShaclHistory).toHaveBeenCalledWith(20);
    expect(wrapper.find('[data-testid="history-list"]').text()).toContain("违规 2");
    wrapper.unmount();
  });

  it("RDF 校验：空内容 content 置 undefined 并渲染报告", async () => {
    vi.mocked(validateWorkspaceRdf).mockResolvedValue({
      validation: {
        format: "TURTLE",
        valid: false,
        errors: [{ code: "INVALID_RANGE_OBJECT", message: "rdfs:range 的宾语必须是 RDF 资源" }],
        warnings: [],
        tripleCount: 3,
        counts: {
          ontologies: 1,
          classes: 1,
          objectProperties: 0,
          datatypeProperties: 0,
          individuals: 1,
        },
      },
      source: "APPLICATION_WORKSPACE",
      persisted: false,
    });
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "rdf-validate-button");
    expect(validateWorkspaceRdf).toHaveBeenCalledWith({
      content: undefined,
      format: "TURTLE",
      requireOntologyDeclaration: false,
    });
    const report = wrapper.find('[data-testid="rdf-report"]');
    expect(report.text()).toContain("结构非法");
    expect(report.text()).toContain("INVALID_RANGE_OBJECT");
    expect(report.text()).toContain("类 1");
    wrapper.unmount();
  });

  it("SHACL 校验成功后刷新历史并渲染明细", async () => {
    vi.mocked(validateWorkspaceShacl).mockResolvedValue({
      ...SHACL_REPORT,
      historyId: HISTORY.historyId,
      historyPersisted: true,
    });
    const wrapper = mountPanel();
    await flushPromises();
    vi.mocked(listWorkspaceShaclHistory).mockClear();
    await clickTestId(wrapper, "shacl-validate-button");
    expect(validateWorkspaceShacl).toHaveBeenCalledWith({
      content: undefined,
      shapeContent: undefined,
    });
    expect(notifySuccess).toHaveBeenCalled();
    expect(listWorkspaceShaclHistory).toHaveBeenCalled();
    const report = wrapper.find('[data-testid="shacl-report"]');
    expect(report.text()).toContain("未通过");
    expect(report.text()).toContain("违规 2");
    expect(report.text()).toContain("alice");
    wrapper.unmount();
  });

  it("质量报告透传渲染", async () => {
    vi.mocked(getWorkspaceQualityReport).mockResolvedValue({
      ...SHACL_REPORT,
      violations: 0,
      conforms: true,
      results: [],
    });
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "quality-report-button");
    expect(getWorkspaceQualityReport).toHaveBeenCalled();
    expect(wrapper.find('[data-testid="quality-report"]').text()).toContain("通过");
    wrapper.unmount();
  });

  it("点击历史条目加载完整报告详情", async () => {
    vi.mocked(getWorkspaceShaclHistory).mockResolvedValue({
      ...SHACL_REPORT,
      historyId: HISTORY.historyId,
    });
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, `history-item-${HISTORY.historyId}`);
    expect(getWorkspaceShaclHistory).toHaveBeenCalledWith(HISTORY.historyId);
    expect(wrapper.find('[data-testid="history-detail"]').text()).toContain("少于 1 个值");
    wrapper.unmount();
  });

  it("推理默认参数与物化勾选后 payload", async () => {
    vi.mocked(runWorkspaceInference).mockResolvedValue({
      inferenceLevel: "RDFS",
      baseTripleCount: 2,
      inferredTripleCount: 1,
      sampleInferredTriples: [
        {
          subject: "http://example.org/alice",
          predicate: "http://www.w3.org/1999/02/22-rdf-syntax-ns#type",
          object: "http://example.org/Person",
        },
      ],
      consistency: { consistent: true, errors: [], warnings: [] },
      generatedAt: "2026-10-14T00:00:00+00:00",
      source: "APPLICATION_WORKSPACE",
    });
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "inference-run-button");
    expect(runWorkspaceInference).toHaveBeenCalledWith({
      inferenceLevel: "RDFS",
      materialize: false,
      maxMaterializedTriples: undefined,
    });
    expect(wrapper.find('[data-testid="inference-report"]').text()).toContain("推断新增 1 条");
    expect(wrapper.find('[data-testid="inference-samples"]').text()).toContain("Person");
    wrapper.unmount();
  });

  it("一致性错误渲染为错误列表", async () => {
    vi.mocked(runWorkspaceInference).mockResolvedValue({
      inferenceLevel: "OWL_RL",
      baseTripleCount: 4,
      inferredTripleCount: 10,
      sampleInferredTriples: [],
      consistency: { consistent: false, errors: ["ex:Cat 与 ex:Dog 不相交"], warnings: [] },
      generatedAt: "2026-10-14T00:00:00+00:00",
      source: "REQUEST_DATA",
    });
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "inference-run-button");
    expect(wrapper.find('[data-testid="inference-errors"]').text()).toContain("不相交");
    wrapper.unmount();
  });
});
