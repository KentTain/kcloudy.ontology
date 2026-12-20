/**
 * 行内编辑组件单元测试（C2 任务 1.2）
 * 权限门控不渲染编辑入口 / 三形态保存载荷 / 保存失败保持编辑态
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/shared/entityEngine", () => ({
  patchEntityByName: vi.fn(),
}));

vi.mock("@/ontology/api/governance/classification", () => ({
  listTags: vi.fn(async () => [
    { id: "t1", name: "Sensitive", fullyQualifiedName: "PII.Sensitive" },
    { id: "t2", name: "NonSensitive", fullyQualifiedName: "PII.NonSensitive" },
    { id: "t3", name: "Tier1", fullyQualifiedName: "Tier.Tier1" },
  ]),
}));

import { patchEntityByName } from "@/ontology/api/shared/entityEngine";
import InlineEdit from "@/ontology/components/common/InlineEdit.vue";

function mountEdit(props: Record<string, unknown>) {
  return mount(InlineEdit, {
    props: {
      collection: "tables",
      fqn: "pg.prod.orders",
      ...props,
    } as never,
    global: {
      stubs: {
        PeopleSelect: {
          name: "PeopleSelect",
          props: ["modelValue", "multiple", "placeholder"],
          template: `<div data-testid="people-select-stub" />`,
        },
      },
    },
  });
}

describe("InlineEdit 行内编辑组件", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(patchEntityByName).mockResolvedValue({ id: "e1", version: 3 } as never);
  });

  it("无写权限不渲染编辑入口，仅展示值", () => {
    const wrapper = mountEdit({ field: "description", value: "订单表", canEdit: false });
    expect(wrapper.text()).toContain("订单表");
    expect(wrapper.find('[data-testid="inline-edit-trigger-description"]').exists()).toBe(false);
  });

  it("有写权限渲染编辑入口；描述保存走 PATCH add", async () => {
    const wrapper = mountEdit({ field: "description", value: "旧描述", canEdit: true });
    await wrapper.find('[data-testid="inline-edit-trigger-description"]').trigger("click");
    const textarea = wrapper.find('[data-testid="inline-edit-textarea-description"]');
    expect((textarea.element as HTMLTextAreaElement).value).toBe("旧描述");

    await textarea.setValue("新描述");
    await wrapper.find('[data-testid="inline-edit-save-description"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "add", path: "/description", value: "新描述" },
    ]);
    expect(wrapper.emitted("saved")).toHaveLength(1);
    expect(wrapper.find('[data-testid="inline-edit-textarea-description"]').exists()).toBe(false);
  });

  it("tags 形态：懒加载标签列表、勾选后保存 tagFQN 载荷", async () => {
    const { listTags } = await import("@/ontology/api/governance/classification");
    const wrapper = mountEdit({ field: "tags", value: [{ tagFQN: "Tier.Tier1" }], canEdit: true });
    await wrapper.find('[data-testid="inline-edit-trigger-tags"]').trigger("click");
    await flushPromises();
    expect(listTags).toHaveBeenCalled();

    const tagOption = wrapper.find(
      '[data-testid="inline-edit-tag-option-PII.Sensitive"] input[type="checkbox"]'
    );
    await (tagOption as unknown as { setChecked: () => Promise<void> }).setChecked();
    await wrapper.find('[data-testid="inline-edit-save-tags"]').trigger("click");
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "add", path: "/tags", value: [{ tagFQN: "Tier.Tier1" }, { tagFQN: "PII.Sensitive" }] },
    ]);
  });

  it("owner 形态：编辑态渲染人员选择器，草稿保存 owner 引用", async () => {
    const wrapper = mountEdit({
      field: "owner",
      value: { id: "u1", type: "user", name: "张三" },
      canEdit: true,
    });
    await wrapper.find('[data-testid="inline-edit-trigger-owner"]').trigger("click");
    expect(wrapper.find('[data-testid="people-select-stub"]').exists()).toBe(true);

    const vm = wrapper.vm as unknown as {
      draftOwner: { id: string; type: string; name: string } | null;
      saveDraft: () => Promise<void>;
    };
    vm.draftOwner = { id: "u2", type: "user", name: "李四" };
    await vm.saveDraft();
    await flushPromises();

    expect(patchEntityByName).toHaveBeenCalledWith("tables", "pg.prod.orders", [
      { op: "add", path: "/owner", value: { id: "u2", type: "user", name: "李四" } },
    ]);
  });

  it("保存失败保持编辑态且不抛 saved", async () => {
    vi.mocked(patchEntityByName).mockRejectedValueOnce(new Error("400"));
    const wrapper = mountEdit({ field: "description", value: "旧描述", canEdit: true });
    await wrapper.find('[data-testid="inline-edit-trigger-description"]').trigger("click");
    await wrapper.find('[data-testid="inline-edit-save-description"]').trigger("click");
    await flushPromises();

    expect(wrapper.find('[data-testid="inline-edit-textarea-description"]').exists()).toBe(true);
    expect(wrapper.emitted("saved")).toBeUndefined();
  });
});
