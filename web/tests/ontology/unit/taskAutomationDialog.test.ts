/**
 * 任务自动化规则弹窗单元测试（C14 任务 8.3）
 *
 * CRUD 交互与开关停用：列表渲染/启停即时 PUT / 新建校验与提交 /
 * 编辑回填更新 / 删除确认后 DELETE。Modal 内容 teleport 到 body，
 * 元素经 document.body 查询 + 原生事件驱动；启停经 vm 直调（Switch
 * 原生点击语义在 jsdom 不稳定）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/collaboration/taskAutomation", () => ({
  listAutomationRules: vi.fn(),
  createAutomationRule: vi.fn(),
  updateAutomationRule: vi.fn(),
  deleteAutomationRule: vi.fn(),
}));

vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  confirmAction: vi.fn(async () => true),
  getErrorMessage: (error: unknown, fallback: string) =>
    (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? fallback,
}));

import {
  createAutomationRule,
  deleteAutomationRule,
  listAutomationRules,
  updateAutomationRule,
} from "@/ontology/api/collaboration/taskAutomation";
import TaskAutomationDialog from "@/ontology/components/collaboration/TaskAutomationDialog.vue";

const RULE = {
  id: "r1",
  name: "auto-approval",
  description: null,
  entityType: "glossaryTerm",
  changeTypes: ["Created"],
  conditionFilter: null,
  taskType: "GlossaryApproval",
  assigneeStrategy: "reviewers",
  fixedAssignees: [],
  enabled: true,
  createdAt: null,
  updatedAt: null,
};

function query(testId: string): HTMLElement {
  const el = document.body.querySelector(`[data-testid="${testId}"]`);
  expect(el, `element ${testId} 应渲染`).toBeTruthy();
  return el as HTMLElement;
}

async function clickBody(testId: string) {
  query(testId).click();
  await flushPromises();
  await flushPromises();
}

function fillInput(testId: string, value: string) {
  const input = query(testId).querySelector("input") as HTMLInputElement;
  input.value = value;
  input.dispatchEvent(new Event("input"));
}

function checkChange(value: string, checked: boolean) {
  const input = query(`automation-change-${value}`) as HTMLInputElement;
  input.checked = checked;
  input.dispatchEvent(new Event("change"));
}

async function mountDialog() {
  const wrapper = mount(TaskAutomationDialog, {
    props: { open: false },
    attachTo: document.body,
  });
  await wrapper.setProps({ open: true });
  await flushPromises();
  await flushPromises();
  return wrapper;
}

describe("TaskAutomationDialog 自动化规则弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    vi.mocked(listAutomationRules).mockResolvedValue([RULE] as never);
  });

  it("规则列表渲染：名称/实体类型/任务类型徽标与启用态", async () => {
    const wrapper = await mountDialog();
    const text = document.body.textContent ?? "";
    expect(text).toContain("auto-approval");
    expect(text).toContain("glossaryTerm");
    expect(text).toContain("GlossaryApproval");
    expect(text).toContain("启用");
    wrapper.unmount();
  });

  it("启停开关：即时 PUT enabled 并本地同步状态", async () => {
    const wrapper = await mountDialog();
    vi.mocked(updateAutomationRule).mockResolvedValue({ ...RULE, enabled: false } as never);

    const page = wrapper.vm as unknown as {
      rules: { id: string; enabled: boolean }[];
      handleToggle: (rule: { id: string; enabled: boolean }, enabled: boolean) => Promise<void>;
    };
    await page.handleToggle(page.rules[0], false);
    await flushPromises();

    expect(updateAutomationRule).toHaveBeenCalledWith("r1", { enabled: false });
    expect(query("automation-rule-row-r1").textContent).toContain("停用");
    wrapper.unmount();
  });

  it("新建规则：必填校验后提交 create 通道", async () => {
    vi.mocked(createAutomationRule).mockResolvedValue(RULE as never);
    vi.mocked(listAutomationRules)
      .mockResolvedValueOnce([RULE] as never)
      .mockResolvedValue([RULE, RULE] as never);
    const wrapper = await mountDialog();

    // 名称空 → 阻断
    await clickBody("automation-create-button");
    expect(createAutomationRule).not.toHaveBeenCalled();
    expect(query("automation-error").textContent).toContain("必填");

    fillInput("automation-name", "auto-tag");
    // created 为表单默认勾选，再勾 updated 验证多选合并
    checkChange("updated", true);
    await flushPromises();
    await clickBody("automation-create-button");

    expect(createAutomationRule).toHaveBeenCalledWith({
      name: "auto-tag",
      entityType: "glossaryTerm",
      changeTypes: expect.arrayContaining(["created", "updated"]),
      taskType: "GlossaryApproval",
      assigneeStrategy: "reviewers",
      fixedAssignees: undefined,
    });
    wrapper.unmount();
  });

  it("编辑回填：更新走 PUT 同一 id", async () => {
    vi.mocked(updateAutomationRule).mockResolvedValue(RULE as never);
    vi.mocked(listAutomationRules)
      .mockResolvedValueOnce([RULE] as never)
      .mockResolvedValue([RULE] as never);
    const wrapper = await mountDialog();

    await clickBody("automation-edit-r1");
    const nameInput = query("automation-name").querySelector("input") as HTMLInputElement;
    expect(nameInput.value).toBe("auto-approval");

    fillInput("automation-name", "auto-v2");
    await clickBody("automation-update-button");

    expect(updateAutomationRule).toHaveBeenCalledWith(
      "r1",
      expect.objectContaining({ name: "auto-v2" })
    );
    wrapper.unmount();
  });

  it("删除：确认后 DELETE 该规则", async () => {
    vi.mocked(deleteAutomationRule).mockResolvedValue(undefined as never);
    vi.mocked(listAutomationRules)
      .mockResolvedValueOnce([RULE] as never)
      .mockResolvedValue([] as never);
    const wrapper = await mountDialog();

    await clickBody("automation-delete-r1");

    expect(deleteAutomationRule).toHaveBeenCalledWith("r1");
    wrapper.unmount();
  });
});
