/**
 * reactions 表情栏单元测试（C10 余项 B1 尾巴）：
 * 聚合计数 / 当前用户已选高亮 / 点击条目与面板表情 emit toggle。
 */

import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { ReactionEntry } from "@/ontology/api/collaboration/feed";
import ReactionBar from "@/ontology/components/collaboration/ReactionBar.vue";

const REACTIONS: ReactionEntry[] = [
  { reactionType: "heart", user: { id: "u1" }, reactedAt: "t1" },
  { reactionType: "heart", user: { id: "u2" }, reactedAt: "t2" },
  { reactionType: "rocket", user: { id: "u2" }, reactedAt: "t3" },
];

function mountBar(reactions: ReactionEntry[] = REACTIONS, currentUserId = "u1") {
  return mount(ReactionBar, { props: { reactions, currentUserId } });
}

describe("ReactionBar 表情栏", () => {
  it("按型聚合计数渲染条目，当前用户已选型高亮", () => {
    const wrapper = mountBar();
    const heart = wrapper.find('[data-testid="reaction-chip-heart"]');
    expect(heart.text()).toBe("❤️ 2");
    // u1 已选 heart → 高亮类；rocket 非 u1 已选 → 无高亮
    expect(heart.classes()).toContain("border-primary");
    const rocket = wrapper.find('[data-testid="reaction-chip-rocket"]');
    expect(rocket.text()).toBe("🚀 1");
    expect(rocket.classes()).not.toContain("border-primary");
  });

  it("点击条目 emit toggle（同型再点由后端取消）", async () => {
    const wrapper = mountBar();
    await wrapper.find('[data-testid="reaction-chip-heart"]').trigger("click");
    expect(wrapper.emitted("toggle")).toEqual([["heart"]]);
  });

  it("展开 8 型面板，点选表情 emit toggle 并收起", async () => {
    const wrapper = mountBar([], "u9");
    await wrapper.find('[data-testid="reaction-picker-toggle"]').trigger("click");
    const options = wrapper.findAll('[data-testid^="reaction-option-"]');
    expect(options).toHaveLength(8);
    await wrapper.find('[data-testid="reaction-option-eyes"]').trigger("click");
    expect(wrapper.emitted("toggle")).toEqual([["eyes"]]);
    expect(wrapper.find('[data-testid="reaction-picker"]').exists()).toBe(false);
  });
});
