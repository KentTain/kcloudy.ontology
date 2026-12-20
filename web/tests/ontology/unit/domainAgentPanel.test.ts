/**
 * DomainAgentPanel 单元测试（E4.1 ontology 嵌入形态）
 *
 * 浮钮开关 + AgentChatPanel 入参钉住（source="ontology" 域隔离 +
 * profile="ontology-expert" 领域智能体预选）。
 */

import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DomainAgentPanel from "@/ontology/components/agent/DomainAgentPanel.vue";

vi.mock("@/components/chat", () => ({
  AgentChatPanel: {
    name: "AgentChatPanel",
    // floatingSessionList 须 Boolean 类型声明：裸属性写法（floating-session-list）
    // 依赖 Boolean cast 才得 true，数组式无类型声明只会收到空串
    props: {
      source: String,
      profile: String,
      title: String,
      placeholder: String,
      floatingSessionList: Boolean,
    },
    template:
      '<div data-testid="stub-agent-panel">{{ source }}|{{ profile }}|{{ floatingSessionList }}</div>',
  },
}));

vi.mock("@/components/chat/api", () => ({
  agentChatApi: { list: vi.fn(), messages: vi.fn(), interrupt: vi.fn() },
}));

vi.mock("@/framework/utils/feedback", () => ({
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  getErrorMessage: (_e: unknown, fallback: string) => fallback,
}));

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  );
});

describe("DomainAgentPanel 浮层开关", () => {
  it("默认收起：仅渲染浮钮，面板缺席", () => {
    const wrapper = mount(DomainAgentPanel);
    expect(wrapper.find('[data-testid="ontology-agent-fab"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="ontology-agent-panel"]').exists()).toBe(false);
  });

  it("点击浮钮展开：面板出现并钉住 source/profile/悬浮球入参；关闭钮收起", async () => {
    const wrapper = mount(DomainAgentPanel);
    await wrapper.find('[data-testid="ontology-agent-fab"]').trigger("click");
    const panel = wrapper.find('[data-testid="ontology-agent-panel"]');
    expect(panel.exists()).toBe(true);
    const stub = panel.find('[data-testid="stub-agent-panel"]');
    expect(stub.text()).toBe("ontology|ontology-expert|true");
    expect(wrapper.find('[data-testid="ontology-agent-fab"]').exists()).toBe(false);

    await wrapper.find('[data-testid="ontology-agent-close"]').trigger("click");
    expect(wrapper.find('[data-testid="ontology-agent-panel"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="ontology-agent-fab"]').exists()).toBe(true);
  });
});
