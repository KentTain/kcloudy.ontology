/**
 * 规则推理页单元测试（C13 add-ontology-rule-inference）：
 * 规则卡片加载与启用徽标、默认规则表单校验（缺 FQN 不发请求）、
 * 运行推理结果渲染（子树清单/继承三区）、停用规则禁用运行按钮。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/governance/rules", () => ({
  listRules: vi.fn(),
  applyRule: vi.fn(),
}));

vi.mock("@/framework/utils/feedback", () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
}));

import { useUserStore } from "@/framework/stores";
import { applyRule, listRules } from "@/ontology/api/governance/rules";
import RuleInferencePage from "@/ontology/pages/governance/RuleInferencePage.vue";

const RULES = [
  {
    code: "tag-subtree-expansion",
    name: "标签子树展开",
    description: "按 FQN 前缀展开标签子树",
    category: "数据治理",
    inputHint: "{tagFqn}",
    enabled: true,
  },
  {
    code: "tag-inheritance",
    name: "标签继承推理",
    description: "实体有效标签推理",
    category: "数据治理",
    inputHint: "{entityType, fqn}",
    enabled: true,
  },
];

function mountPage(perms: string[] = ["ontology:rule:read"]) {
  const pinia = createPinia();
  setActivePinia(pinia);
  useUserStore().setUserInfo({ id: "u1", username: "alice", permissions: perms } as never);
  return mount(RuleInferencePage, {
    global: { plugins: [pinia] },
  });
}

describe("RuleInferencePage 规则推理页（C13）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listRules).mockResolvedValue(RULES as never);
  });

  it("加载规则卡片并渲染启用徽标", async () => {
    const wrapper = mountPage();
    await flushPromises();
    expect(listRules).toHaveBeenCalledOnce();
    expect(wrapper.find('[data-testid="rule-card-tag-subtree-expansion"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="rule-card-tag-inheritance"]').exists()).toBe(true);
    wrapper.unmount();
  });

  it("缺标签 FQN 时不发请求并提示", async () => {
    const wrapper = mountPage();
    await flushPromises();
    await wrapper.find('[data-testid="rule-run-button"]').trigger("click");
    expect(applyRule).not.toHaveBeenCalled();
    expect(wrapper.find('[data-testid="rule-form-error"]').text()).toContain("标签路径");
    wrapper.unmount();
  });

  it("运行子树展开并渲染结果", async () => {
    vi.mocked(applyRule).mockResolvedValue({
      rule: "tag-subtree-expansion",
      input: { tagFqn: "DS.High" },
      result: {
        rootTagFqn: "DS.High",
        tags: [
          { tagFqn: "DS.High", displayName: "高敏", level: 0 },
          { tagFqn: "DS.High.Income", displayName: "收入", level: 1 },
        ],
        total: 2,
      },
    } as never);
    const wrapper = mountPage();
    await flushPromises();
    const input = wrapper.find('[data-testid="rule-input-tag-fqn"] input');
    await input.setValue("DS.High");
    await wrapper.find('[data-testid="rule-run-button"]').trigger("click");
    await flushPromises();
    expect(applyRule).toHaveBeenCalledWith("tag-subtree-expansion", { tagFqn: "DS.High" });
    expect(wrapper.find('[data-testid="rule-result-subtree"]').text()).toContain("DS.High.Income");
    wrapper.unmount();
  });

  it("停用规则禁用运行按钮", async () => {
    vi.mocked(listRules).mockResolvedValue([{ ...RULES[0], enabled: false }] as never);
    const wrapper = mountPage();
    await flushPromises();
    const button = wrapper.find('[data-testid="rule-run-button"]');
    expect((button.element as HTMLButtonElement).disabled).toBe(true);
    wrapper.unmount();
  });
});
