/**
 * 任务处理弹窗单元测试（C10-B1 5.7）：newValue 可改区回填（描述/标签两形态）、
 * Approved 提交契约（含 newValue 优先）、Rejected 不携带 newValue、评论区加载与发送。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/collaboration/tasks", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/ontology/api/collaboration/tasks")>();
  return {
    ...original,
    resolveTask: vi.fn(),
    listTaskComments: vi.fn(),
    addTaskComment: vi.fn(),
    deleteTaskComment: vi.fn(),
  };
});

vi.mock("@/framework/utils/feedback", async () => {
  const actual = await vi.importActual("@/framework/utils/feedback");
  return { ...actual };
});

import { useUserStore } from "@/framework/stores";
import {
  addTaskComment,
  deleteTaskComment,
  listTaskComments,
  type OmTask,
  resolveTask,
} from "@/ontology/api/collaboration/tasks";
import TaskResolveDialog from "@/ontology/components/collaboration/TaskResolveDialog.vue";

const BASE_TASK: OmTask = {
  id: "task-1",
  name: "DescriptionUpdate-x",
  displayName: "改描述",
  description: "请更新描述",
  category: "Custom",
  type: "DescriptionUpdate",
  status: "Open",
  priority: "High",
  about: "<#E::table::pg.crm.public.orders>",
  entityType: "table",
  entityId: "e1",
  entityFqn: "pg.crm.public.orders",
  assignees: [{ id: "u1", name: "alice" }],
  payload: { newValue: "创建时建议值" },
  resolution: null,
  dueDate: null,
  commentCount: 1,
  createdBy: "creator-1",
};

function _mount(task: OmTask = BASE_TASK) {
  return mount(TaskResolveDialog, {
    props: { open: true, task },
    attachTo: document.body,
  });
}

/** Modal footer 确认键全文精确匹配（结论切换钮文案带括号后缀，不会误命中） */
function findFooterButton(label: string): HTMLElement {
  const button = Array.from(document.body.querySelectorAll("button")).find(
    (item) => item.textContent?.trim() === label
  );
  expect(button, `按钮「${label}」应渲染`).toBeTruthy();
  return button!;
}

describe("TaskResolveDialog 任务处理弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setActivePinia(createPinia());
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: [],
    });
    document.body.innerHTML = "";
    vi.mocked(listTaskComments).mockResolvedValue([]);
  });

  it("渲染任务摘要（状态/类型/受派人）并回填创建时建议值", async () => {
    const wrapper = _mount();
    await flushPromises();
    const text = document.body.textContent ?? "";
    expect(text).toContain("Open");
    expect(text).toContain("DescriptionUpdate");
    expect(text).toContain("alice");
    const textarea = document.body.querySelector(
      '[data-testid="resolve-new-value-input"]'
    ) as HTMLTextAreaElement;
    expect(textarea.value).toBe("创建时建议值");
    expect(listTaskComments).toHaveBeenCalledWith("task-1");
    wrapper.unmount();
  });

  it("TagUpdate 建议值映射回显为逗号分隔", async () => {
    const wrapper = _mount({
      ...BASE_TASK,
      type: "TagUpdate",
      payload: { newValue: { "PII.Confidential": "Confirmed" } },
    });
    await flushPromises();
    // common Input 的 data-testid 落在根 div，原生 input 是子元素
    const input = document.body.querySelector(
      '[data-testid="resolve-new-value-input"] input'
    ) as HTMLInputElement;
    expect(input.value).toBe("PII.Confidential");
    wrapper.unmount();
  });

  it("Approved 提交携带改后的 newValue（TagUpdate 回映射）", async () => {
    vi.mocked(resolveTask).mockResolvedValueOnce({ ...BASE_TASK, status: "Approved" });
    const wrapper = _mount({
      ...BASE_TASK,
      type: "TagUpdate",
      payload: { newValue: { "PII.Confidential": "Confirmed" } },
    });
    await flushPromises();

    const input = document.body.querySelector(
      '[data-testid="resolve-new-value-input"] input'
    ) as HTMLInputElement;
    input.value = "PII.Confidential, Tier.Core";
    input.dispatchEvent(new Event("input"));
    await flushPromises();

    findFooterButton("批准").click();
    await flushPromises();
    await flushPromises();

    expect(vi.mocked(resolveTask)).toHaveBeenCalledWith("task-1", {
      resolutionType: "Approved",
      newValue: { "PII.Confidential": "Confirmed", "Tier.Core": "Confirmed" },
    });
    expect(wrapper.emitted("resolved")?.[0]?.[0]).toMatchObject({ status: "Approved" });
    expect(wrapper.emitted("update:open")?.at(-1)).toEqual([false]);
    wrapper.unmount();
  });

  it("驳回不携带 newValue；失败呈现错误不关弹窗", async () => {
    vi.mocked(resolveTask).mockRejectedValueOnce(new Error("任务已处于终态"));
    const wrapper = _mount();
    await flushPromises();

    (document.body.querySelector('[data-testid="resolution-rejected"]') as HTMLElement).click();
    await flushPromises();
    findFooterButton("驳回").click();
    await flushPromises();
    await flushPromises();

    expect(vi.mocked(resolveTask)).toHaveBeenCalledWith("task-1", {
      resolutionType: "Rejected",
    });
    expect(document.body.textContent).toContain("任务已处于终态");
    expect(wrapper.emitted("update:open")).toBeUndefined();
    wrapper.unmount();
  });

  it("评论区：加载列表 + 发送评论", async () => {
    vi.mocked(listTaskComments).mockResolvedValue([
      { id: "c1", taskId: "task-1", message: "看一下", createdBy: "u1" },
    ]);
    vi.mocked(addTaskComment).mockResolvedValueOnce({
      id: "c2",
      taskId: "task-1",
      message: "同意",
      createdBy: "me",
    });
    const wrapper = _mount();
    await flushPromises();
    expect(document.body.textContent).toContain("看一下");

    const input = document.body.querySelector(
      '[data-testid="new-comment-input"] input'
    ) as HTMLInputElement;
    input.value = "同意";
    input.dispatchEvent(new Event("input"));
    await flushPromises();
    (document.body.querySelector('[data-testid="submit-comment"]') as HTMLElement).click();
    await flushPromises();
    await flushPromises();

    expect(vi.mocked(addTaskComment)).toHaveBeenCalledWith("task-1", "同意");
    expect(vi.mocked(listTaskComments)).toHaveBeenCalledTimes(2); // 初始加载 + 发送后刷新
    wrapper.unmount();
  });

  it("本人评论渲染删除入口并发删除", async () => {
    vi.mocked(listTaskComments).mockResolvedValue([
      { id: "c1", taskId: "task-1", message: "看一下", createdBy: "u1" },
    ]);
    const wrapper = _mount();
    await flushPromises();
    (document.body.querySelector('[data-testid="delete-comment-c1"]') as HTMLElement).click();
    await flushPromises();
    await flushPromises();
    expect(vi.mocked(deleteTaskComment)).toHaveBeenCalledWith("c1");
    wrapper.unmount();
  });
});
