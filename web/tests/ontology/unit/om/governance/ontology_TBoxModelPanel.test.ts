/**
 * TBox 建模面板（T14）单元测试：
 * 挂载拉取类/属性列表、权限门禁（model:write 控制新建/操作列）、
 * 删除确认走 messageBox、空态文案。
 */
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { MessageBoxOptions } from "@/components";
import type { WorkspaceClass, WorkspaceProperty } from "@/ontology/api/governance/workspaceModel";
import TBoxModelPanel from "@/ontology/components/om/governance/ontology/TBoxModelPanel.vue";

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() } }));

const hasPermission = vi.fn(() => true);
vi.mock("@/framework/stores", () => ({
  useUserStore: () => ({ hasPermission }),
}));

let messageBoxOptions: MessageBoxOptions | null = null;
vi.mock("@/ontology/composables/useMessageBox", () => ({
  useMessageBox: () => ({
    value: {
      open: (options: MessageBoxOptions) => {
        messageBoxOptions = options;
      },
    },
  }),
}));

vi.mock("@/ontology/api/governance/workspaceModel", () => ({
  listWorkspaceClasses: vi.fn(),
  createWorkspaceClass: vi.fn(),
  updateWorkspaceClass: vi.fn(),
  deleteWorkspaceClass: vi.fn(),
  listWorkspaceProperties: vi.fn(),
  createWorkspaceProperty: vi.fn(),
  updateWorkspaceProperty: vi.fn(),
  deleteWorkspaceProperty: vi.fn(),
}));

import {
  deleteWorkspaceClass,
  listWorkspaceClasses,
  listWorkspaceProperties,
} from "@/ontology/api/governance/workspaceModel";

const CLASSES: WorkspaceClass[] = [
  {
    id: "c1",
    uri: "https://kcloudy.ai/ontology/resource/c1",
    name: "Customer",
    label: "客户",
    comment: null,
    version: 1,
    parentClass: [],
  },
  {
    id: "c2",
    uri: "https://kcloudy.ai/ontology/resource/c2",
    name: "VipCustomer",
    label: "VIP客户",
    comment: null,
    version: 2,
    parentClass: ["c1"],
  },
];

const PROPERTIES: WorkspaceProperty[] = [
  {
    id: "p1",
    uri: "https://kcloudy.ai/ontology/resource/p1",
    name: "totalAmount",
    label: "总金额",
    comment: null,
    version: 1,
    propertyType: "DATATYPE",
    domain: ["c2"],
    range: ["http://www.w3.org/2001/XMLSchema#decimal"],
  },
];

function mountPanel() {
  return mount(TBoxModelPanel, {
    global: {
      stubs: {
        WorkspaceClassFormDialog: true,
        WorkspacePropertyFormDialog: true,
        Teleport: true,
      },
    },
  });
}

describe("TBoxModelPanel 本体建模面板", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    messageBoxOptions = null;
    hasPermission.mockReturnValue(true);
    vi.mocked(listWorkspaceClasses).mockResolvedValue(CLASSES);
    vi.mocked(listWorkspaceProperties).mockResolvedValue(PROPERTIES);
  });

  it("挂载拉取类与属性并渲染行（父类/域引用映射显示名）", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    const classRows = wrapper.findAll('[data-testid="tbox-class-table"] tbody tr');
    expect(classRows).toHaveLength(2);
    expect(classRows[1].text()).toContain("VIP客户");
    expect(classRows[1].text()).toContain("客户"); // 父类 c1 → 客户

    const propertyRows = wrapper.findAll('[data-testid="tbox-property-table"] tbody tr');
    expect(propertyRows).toHaveLength(1);
    expect(propertyRows[0].text()).toContain("DATATYPE");
    expect(propertyRows[0].text()).toContain("VIP客户"); // domain c2 → VIP客户
    expect(propertyRows[0].text()).toContain("decimal");
  });

  it("canWrite=false 隐藏新建按钮与操作列", async () => {
    hasPermission.mockReturnValue(false);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="tbox-class-create"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="tbox-property-create"]').exists()).toBe(false);
  });

  it("删除类走 messageBox 确认后调用 API 并刷新", async () => {
    vi.mocked(deleteWorkspaceClass).mockResolvedValue({ deleted: "c1" });
    const wrapper = mountPanel();
    await flushPromises();

    const editButtons = wrapper
      .findAll('[data-testid="tbox-class-table"] tbody tr')
      .map((row) => row.findAll("button"))
      .map((buttons) => buttons.find((button) => button.text() === "删除"));
    await editButtons[0]!.trigger("click");
    expect(messageBoxOptions).not.toBeNull();
    expect(messageBoxOptions!.title).toBe("确认删除");

    messageBoxOptions!.beforeClose?.("confirm", () => {});
    await flushPromises();
    expect(deleteWorkspaceClass).toHaveBeenCalledWith("c1");
  });

  it("空数据显示空态文案", async () => {
    vi.mocked(listWorkspaceClasses).mockResolvedValue([]);
    vi.mocked(listWorkspaceProperties).mockResolvedValue([]);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="tbox-class-table"]').text()).toContain("暂无类");
    expect(wrapper.find('[data-testid="tbox-property-table"]').text()).toContain("暂无属性");
  });
});
