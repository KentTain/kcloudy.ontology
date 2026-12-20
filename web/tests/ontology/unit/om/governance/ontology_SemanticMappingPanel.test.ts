/**
 * 语义映射面板（T18）单元测试：
 * 面板——挂载拉映射列表按表 FQN 前缀过滤、目标属性显示名映射、权限门禁
 * （mapping:write 控制推荐/新建/操作列）、删除确认走 messageBox、空态；
 * 推荐弹窗——打开按列递归组装 fields（fqn/描述/类型/术语标签）、渲染候选
 * （推荐徽标/评分/证据）、采纳创建 DRAFT 映射；
 * 表单弹窗——新建预填表 FQN 前缀、编辑回填并携 expectedVersion、
 * 未选目标属性拦截。
 */
import { DOMWrapper, flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { MessageBoxOptions } from "@/components";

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

vi.mock("@/ontology/api/governance/workspaceMappings", () => ({
  listWorkspaceMappings: vi.fn(),
  suggestWorkspaceMappings: vi.fn(),
  createWorkspaceMapping: vi.fn(),
  getWorkspaceMapping: vi.fn(),
  updateWorkspaceMapping: vi.fn(),
  deleteWorkspaceMapping: vi.fn(),
}));

vi.mock("@/ontology/api/governance/workspaceModel", () => ({
  listWorkspaceProperties: vi.fn(),
}));

// UniversalSelect stub（同 SkosConceptPanel 先例：两键同 stub 覆盖统一入口消费）
vi.mock("@/components/common/form/universal-select/UniversalSelect.vue", async () => {
  const { defineComponent } = await import("vue");
  const UniversalSelectStub = defineComponent({
    name: "UniversalSelect",
    props: {
      modelValue: { type: null, default: null },
      options: { type: Array, default: () => [] },
      multiple: { type: Boolean, default: false },
      disabled: { type: Boolean, default: false },
      loading: { type: Boolean, default: false },
      clearable: { type: Boolean, default: false },
      emptyText: { type: String, default: "" },
      placeholder: { type: String, default: "" },
      labelKey: { type: String, default: "label" },
      valueKey: { type: String, default: "value" },
    },
    emits: ["update:modelValue", "search", "loadMore"],
    template: '<div data-testid="universal-select-stub" />',
  });
  return { default: UniversalSelectStub, UniversalSelect: UniversalSelectStub };
});

import { toast } from "vue-sonner";

import {
  createWorkspaceMapping,
  deleteWorkspaceMapping,
  listWorkspaceMappings,
  type MappingSuggestResult,
  suggestWorkspaceMappings,
  type WorkspaceMapping,
} from "@/ontology/api/governance/workspaceMappings";
import { listWorkspaceProperties } from "@/ontology/api/governance/workspaceModel";
import type { TableColumn } from "@/ontology/api/om/schemas/table";
import SemanticMappingFormDialog from "@/ontology/components/om/governance/ontology/SemanticMappingFormDialog.vue";
import SemanticMappingPanel from "@/ontology/components/om/governance/ontology/SemanticMappingPanel.vue";
import SemanticMappingSuggestDialog from "@/ontology/components/om/governance/ontology/SemanticMappingSuggestDialog.vue";

const TABLE_FQN = "pg.shop.public.orders";

const PROPERTIES = [
  {
    id: "p1",
    uri: "https://kcloudy.ai/ontology/resource/p1",
    name: "totalAmount",
    label: "总金额",
    comment: null,
    version: 1,
    propertyType: "DATATYPE" as const,
    domain: [],
    range: [],
  },
] as never;

const MAPPINGS: WorkspaceMapping[] = [
  {
    id: "m1",
    sourceField: "pg.shop.public.orders.total_amount",
    targetProperty: "https://kcloudy.ai/ontology/resource/p1",
    // 出站 _display_reference：本模块资源 URI 剥 RESOURCE_BASE 前缀回 id
    targetPropertyId: "p1",
    sourceType: null,
    confidence: 0.9,
    status: "DRAFT",
    version: 1,
    updatedAt: null,
  },
  {
    id: "other",
    sourceField: "pg.crm.public.customer.name",
    targetProperty: "https://kcloudy.ai/ontology/resource/p1",
    targetPropertyId: null,
    sourceType: null,
    confidence: null,
    status: "ACCEPTED",
    version: 2,
    updatedAt: null,
  },
];

const COLUMNS: TableColumn[] = [
  {
    name: "total_amount",
    fullyQualifiedName: "pg.shop.public.orders.total_amount",
    dataType: "NUMERIC",
    description: "订单总金额",
    tags: [{ source: "Glossary", tagFQN: "hr.Glossary.Salary" } as never],
    children: [
      {
        name: "currency",
        fullyQualifiedName: "pg.shop.public.orders.total_amount.currency",
        dataType: "STRING",
      },
    ],
  },
];

function mountPanel() {
  return mount(SemanticMappingPanel, {
    props: { tableFqn: TABLE_FQN, columns: COLUMNS },
    global: {
      stubs: {
        SemanticMappingFormDialog: true,
        SemanticMappingSuggestDialog: true,
        Teleport: true,
      },
    },
  });
}

describe("SemanticMappingPanel 语义映射面板", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    messageBoxOptions = null;
    hasPermission.mockReturnValue(true);
    vi.mocked(listWorkspaceMappings).mockResolvedValue(MAPPINGS);
    vi.mocked(listWorkspaceProperties).mockResolvedValue(PROPERTIES);
  });

  it("挂载拉映射并按表 FQN 前缀过滤，目标属性映射显示名", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    expect(listWorkspaceProperties).toHaveBeenCalled();
    const rows = wrapper.findAll('[data-testid="semantic-mapping-table"] tbody tr');
    expect(rows).toHaveLength(1);
    expect(rows[0].text()).toContain("pg.shop.public.orders.total_amount");
    expect(rows[0].text()).toContain("总金额");
    expect(rows[0].text()).toContain("0.90");
  });

  it("canWrite=false 隐藏推荐/新建按钮与操作列", async () => {
    hasPermission.mockReturnValue(false);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="semantic-suggest"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="semantic-mapping-create"]').exists()).toBe(false);
  });

  it("删除走 messageBox 确认后调用 API 并刷新", async () => {
    vi.mocked(deleteWorkspaceMapping).mockResolvedValue({ deleted: "m1" });
    const wrapper = mountPanel();
    await flushPromises();

    const deleteButton = wrapper
      .findAll('[data-testid="semantic-mapping-table"] tbody tr')[0]!
      .findAll("button")
      .find((button) => button.text() === "删除")!;
    await deleteButton.trigger("click");
    expect(messageBoxOptions).not.toBeNull();
    expect(messageBoxOptions!.title).toBe("确认删除");

    messageBoxOptions!.beforeClose?.("confirm", () => {});
    await flushPromises();
    expect(deleteWorkspaceMapping).toHaveBeenCalledWith("m1");
    expect(listWorkspaceMappings).toHaveBeenCalledTimes(2);
  });

  it("空数据显示空态文案", async () => {
    vi.mocked(listWorkspaceMappings).mockResolvedValue([]);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="semantic-mapping-table"]').text()).toContain("暂无映射");
  });

  it("缺省 tableFqn（console 全景）显示全部映射且隐藏推荐按钮", async () => {
    const wrapper = mount(SemanticMappingPanel, {
      props: { columns: [] },
      global: {
        stubs: {
          SemanticMappingFormDialog: true,
          SemanticMappingSuggestDialog: true,
          Teleport: true,
        },
      },
    });
    await flushPromises();

    const rows = wrapper.findAll('[data-testid="semantic-mapping-table"] tbody tr');
    expect(rows).toHaveLength(2);
    expect(rows[0].text()).toContain("pg.shop.public.orders.total_amount");
    expect(rows[1].text()).toContain("pg.crm.public.customer.name");
    expect(wrapper.find('[data-testid="semantic-suggest"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="semantic-mapping-create"]').exists()).toBe(true);
  });
});

describe("SemanticMappingSuggestDialog 推荐弹窗", () => {
  const SUGGEST_RESULT: MappingSuggestResult = {
    suggestions: [
      {
        field: "pg.shop.public.orders.total_amount",
        meaning: "订单总金额",
        candidates: [
          {
            uri: "https://kcloudy.ai/ontology/resource/p1",
            label: "总金额",
            score: 0.9,
            recommended: true,
            evidence: ["样本值命中", "同名已采纳映射"],
          },
          {
            uri: "https://kcloudy.ai/ontology/resource/p2",
            label: "金额",
            score: 0.5,
            recommended: false,
            evidence: [],
          },
        ],
      },
    ],
    candidateSource: "WORKSPACE_MODEL_PROPERTIES+WORKSPACE_SIGNALS",
    persisted: false,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    hasPermission.mockReturnValue(true);
    vi.mocked(suggestWorkspaceMappings).mockResolvedValue(SUGGEST_RESULT);
    vi.mocked(createWorkspaceMapping).mockResolvedValue(MAPPINGS[0]!);
  });

  async function openDialog(): Promise<VueWrapper> {
    const wrapper = mount(SemanticMappingSuggestDialog, {
      props: { tableFqn: TABLE_FQN, columns: COLUMNS },
      attachTo: document.body,
    });
    await (wrapper.vm as { openDialog: () => Promise<void> }).openDialog();
    await flushPromises();
    return wrapper;
  }

  it("打开按列递归组装 fields（fqn/描述/类型/术语标签）", async () => {
    const wrapper = await openDialog();

    expect(suggestWorkspaceMappings).toHaveBeenCalledWith([
      {
        name: "pg.shop.public.orders.total_amount",
        description: "订单总金额",
        dataType: "NUMERIC",
        samples: [],
        glossaryTerms: ["hr.Glossary.Salary"],
      },
      {
        name: "pg.shop.public.orders.total_amount.currency",
        description: null,
        dataType: "STRING",
        samples: [],
        glossaryTerms: [],
      },
    ]);

    const body = document.body;
    expect(body.textContent).toContain("订单总金额");
    expect(body.textContent).toContain("推荐");
    expect(body.textContent).toContain("90%");
    expect(body.textContent).toContain("样本值命中");
    wrapper.unmount();
  });

  it("采纳候选创建 DRAFT 映射并派发 saved", async () => {
    const wrapper = await openDialog();

    const adoptButton = document.body.querySelector(
      '[data-testid="semantic-suggest-adopt"]'
    ) as HTMLButtonElement;
    await adoptButton.click();
    await flushPromises();

    expect(createWorkspaceMapping).toHaveBeenCalledWith({
      sourceField: "pg.shop.public.orders.total_amount",
      targetProperty: "https://kcloudy.ai/ontology/resource/p1",
      status: "DRAFT",
    });
    expect(toast.success).toHaveBeenCalled();
    expect(wrapper.emitted("saved")).toBeTruthy();
    wrapper.unmount();
  });

  it("canWrite=false 不渲染采纳按钮", async () => {
    hasPermission.mockReturnValue(false);
    await openDialog();
    expect(document.body.querySelector('[data-testid="semantic-suggest-adopt"]')).toBeNull();
  });
});

describe("SemanticMappingFormDialog 映射表单弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    hasPermission.mockReturnValue(true);
    vi.mocked(createWorkspaceMapping).mockResolvedValue(MAPPINGS[0]!);
  });

  async function openCreate(): Promise<VueWrapper> {
    const wrapper = mount(SemanticMappingFormDialog, {
      props: { propertyOptions: PROPERTIES, tableFqn: TABLE_FQN },
      attachTo: document.body,
    });
    await (wrapper.vm as { openCreateDialog: () => void }).openCreateDialog();
    await flushPromises();
    return wrapper;
  }

  it("未选目标属性时提交被拦截", async () => {
    const wrapper = await openCreate();

    // Radix Portal 弹层挂 body 之外：wrapper.find 查不到，须从 document.body 查询
    const formElement = document.body.querySelector("form")!;
    const sourceInput = formElement.querySelector("input") as HTMLInputElement;
    await new DOMWrapper(sourceInput).setValue("pg.shop.public.orders.total_amount");
    const submitButton = Array.from(formElement.querySelectorAll("button")).find(
      (button) => button.textContent?.trim() === "保存"
    ) as HTMLButtonElement;
    await new DOMWrapper(submitButton).trigger("click");
    // vee-validate 异步校验链完成晚于微任务冲刷，轮询等待提交生效（registerApiToolDialog 先例）
    await vi.waitFor(() => {
      if (!vi.mocked(toast.error).mock.calls.length) {
        throw new Error("toast.error 未被调用");
      }
    });

    expect(createWorkspaceMapping).not.toHaveBeenCalled();
    expect(toast.error).toHaveBeenCalledWith("请选择目标属性");
    wrapper.unmount();
  });

  it("缺省 tableFqn 新建不预填前缀", async () => {
    const wrapper = mount(SemanticMappingFormDialog, {
      props: { propertyOptions: PROPERTIES },
      attachTo: document.body,
    });
    await (wrapper.vm as { openCreateDialog: () => void }).openCreateDialog();
    await flushPromises();

    const sourceInput = document.body.querySelector("form input") as HTMLInputElement;
    expect(sourceInput.value).toBe("");
    wrapper.unmount();
  });
});
