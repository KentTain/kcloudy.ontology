/**
 * 术语关联弹窗单元测试（C9 A4）
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/governance/glossary", () => ({
  RELATION_TYPES: [
    "relatedTo",
    "synonymOf",
    "antonymOf",
    "hypernymOf",
    "hyponymOf",
    "partOf",
    "hasPart",
    "calculatedFrom",
    "usedToCalculate",
    "seeAlso",
    "subClassOf",
    "superClassOf",
  ],
  listRelatedTerms: vi.fn(async () => [{ fromId: "t1", toId: "t2", relationType: "synonymOf" }]),
  addRelatedTerm: vi.fn(),
  removeRelatedTerm: vi.fn(),
}));

import { addRelatedTerm, removeRelatedTerm } from "@/ontology/api/governance/glossary";
import TermRelationsDialog from "@/ontology/components/governance/TermRelationsDialog.vue";

const term = {
  id: "t1",
  name: "customer",
  fullyQualifiedName: "crm.customer",
  version: 0.1,
  deleted: false,
  status: "Approved",
};

const terms = [
  term,
  {
    id: "t2",
    name: "vip",
    fullyQualifiedName: "crm.customer.vip",
    version: 0.1,
    deleted: false,
    status: "Approved",
  },
  {
    id: "t3",
    name: "other",
    fullyQualifiedName: "crm.other",
    version: 0.1,
    deleted: false,
    status: "Draft",
  },
];

async function mountDialog() {
  const wrapper = mount(TermRelationsDialog, {
    props: { open: false, term: null, terms: terms as never },
    attachTo: document.body,
  });
  await wrapper.setProps({ open: true, term: term as never });
  await flushPromises();
  await flushPromises();
  return wrapper;
}

describe("TermRelationsDialog 术语关联弹窗", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  it("open 后加载关联列表并排除自身目标选项", async () => {
    const wrapper = await mountDialog();
    expect(document.body.textContent).toContain("vip");
    expect(document.body.textContent).toContain("synonymOf");
    wrapper.unmount();

    // 目标选项排除自身：选项数据经 vm 验证
    const page = wrapper.vm as unknown as { targetOptions: { value: string }[] };
    expect(page.targetOptions.map((option) => option.value)).toEqual(["t2", "t3"]);
  });

  it("新增关联带关系类型与目标 id，成功后刷新列表", async () => {
    vi.mocked(addRelatedTerm).mockResolvedValue({} as never);
    const wrapper = await mountDialog();
    const page = wrapper.vm as unknown as {
      targetTermId: string | null;
      relationType: string;
      submitAdd: () => Promise<void>;
      relations: unknown[];
    };
    page.targetTermId = "t3";
    page.relationType = "relatedTo";
    await page.submitAdd();
    await flushPromises();

    expect(addRelatedTerm).toHaveBeenCalledWith("t1", "t3", "relatedTo");
    expect(page.relations).toHaveLength(1);
  });

  it("删除关联按 toId 调用端点", async () => {
    vi.mocked(removeRelatedTerm).mockResolvedValue({} as never);
    const wrapper = await mountDialog();
    const page = wrapper.vm as unknown as {
      handleRemove: (relation: {
        fromId: string;
        toId: string;
        relationType: string;
      }) => Promise<void>;
    };
    await page.handleRemove({ fromId: "t1", toId: "t2", relationType: "synonymOf" });
    await flushPromises();

    expect(removeRelatedTerm).toHaveBeenCalledWith("t1", "t2");
  });
});
