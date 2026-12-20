/**
 * 任务中心页单元测试（C10-B1 5.7）：tabs mine 视图参数（assignee/creator=当前用户）、
 * count 徽标、状态/类型过滤参数、行操作（处理弹窗挂载 / 关闭 confirm 流转）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("@/ontology/api/collaboration/tasks", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/ontology/api/collaboration/tasks")>();
  return {
    ...original,
    listTasksPage: vi.fn(),
    countTasks: vi.fn(),
    closeTask: vi.fn(),
    resolveTask: vi.fn(),
    listTaskComments: vi.fn(),
    addTaskComment: vi.fn(),
    listTaskFormFields: vi.fn(async () => []),
    createTaskFormField: vi.fn(),
    deleteTaskFormField: vi.fn(),
  };
});

vi.mock("@/framework/utils/feedback", () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
}));

import { useUserStore } from "@/framework/stores";
import {
  closeTask,
  countTasks,
  listTaskComments,
  listTasksPage,
} from "@/ontology/api/collaboration/tasks";
import TasksPage from "@/ontology/pages/collaboration/TasksPage.vue";

const TASKS = [
  {
    id: "task-1",
    name: "DescriptionUpdate-x",
    displayName: "改描述",
    category: "Custom",
    type: "DescriptionUpdate",
    status: "Open",
    priority: "High",
    about: "<#E::table::pg.crm.public.orders>",
    entityType: "table",
    entityId: "e1",
    entityFqn: "pg.crm.public.orders",
    assignees: [{ id: "u1", name: "alice" }],
    payload: { newValue: "建议" },
    resolution: null,
    commentCount: 0,
    createdBy: "creator-1",
  },
  {
    id: "task-2",
    name: "Generic-y",
    category: "Custom",
    type: "Generic",
    status: "Approved",
    priority: "Low",
    about: "<#E::table::pg.crm.public.orders>",
    entityType: "table",
    entityId: "e1",
    entityFqn: "pg.crm.public.orders",
    assignees: [],
    payload: {},
    resolution: { type: "Approved", resolvedBy: "u1" },
    commentCount: 0,
    createdBy: "u1",
  },
];

function _mount() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/", component: { template: "<div/>" } }],
  });
  return mount(TasksPage, { global: { plugins: [router] } });
}

describe("TasksPage 任务中心页", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    setActivePinia(createPinia());
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: ["ontology:task:read"],
    });
    document.body.innerHTML = "";
    vi.mocked(listTaskComments).mockResolvedValue([]);
    vi.mocked(listTasksPage).mockResolvedValue({ data: TASKS as never[], paging: { total: 2 } });
    vi.mocked(countTasks).mockResolvedValue({
      Open: 2,
      Approved: 1,
      Rejected: 0,
      Completed: 0,
      Cancelled: 0,
    });
  });

  it("挂载加载：缺省「分配给我」tab 传 assignee=me，count 徽标按桶求和", async () => {
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();

    // 缺省 mine 视图：assignee=当前用户（listTasksPage 单参数调用）
    const assignedCall = vi
      .mocked(listTasksPage)
      .mock.calls.map(([params]) => params)
      .find((params) => params?.assignee === "u1");
    expect(assignedCall).toBeTruthy();
    // count 三次（assignee/creator/全部），全量为无过滤调用
    expect(countTasks).toHaveBeenCalledWith({ assignee: "u1" });
    expect(countTasks).toHaveBeenCalledWith({ creator: "u1" });
    expect(countTasks).toHaveBeenCalledWith();

    expect(wrapper.text()).toContain("任务");
    expect(wrapper.text()).toContain("分配给我");
    // 徽标 = 五桶求和 3
    expect(wrapper.find('[data-testid="tab-assigned"]').text()).toContain("3");
    // 行内容
    expect(wrapper.text()).toContain("改描述");
    expect(wrapper.text()).toContain("描述更新");
    expect(wrapper.text()).toContain("pg.crm.public.orders");
    wrapper.unmount();
  });

  it("切「我创建的」tab 传 creator=me；状态过滤透传", async () => {
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();

    const statusSelect = wrapper.find('[data-testid="status-filter"]');
    (statusSelect.element as HTMLSelectElement).value = "Open";
    await statusSelect.trigger("change");
    await flushPromises();

    // reka-ui TabsTrigger 激活事件是 mousedown（click 不触发 changeModelValue）
    await wrapper.find('[data-testid="tab-created"]').trigger("mousedown");
    await flushPromises();
    await flushPromises();

    const creatorCall = vi
      .mocked(listTasksPage)
      .mock.calls.map(([params]) => params)
      .find((params) => params?.creator === "u1" && params?.status === "Open");
    expect(creatorCall).toBeTruthy();
    wrapper.unmount();
  });

  it("Open 行渲染 处理/关闭；关闭走 confirm + closeTask(Cancelled)", async () => {
    vi.mocked(closeTask).mockResolvedValue(TASKS[1] as never);
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();

    expect(wrapper.find('[data-testid="resolve-task-task-1"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="close-task-task-1"]').exists()).toBe(true);
    // 终态行无操作
    expect(wrapper.find('[data-testid="resolve-task-task-2"]').exists()).toBe(false);

    await wrapper.find('[data-testid="close-task-task-1"]').trigger("click");
    await flushPromises();
    await flushPromises();
    expect(closeTask).toHaveBeenCalledWith("task-1", "Cancelled");
    wrapper.unmount();
  });

  it("处理打开 TaskResolveDialog 并携带任务", async () => {
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();

    await wrapper.find('[data-testid="resolve-task-task-1"]').trigger("click");
    await flushPromises();
    const dialog = wrapper.findComponent({ name: "TaskResolveDialog" });
    expect(dialog.exists()).toBe(true);
    expect(dialog.props("task")).toMatchObject({ id: "task-1" });
    expect(dialog.props("open")).toBe(true);
    wrapper.unmount();
  });

  it("「表单配置」门控 task:write：持权限渲染并打开配置弹窗（组 3）", async () => {
    useUserStore().setUserInfo({
      id: "u1",
      username: "u1",
      nickname: "u1",
      roles: [],
      permissions: ["ontology:task:read", "ontology:task:write"],
    });
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    const configButton = wrapper.find('[data-testid="task-form-config-button"]');
    expect(configButton.exists()).toBe(true);
    expect(configButton.text()).toContain("表单配置");
    await configButton.trigger("click");
    await flushPromises();
    const dialog = wrapper.findComponent({ name: "TaskFormConfigDialog" });
    expect(dialog.exists()).toBe(true);
    expect(dialog.props("open")).toBe(true);
    wrapper.unmount();
  });

  it("无 task:write 不渲染「表单配置」入口（组 3）", async () => {
    const wrapper = _mount();
    await flushPromises();
    await flushPromises();
    expect(wrapper.find('[data-testid="task-form-config-button"]').exists()).toBe(false);
    wrapper.unmount();
  });
});
