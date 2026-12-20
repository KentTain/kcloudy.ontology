/**
 * TagsInlineCell 行内编辑单元测试
 * 通道过滤展示 / 权限门控 / 保存合成完整 tags 数组（本通道重写 + 其余条目保留）
 */

import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import TagsInlineCell from "@/ontology/components/om/common/tags-inline-cell/TagsInlineCell.vue";

const mixedTags = [
  { tagFQN: "PII.Sensitive", displayName: "敏感", source: "Classification" },
  { tagFQN: "PII.Public", displayName: "公开", source: "Classification" },
  { tagFQN: "客户.订单", displayName: "订单术语", source: "Glossary" },
  { tagFQN: "Tier.Tier1", source: "Classification" },
  { tagFQN: "Certification.Gold", source: "Classification" },
];

function mountCell(props: Record<string, unknown>) {
  return mount(TagsInlineCell, {
    props: props as never,
    global: {
      stubs: {
        TagPicker: {
          name: "TagPicker",
          props: ["modelValue", "disabled", "placeholder", "sameWidth"],
          template: `<div data-testid="tag-picker-stub" />`,
        },
        GlossaryTermPicker: {
          name: "GlossaryTermPicker",
          props: ["modelValue", "disabled", "placeholder", "sameWidth"],
          template: `<div data-testid="glossary-term-picker-stub" />`,
        },
        SmartTooltip: {
          name: "SmartTooltip",
          template: `<div><slot /></div>`,
        },
      },
    },
  });
}

function option(tagFQN: string, label: string, source: string): TagLabelOption {
  return { label, tag: { displayName: label, source, tagFQN }, value: tagFQN };
}

describe("TagsInlineCell 行内编辑单元", () => {
  it("标签通道只展示分类标签（排除术语与系统条目）", () => {
    const wrapper = mountCell({ kind: "tags", tags: mixedTags, canEdit: false });
    expect(wrapper.text()).toContain("敏感");
    expect(wrapper.text()).not.toContain("订单术语");
    expect(wrapper.text()).not.toContain("Tier.Tier1");
    expect(wrapper.text()).toContain("+1");
  });

  it("术语通道只展示 Glossary 条目", () => {
    const wrapper = mountCell({ kind: "glossary", tags: mixedTags, canEdit: false });
    expect(wrapper.text()).toContain("订单术语");
    expect(wrapper.text()).not.toContain("敏感");
  });

  it("无标签显示占位符", () => {
    const wrapper = mountCell({ kind: "tags", tags: [], canEdit: false });
    expect(wrapper.text()).toContain("-");
  });

  it("无写权限不渲染编辑入口", () => {
    const wrapper = mountCell({ kind: "tags", tags: mixedTags, canEdit: false });
    expect(wrapper.find('[data-testid="tags-inline-cell-edit"]').exists()).toBe(false);
  });

  it("保存标签时合成完整数组：新标签重写本通道，术语与系统条目保留", async () => {
    const wrapper = mountCell({ kind: "tags", tags: mixedTags, canEdit: true });
    await wrapper.find('[data-testid="tags-inline-cell-edit"]').trigger("click");
    expect(wrapper.find('[data-testid="tag-picker-stub"]').exists()).toBe(true);

    const picker = wrapper.findComponent({ name: "TagPicker" });
    picker.vm.$emit("update:modelValue", [option("PII.New", "新标签", "Classification")]);

    await wrapper.find('[data-testid="tags-inline-cell-save"]').trigger("click");
    const emitted = wrapper.emitted("save");
    expect(emitted).toHaveLength(1);
    expect(emitted?.[0]?.[0]).toEqual([
      { displayName: "新标签", source: "Classification", tagFQN: "PII.New" },
      { displayName: "订单术语", source: "Glossary", tagFQN: "客户.订单" },
      { source: "Classification", tagFQN: "Tier.Tier1" },
      { source: "Classification", tagFQN: "Certification.Gold" },
    ]);
    expect(wrapper.find('[data-testid="tag-picker-stub"]').exists()).toBe(false);
  });

  it("保存术语时保留分类标签与系统条目", async () => {
    const wrapper = mountCell({ kind: "glossary", tags: mixedTags, canEdit: true });
    await wrapper.find('[data-testid="tags-inline-cell-edit"]').trigger("click");

    const picker = wrapper.findComponent({ name: "GlossaryTermPicker" });
    picker.vm.$emit("update:modelValue", [option("客户.新术语", "新术语", "Glossary")]);

    await wrapper.find('[data-testid="tags-inline-cell-save"]').trigger("click");
    const emitted = wrapper.emitted("save");
    expect(emitted?.[0]?.[0]).toEqual([
      { displayName: "新术语", source: "Glossary", tagFQN: "客户.新术语" },
      { displayName: "敏感", source: "Classification", tagFQN: "PII.Sensitive" },
      { displayName: "公开", source: "Classification", tagFQN: "PII.Public" },
      { source: "Classification", tagFQN: "Tier.Tier1" },
      { source: "Classification", tagFQN: "Certification.Gold" },
    ]);
  });

  it("取消编辑回滚到展示态且不触发 save", async () => {
    const wrapper = mountCell({ kind: "tags", tags: mixedTags, canEdit: true });
    await wrapper.find('[data-testid="tags-inline-cell-edit"]').trigger("click");
    await wrapper.find('[data-testid="tags-inline-cell-cancel"]').trigger("click");
    expect(wrapper.find('[data-testid="tag-picker-stub"]').exists()).toBe(false);
    expect(wrapper.emitted("save")).toBeUndefined();
  });
});
