/**
 * 术语细节字段单元测试（C10 余项 B5）：面板分区渲染 / 编辑弹窗 op 推导
 * （缺失 add、已有 replace、清空 remove）/ 提交契约与 saved 事件。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/shared/entityEngine", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/ontology/api/shared/entityEngine")>();
  return { ...original, patchEntityByName: vi.fn() };
});

vi.mock("@/framework/utils/feedback", async () => {
  const actual = await vi.importActual("@/framework/utils/feedback");
  return { ...actual };
});

import PeopleSelect from "@/components/common/feedback/people-select/PeopleSelect.vue";
import { patchEntityByName } from "@/ontology/api/shared/entityEngine";
import GlossaryTermDetailPanel from "@/ontology/components/governance/GlossaryTermDetailPanel.vue";
import type { GlossaryTerm } from "@/ontology/types";

const BASE_TERM: GlossaryTerm = {
  id: "t1",
  name: "customer",
  fullyQualifiedName: "crm.customer",
  version: 0.1,
  deleted: false,
  displayName: "客户",
  status: "Approved",
  synonyms: ["数据表"],
  references: [{ name: "Wiki", endpoint: "https://wiki.example.com/customer" }],
  reviewers: [{ id: "u1", name: "alice" }],
};

function mountPanel(term: GlossaryTerm = BASE_TERM, canEdit = true) {
  return mount(GlossaryTermDetailPanel, {
    props: { term, canEdit },
    attachTo: document.body,
  });
}

function bodyQuery(selector: string): HTMLElement {
  const element = document.body.querySelector(selector);
  expect(element, `${selector} 应渲染`).toBeTruthy();
  return element as HTMLElement;
}

describe("GlossaryTermDetailPanel 术语细节分区", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = "";
  });

  it("渲染同义词徽标 / 评审人 / 引用资源三分区", () => {
    const wrapper = mountPanel();
    expect(wrapper.find('[data-testid="term-synonym-badge"]').text()).toBe("数据表");
    expect(wrapper.find('[data-testid="term-reviewer-item"]').text()).toContain("alice");
    const reference = wrapper.find('[data-testid="term-reference-Wiki"]');
    expect(reference.text()).toBe("Wiki");
    expect(reference.attributes("href")).toBe("https://wiki.example.com/customer");
  });

  it("canEdit=false 隐藏编辑入口", () => {
    const wrapper = mountPanel(BASE_TERM, false);
    expect(wrapper.find('[data-testid="open-term-detail-edit"]').exists()).toBe(false);
  });

  it("编辑提交：已有字段 replace、新增引用并入、synonyms 展开提交", async () => {
    const wrapper = mountPanel();
    await flushPromises();

    await wrapper.find('[data-testid="open-term-detail-edit"]').trigger("click");
    await flushPromises();

    // 同义词输入（common Input testid 落根 div，native input 是子元素）
    const synonymNative = bodyQuery(
      '[data-testid="term-synonyms-input"] input'
    ) as HTMLInputElement;
    synonymNative.value = "数据表, 物理表";
    synonymNative.dispatchEvent(new Event("input"));
    await flushPromises();

    // 新增一行引用（Modal 内容 teleport 到 body，用 body 查询 + 原生 click）
    bodyQuery('[data-testid="add-reference"]').click();
    await flushPromises();
    const row = bodyQuery('[data-testid="reference-row-1"]');
    const nameInput = row.querySelector("input") as HTMLInputElement;
    const endpointInput = row.querySelectorAll("input")[1] as HTMLInputElement;
    nameInput.value = "Confluence";
    nameInput.dispatchEvent(new Event("input"));
    endpointInput.value = "https://confluence.example.com/customer";
    endpointInput.dispatchEvent(new Event("input"));
    await flushPromises();

    vi.mocked(patchEntityByName).mockResolvedValueOnce({} as never);
    bodyQuery('[data-testid="submit-term-detail"]').click();
    await flushPromises();
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledWith("glossaryTerms", "crm.customer", [
      { op: "replace", path: "/synonyms", value: ["数据表", "物理表"] },
      {
        op: "replace",
        path: "/reviewers",
        value: [{ id: "u1", name: "alice", type: "user" }],
      },
      {
        op: "replace",
        path: "/references",
        value: [
          { name: "Wiki", endpoint: "https://wiki.example.com/customer" },
          { name: "Confluence", endpoint: "https://confluence.example.com/customer" },
        ],
      },
    ]);
    expect(wrapper.emitted("saved")).toHaveLength(1);
  });

  it("编辑提交：缺失字段 add、清空已有字段 remove", async () => {
    const wrapper = mountPanel({
      ...BASE_TERM,
      synonyms: undefined,
      reviewers: [{ id: "u1", name: "alice" }],
      references: [{ name: "Wiki" }],
    });
    await flushPromises();

    await wrapper.find('[data-testid="open-term-detail-edit"]').trigger("click");
    await flushPromises();

    // 同义词缺失 → 输入新值走 add；评审人清空（update:modelValue 空数组）→ remove；
    // 引用删除唯一行 → remove
    const synonymNative = bodyQuery(
      '[data-testid="term-synonyms-input"] input'
    ) as HTMLInputElement;
    synonymNative.value = "物理表";
    synonymNative.dispatchEvent(new Event("input"));
    await flushPromises();

    wrapper.findComponent(PeopleSelect).vm.$emit("update:modelValue", []);

    bodyQuery('[data-testid="remove-reference-0"]').click();
    await flushPromises();

    vi.mocked(patchEntityByName).mockResolvedValueOnce({} as never);
    bodyQuery('[data-testid="submit-term-detail"]').click();
    await flushPromises();
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledWith("glossaryTerms", "crm.customer", [
      { op: "add", path: "/synonyms", value: ["物理表"] },
      { op: "remove", path: "/reviewers" },
      { op: "remove", path: "/references" },
    ]);
  });
});
