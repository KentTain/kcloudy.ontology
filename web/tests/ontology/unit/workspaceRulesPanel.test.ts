/**
 * 存储规则工作台单元测试（T16）：
 * 面板——列表加载自动选中、试运行差集渲染、ACTIVE 门控执行、JENARULE 禁用、
 * 状态切换/删除走 update/delete API；弹窗——新建/编辑 payload 与必填校验。
 * Modal 走 Radix Portal：attachTo(document.body) 后从 document.body 查询
 * （同 entityImportDialog 测试法）。
 */

import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { Component } from "vue";

vi.mock("@/ontology/api/governance/workspaceRules", () => ({
  listWorkspaceRules: vi.fn(),
  getWorkspaceRule: vi.fn(),
  createWorkspaceRule: vi.fn(),
  updateWorkspaceRule: vi.fn(),
  deleteWorkspaceRule: vi.fn(),
  dryRunWorkspaceRule: vi.fn(),
  executeWorkspaceRule: vi.fn(),
}));

vi.mock("@/framework/utils/feedback", () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
}));

vi.mock("@/ontology/components/governance/RuleFormDialog.vue", () => ({
  default: { template: '<div data-testid="rule-form-dialog-stub" />' },
}));

import { confirmAction, notifySuccess } from "@/framework/utils/feedback";
import {
  createWorkspaceRule,
  deleteWorkspaceRule,
  dryRunWorkspaceRule,
  executeWorkspaceRule,
  getWorkspaceRule,
  listWorkspaceRules,
  updateWorkspaceRule,
} from "@/ontology/api/governance/workspaceRules";
import StorageRulesPanel from "@/ontology/components/governance/StorageRulesPanel.vue";

const RULE = {
  id: "r1",
  uri: "https://kcloudy.ai/ontology/resource/r1",
  name: "热门账户标注",
  language: "SPARQL",
  status: "DRAFT",
  version: 1,
  updatedAt: "2026-10-14T00:00:00+00:00",
  description: "说明",
  content: 'CONSTRUCT { ?s <http://ex/tag> "hot" } WHERE { ?s a ex:Hot }',
};

function mountPanel() {
  return mount(StorageRulesPanel, { attachTo: document.body });
}

function body() {
  return document.body;
}

async function clickTestId(wrapper: ReturnType<typeof mountPanel>, testId: string) {
  await wrapper.find(`[data-testid="${testId}"]`).trigger("click");
  await flushPromises();
}

describe("StorageRulesPanel 存储规则工作台（T16）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    vi.mocked(listWorkspaceRules).mockResolvedValue([{ ...RULE, content: undefined }] as never);
    vi.mocked(getWorkspaceRule).mockResolvedValue(RULE as never);
  });

  it("挂载加载列表并自动选中首条渲染详情", async () => {
    const wrapper = mountPanel();
    await flushPromises();
    expect(listWorkspaceRules).toHaveBeenCalledWith(undefined);
    expect(getWorkspaceRule).toHaveBeenCalledWith("r1");
    expect(wrapper.find('[data-testid="storage-rule-card-r1"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="storage-content"]').text()).toContain("CONSTRUCT");
    wrapper.unmount();
  });

  it("试运行调用 dry-run 并渲染差集", async () => {
    vi.mocked(dryRunWorkspaceRule).mockResolvedValue({
      status: "COMPLETED",
      dryRun: true,
      inferredTripleCount: 2,
      truncated: false,
      triples: [
        {
          subject: "acc1",
          predicate: "https://kcloudy.ai/ontology/vocab/tag",
          object: "hot",
        },
      ],
    } as never);
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "storage-dryrun");
    expect(dryRunWorkspaceRule).toHaveBeenCalledWith("r1");
    const result = wrapper.find('[data-testid="storage-dryrun-result"]');
    expect(result.text()).toContain("新增 2");
    expect(result.find('[data-testid="storage-triple"]').text()).toContain("acc1");
    expect(result.text()).toContain("tag");
    wrapper.unmount();
  });

  it("DRAFT 执行禁用、ACTIVE 可执行并渲染写入结果", async () => {
    vi.mocked(getWorkspaceRule).mockResolvedValue({
      ...RULE,
      status: "ACTIVE",
    } as never);
    vi.mocked(executeWorkspaceRule).mockResolvedValue({
      status: "APPLIED",
      appliedTripleCount: 2,
      baseTripleCount: 10,
      maxAppliedTriples: 5000,
      triples: [],
      executedAt: "2026-10-14T01:00:00+00:00",
    } as never);
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "storage-execute");
    expect(confirmAction).toHaveBeenCalled();
    expect(executeWorkspaceRule).toHaveBeenCalledWith("r1");
    expect(wrapper.find('[data-testid="storage-execute-result"]').text()).toContain("写入 2");

    // DRAFT 规则执行按钮禁用
    vi.mocked(getWorkspaceRule).mockResolvedValue(RULE as never);
    const draft = mountPanel();
    await flushPromises();
    expect(
      (draft.find('[data-testid="storage-execute"]').element as HTMLButtonElement).disabled
    ).toBe(true);
    draft.unmount();
    wrapper.unmount();
  });

  it("JENARULE 规则试运行与执行禁用", async () => {
    vi.mocked(getWorkspaceRule).mockResolvedValue({ ...RULE, language: "JENARULE" } as never);
    const wrapper = mountPanel();
    await flushPromises();
    expect(
      (wrapper.find('[data-testid="storage-dryrun"]').element as HTMLButtonElement).disabled
    ).toBe(true);
    expect(
      (wrapper.find('[data-testid="storage-execute"]').element as HTMLButtonElement).disabled
    ).toBe(true);
    wrapper.unmount();
  });

  it("状态切换携带 expectedVersion 并刷新列表", async () => {
    vi.mocked(updateWorkspaceRule).mockResolvedValue({ ...RULE, status: "ACTIVE" } as never);
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "storage-toggle-status");
    expect(updateWorkspaceRule).toHaveBeenCalledWith("r1", {
      name: RULE.name,
      language: "SPARQL",
      content: RULE.content,
      description: RULE.description,
      status: "ACTIVE",
      expectedVersion: 1,
    });
    expect(listWorkspaceRules).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });

  it("删除确认后调用 delete 并重载", async () => {
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "storage-delete");
    expect(confirmAction).toHaveBeenCalled();
    expect(deleteWorkspaceRule).toHaveBeenCalledWith("r1");
    expect(notifySuccess).toHaveBeenCalled();
    expect(listWorkspaceRules).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });

  it("新建按钮打开表单弹窗", async () => {
    const wrapper = mountPanel();
    await flushPromises();
    await clickTestId(wrapper, "storage-create");
    expect(wrapper.find('[data-testid="rule-form-dialog-stub"]').exists()).toBe(true);
    wrapper.unmount();
  });
});

describe("RuleFormDialog 规则表单弹窗（T16）", () => {
  // 文件级 vi.mock 会同时替换本 describe 的导入——真实组件须经 importActual 取
  let RealRuleFormDialog: Component;

  beforeAll(async () => {
    const mod = await vi.importActual<{ default: Component }>(
      "@/ontology/components/governance/RuleFormDialog.vue"
    );
    RealRuleFormDialog = mod.default;
  });

  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  function setBodyInput(testId: string, value: string) {
    const el = body().querySelector(`[data-testid="${testId}"] input`) as HTMLInputElement;
    el.value = value;
    el.dispatchEvent(new Event("input"));
  }

  function setBodyTextarea(testId: string, value: string) {
    // ui Textarea 无 wrapper：testid 直落 <textarea> 元素本身
    const el = body().querySelector(`[data-testid="${testId}"]`) as HTMLTextAreaElement;
    el.value = value;
    el.dispatchEvent(new Event("input"));
  }

  async function openDialog(rule: unknown = null): Promise<VueWrapper> {
    const wrapper = mount(RealRuleFormDialog, {
      props: { open: false, rule },
      attachTo: document.body,
    });
    await wrapper.setProps({ open: true });
    await flushPromises();
    return wrapper;
  }

  it("缺名称与内容时提示且不发请求", async () => {
    const wrapper = await openDialog();
    await (body().querySelector('[data-testid="rule-form-submit"]') as HTMLButtonElement).click();
    await flushPromises();
    expect(body().querySelector('[data-testid="rule-form-error"]')?.textContent).toContain("名称");
    expect(createWorkspaceRule).not.toHaveBeenCalled();
    wrapper.unmount();
  });

  it("新建提交 camelCase payload", async () => {
    vi.mocked(createWorkspaceRule).mockResolvedValue(RULE as never);
    const wrapper = await openDialog();
    setBodyInput("rule-form-name", "  热门账户  ");
    setBodyTextarea("rule-form-content", "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }");
    setBodyInput("rule-form-description", "打标");
    // Textarea 的 useVModel passive 更新须 flush 后才落地，直接 click 会读到旧值
    await flushPromises();
    await (body().querySelector('[data-testid="rule-form-submit"]') as HTMLButtonElement).click();
    await flushPromises();
    expect(createWorkspaceRule).toHaveBeenCalledWith({
      name: "热门账户",
      language: "SPARQL",
      content: "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
      description: "打标",
      status: "DRAFT",
    });
    wrapper.unmount();
  });

  it("编辑预填并携带 expectedVersion", async () => {
    vi.mocked(updateWorkspaceRule).mockResolvedValue(RULE as never);
    const wrapper = await openDialog(RULE);
    expect(
      (body().querySelector('[data-testid="rule-form-name"] input') as HTMLInputElement).value
    ).toBe(RULE.name);
    setBodyInput("rule-form-name", "改名");
    await (body().querySelector('[data-testid="rule-form-submit"]') as HTMLButtonElement).click();
    await flushPromises();
    expect(updateWorkspaceRule).toHaveBeenCalledWith(
      "r1",
      expect.objectContaining({ name: "改名", expectedVersion: 1 })
    );
    wrapper.unmount();
  });
});
