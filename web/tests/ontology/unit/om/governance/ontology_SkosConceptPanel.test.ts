/**
 * SKOS 概念工作台（T17）单元测试：
 * 面板——挂载拉取体系/概念列表、引用映射显示名（broader/所属体系）、
 * 权限门禁（skos:write 控制新建/导入/操作列）、删除确认走 messageBox、空态；
 * 导入弹窗——打开拉取术语库、选择后拉术语、提交映射 payload
 * （fqn/parentFqn/synonyms/glossary 元数据）。
 */
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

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

vi.mock("@/ontology/api/governance/workspaceSkos", () => ({
  listWorkspaceConceptSchemes: vi.fn(),
  listWorkspaceConcepts: vi.fn(),
  getWorkspaceConceptScheme: vi.fn(),
  createWorkspaceConceptScheme: vi.fn(),
  updateWorkspaceConceptScheme: vi.fn(),
  deleteWorkspaceConceptScheme: vi.fn(),
  getWorkspaceConcept: vi.fn(),
  createWorkspaceConcept: vi.fn(),
  updateWorkspaceConcept: vi.fn(),
  deleteWorkspaceConcept: vi.fn(),
  importWorkspaceConceptsFromGlossary: vi.fn(),
}));

vi.mock("@/ontology/api/om/definition/glossary", () => ({
  glossary: {
    listGlossaries: vi.fn(),
    listGlossaryTerms: vi.fn(),
  },
}));

// UniversalSelect stub（同 LineageToolbar 先例：底层文件两键同 stub，
// 覆盖统一入口 named 消费与 default 导出两条路径）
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
      labelKey: { type: String, default: "label" },
      valueKey: { type: String, default: "value" },
    },
    emits: ["update:modelValue", "search", "loadMore"],
    template: '<div data-testid="universal-select-stub" />',
  });
  return { default: UniversalSelectStub, UniversalSelect: UniversalSelectStub };
});

import { toast } from "vue-sonner";
import type {
  WorkspaceConcept,
  WorkspaceConceptScheme,
} from "@/ontology/api/governance/workspaceSkos";
import {
  deleteWorkspaceConcept,
  importWorkspaceConceptsFromGlossary,
  listWorkspaceConceptSchemes,
  listWorkspaceConcepts,
} from "@/ontology/api/governance/workspaceSkos";
import { glossary } from "@/ontology/api/om/definition/glossary";
import type { Glossary, GlossaryTerm } from "@/ontology/api/om/schemas/glossary";
import SkosConceptPanel from "@/ontology/components/om/governance/ontology/SkosConceptPanel.vue";

const SCHEMES: WorkspaceConceptScheme[] = [
  {
    id: "s1",
    uri: "https://kcloudy.ai/ontology/resource/s1",
    prefLabel: "客户域",
    status: "PUBLISHED",
    version: 1,
    updatedAt: "2026-10-14T00:00:00+00:00",
    description: "客户相关概念",
    glossaryFqn: "hr.Glossary",
  },
];

const CONCEPTS: WorkspaceConcept[] = [
  {
    id: "c1",
    uri: "https://kcloudy.ai/ontology/resource/c1",
    prefLabel: "客户",
    status: "DRAFT",
    version: 1,
    updatedAt: null,
    altLabel: ["Customer"],
    definition: ["购买方"],
    scheme: "s1",
    broader: [],
    narrower: [],
  },
  {
    id: "c2",
    uri: "https://kcloudy.ai/ontology/resource/c2",
    prefLabel: "VIP客户",
    status: "PUBLISHED",
    version: 2,
    updatedAt: null,
    altLabel: [],
    definition: [],
    scheme: "s1",
    broader: ["c1"],
    narrower: [],
  },
];

function mountPanel() {
  return mount(SkosConceptPanel, {
    global: {
      stubs: {
        SkosSchemeFormDialog: true,
        SkosConceptFormDialog: true,
        SkosImportDialog: true,
        Teleport: true,
      },
    },
  });
}

describe("SkosConceptPanel SKOS 概念工作台", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    messageBoxOptions = null;
    hasPermission.mockReturnValue(true);
    vi.mocked(listWorkspaceConceptSchemes).mockResolvedValue(SCHEMES);
    vi.mocked(listWorkspaceConcepts).mockResolvedValue(CONCEPTS);
  });

  it("挂载拉取体系与概念并渲染行（broader/所属体系映射显示名）", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    const schemeRows = wrapper.findAll('[data-testid="skos-scheme-table"] tbody tr');
    expect(schemeRows).toHaveLength(1);
    expect(schemeRows[0].text()).toContain("客户域");
    expect(schemeRows[0].text()).toContain("术语库 hr.Glossary");
    expect(schemeRows[0].text()).toContain("已发布");

    const conceptRows = wrapper.findAll('[data-testid="skos-concept-table"] tbody tr');
    expect(conceptRows).toHaveLength(2);
    expect(conceptRows[1].text()).toContain("VIP客户");
    expect(conceptRows[1].text()).toContain("客户"); // broader c1 → 客户
    expect(conceptRows[1].text()).toContain("客户域"); // scheme s1 → 客户域
    expect(conceptRows[0].text()).toContain("Customer");
    expect(conceptRows[0].text()).toContain("购买方");
  });

  it("canWrite=false 隐藏新建/导入按钮与操作列", async () => {
    hasPermission.mockReturnValue(false);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="skos-scheme-create"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="skos-concept-create"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="skos-import"]').exists()).toBe(false);
  });

  it("删除概念走 messageBox 确认后调用 API 并刷新", async () => {
    vi.mocked(deleteWorkspaceConcept).mockResolvedValue({ deleted: "c1" });
    const wrapper = mountPanel();
    await flushPromises();

    const deleteButtons = wrapper
      .findAll('[data-testid="skos-concept-table"] tbody tr')
      .map((row) => row.findAll("button"))
      .map((buttons) => buttons.find((button) => button.text() === "删除"));
    await deleteButtons[0]!.trigger("click");
    expect(messageBoxOptions).not.toBeNull();
    expect(messageBoxOptions!.title).toBe("确认删除");

    messageBoxOptions!.beforeClose?.("confirm", () => {});
    await flushPromises();
    expect(deleteWorkspaceConcept).toHaveBeenCalledWith("c1");
    expect(listWorkspaceConcepts).toHaveBeenCalledTimes(2);
  });

  it("空数据显示空态文案", async () => {
    vi.mocked(listWorkspaceConceptSchemes).mockResolvedValue([]);
    vi.mocked(listWorkspaceConcepts).mockResolvedValue([]);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="skos-scheme-table"]').text()).toContain("暂无体系");
    expect(wrapper.find('[data-testid="skos-concept-table"]').text()).toContain("暂无概念");
  });
});

describe("SkosImportDialog 术语库导入弹窗", () => {
  // 面板 describe 对弹窗用 stubs——真实组件须经 importActual 取
  let RealImportDialog: unknown;

  beforeAll(async () => {
    const mod = await vi.importActual<{
      default: unknown;
    }>("@/ontology/components/om/governance/ontology/SkosImportDialog.vue");
    RealImportDialog = mod.default;
  });

  const GLOSSARIES: Glossary[] = [
    {
      id: "g1",
      name: "hr",
      displayName: "人力资源术语",
      fullyQualifiedName: "hr.Glossary",
    },
  ];

  const TERMS: GlossaryTerm[] = [
    {
      id: "t1",
      name: "Employee",
      displayName: "员工",
      fullyQualifiedName: "hr.Glossary.Employee",
      description: "在职人员",
      synonyms: ["Staff", "职员"],
    },
    {
      id: "t2",
      name: "Salary",
      displayName: "薪资",
      fullyQualifiedName: "hr.Glossary.Employee.Salary",
      parent: { fullyQualifiedName: "hr.Glossary.Employee", name: "Employee" },
    },
  ];

  // Radix Portal 弹层挂 body 之外：须从 document.body 查询（wrapper.find 查不到）
  function body(): HTMLElement {
    return document.body;
  }

  async function openDialog(): Promise<VueWrapper> {
    const wrapper = mount(RealImportDialog as never, { attachTo: document.body });
    await (wrapper.vm as { openDialog: () => Promise<void> }).openDialog();
    await flushPromises();
    return wrapper;
  }

  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
    vi.mocked(glossary.listGlossaries).mockResolvedValue({
      data: GLOSSARIES,
      total: 1,
      page: 1,
      page_size: 1000,
    } as never);
    vi.mocked(glossary.listGlossaryTerms).mockResolvedValue({
      data: TERMS,
      total: 2,
      page: 1,
      page_size: 1000,
    } as never);
    vi.mocked(importWorkspaceConceptsFromGlossary).mockResolvedValue({
      schemeId: "s1",
      glossary: "人力资源术语",
      imported: 2,
    });
  });

  it("打开拉取术语库，选择后拉取术语并预览数量", async () => {
    const wrapper = await openDialog();
    expect(glossary.listGlossaries).toHaveBeenCalledWith({ limit: 1000 });

    wrapper.findComponent({ name: "UniversalSelect" }).vm.$emit("update:modelValue", GLOSSARIES[0]);
    await flushPromises();
    expect(glossary.listGlossaryTerms).toHaveBeenCalledWith({
      glossaryFqn: "hr.Glossary",
      limit: 1000,
    });
    expect(body().querySelector('[data-testid="skos-import-preview"]')?.textContent).toContain(
      "2 个术语"
    );
    wrapper.unmount();
  });

  it("提交映射 payload（fqn/parentFqn/synonyms/glossary 元数据）", async () => {
    const wrapper = await openDialog();
    wrapper.findComponent({ name: "UniversalSelect" }).vm.$emit("update:modelValue", GLOSSARIES[0]);
    await flushPromises();

    await (body().querySelector('[data-testid="skos-import-submit"]') as HTMLButtonElement).click();
    await flushPromises();

    expect(importWorkspaceConceptsFromGlossary).toHaveBeenCalledWith({
      glossary: { displayName: "人力资源术语", name: "hr" },
      glossaryFqn: "hr.Glossary",
      terms: [
        {
          fqn: "hr.Glossary.Employee",
          fullyQualifiedName: "hr.Glossary.Employee",
          name: "Employee",
          displayName: "员工",
          parentFqn: null,
          parent: null,
          description: "在职人员",
          synonyms: ["Staff", "职员"],
        },
        {
          fqn: "hr.Glossary.Employee.Salary",
          fullyQualifiedName: "hr.Glossary.Employee.Salary",
          name: "Salary",
          displayName: "薪资",
          parentFqn: "hr.Glossary.Employee",
          parent: "hr.Glossary.Employee",
          description: null,
          synonyms: [],
        },
      ],
    });
    expect(toast.success).toHaveBeenCalled();
    expect(wrapper.emitted("saved")).toBeTruthy();
    wrapper.unmount();
  });

  it("术语库为空时提交按钮禁用", async () => {
    vi.mocked(glossary.listGlossaryTerms).mockResolvedValue({
      data: [],
      total: 0,
      page: 1,
      page_size: 1000,
    } as never);
    const wrapper = await openDialog();
    wrapper.findComponent({ name: "UniversalSelect" }).vm.$emit("update:modelValue", GLOSSARIES[0]);
    await flushPromises();
    expect(
      (body().querySelector('[data-testid="skos-import-submit"]') as HTMLButtonElement).disabled
    ).toBe(true);
    wrapper.unmount();
  });
});
