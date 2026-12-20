import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { type Glossary } from "@/ontology/api/om";
import GlossaryTreeNav from "@/ontology/components/om/governance/glossary/GlossaryTreeNav.vue";

const listGlossaryTerms = vi.fn();

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() } }));

vi.mock("@/ontology/api/om", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/ontology/api/om")>();
  return {
    ...actual,
    metadataClient: {
      api: {
        glossary: {
          listGlossaryTerms: (...args: Parameters<typeof listGlossaryTerms>) =>
            listGlossaryTerms(...args),
        },
      },
    },
  };
});

const GLOSSARY: Glossary = {
  displayName: "HR 开放术语",
  fullyQualifiedName: "hr-open",
  id: "g1",
  name: "hr-open",
  provider: "system",
  termCount: 5,
  type: "glossary",
} as Glossary;

/** glossary 参数 → 库下全量扁平术语列表（组件按 FQN 段前端建树，四级截断） */
const ALL_TERMS = [
  { fullyQualifiedName: "hr-open.HR", id: "t1", name: "HR" },
  { fullyQualifiedName: "hr-open.Payroll", id: "t2", name: "Payroll" },
  { fullyQualifiedName: "hr-open.HR.Employee", id: "t1-1", name: "Employee" },
  { fullyQualifiedName: "hr-open.HR.Employee.Contract", id: "t1-1-1", name: "Contract" },
  {
    // 四级之外的深层术语：不入树，只能经右侧详情管理
    fullyQualifiedName: "hr-open.HR.Employee.Contract.Deep",
    id: "t1-1-1-1",
    name: "Deep",
  },
];

function mockTermList() {
  listGlossaryTerms.mockImplementation(async (params: { glossary?: string }) => ({
    data: params.glossary === "hr-open" ? ALL_TERMS.map((term) => ({ ...term })) : [],
    paging: {},
  }));
}

interface TreeNavProps {
  glossaries?: Glossary[];
  selectedGlossaryFqn?: string;
  selectedTermFqn?: string;
}

describe("GlossaryTreeNav", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockTermList();
  });

  function mountTree(props: TreeNavProps = {}) {
    return mount(GlossaryTreeNav, {
      props: {
        glossaries: props.glossaries ?? [GLOSSARY],
        selectedGlossaryFqn: props.selectedGlossaryFqn,
        selectedTermFqn: props.selectedTermFqn,
      },
    });
  }

  async function expandToGrandchild(wrapper: Awaited<ReturnType<typeof mountTree>>) {
    await wrapper.findAll("nav > div")[0].find('[role="button"]').trigger("click");
    await flushPromises();
    let termRows = wrapper.findAll("nav > button");
    await termRows[0].find('[role="button"]').trigger("click");
    await flushPromises();
    termRows = wrapper.findAll("nav > button");
    const employeeRow = termRows.find((row) => row.text().includes("Employee"));
    await employeeRow?.find('[role="button"]').trigger("click");
    await flushPromises();
  }

  it("渲染术语库节点并在点击时触发选中事件", async () => {
    const wrapper = mountTree();

    const rows = wrapper.findAll("nav > div");
    expect(rows).toHaveLength(1);
    expect(rows[0].text()).toContain("HR 开放术语");
    expect(rows[0].text()).toContain("5 个术语");

    await rows[0].find("button").trigger("click");
    expect(wrapper.emitted("select-glossary")).toEqual([["hr-open"]]);
  });

  it("展开术语库后按全量术语建树，点击术语触发 select-term", async () => {
    const wrapper = mountTree();

    await wrapper.findAll("nav > div")[0].find('[role="button"]').trigger("click");
    await flushPromises();

    expect(listGlossaryTerms).toHaveBeenCalledWith(
      expect.objectContaining({ glossary: "hr-open", limit: 1000 })
    );
    expect(wrapper.text()).toContain("HR");
    expect(wrapper.text()).toContain("Payroll");
    // 子节点数由前端计算：HR 下有 1 个可见子术语（Employee）
    expect(wrapper.text()).not.toContain("Contract");

    const termRows = wrapper.findAll("nav > button");
    await termRows[0].trigger("click");
    expect(wrapper.emitted("select-term")).toEqual([["hr-open.HR"]]);
  });

  it("四级截断：孙术语为叶子不再渲染展开控件", async () => {
    const wrapper = mountTree();
    await expandToGrandchild(wrapper);

    expect(wrapper.text()).toContain("Contract");
    const termRows = wrapper.findAll("nav > button");
    const contractRow = termRows.find((row) => row.text().includes("Contract"));
    expect(contractRow).toBeDefined();
    // 孙术语（第四级）不提供展开控件，更深层级不出现在树中
    expect(contractRow?.find('[role="button"]').exists()).toBe(false);
    expect(wrapper.text()).not.toContain("Deep");
  });

  it("revealTerm 按 FQN 逐级展开并高亮目标术语", async () => {
    const wrapper = mountTree({ selectedGlossaryFqn: "hr-open", selectedTermFqn: "hr-open.HR.Employee.Contract" });
    await flushPromises();

    expect(listGlossaryTerms).toHaveBeenCalledWith(
      expect.objectContaining({ glossary: "hr-open" })
    );
    const contractRow = wrapper
      .findAll("nav > button")
      .find((row) => row.text().includes("Contract"));
    expect(contractRow?.classes()).toContain("bg-accent");
    // 祖先链自动展开
    expect(wrapper.text()).toContain("Employee");
  });

  it("refreshGlossary 重建库子树并保留展开态", async () => {
    const wrapper = mountTree();
    await expandToGrandchild(wrapper);
    const callsBefore = listGlossaryTerms.mock.calls.length;

    const exposed = wrapper.vm as unknown as {
      refreshGlossary: (glossaryFqn?: string) => Promise<void>;
    };
    await exposed.refreshGlossary("hr-open");
    await flushPromises();

    expect(listGlossaryTerms.mock.calls.length).toBeGreaterThan(callsBefore);
    expect(wrapper.text()).toContain("Payroll");
    expect(wrapper.text()).toContain("Contract");
  });
});
