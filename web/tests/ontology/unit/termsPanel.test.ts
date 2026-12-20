/**
 * 资产术语面板单元测试（C14 任务 6.2）
 *
 * 四场景：接受调 upsert 通道（Manual/Confirmed + refreshed）/
 * 忽略会话级隐藏 / 无写权限只读 / 接口失败与 vectorReady=false 降级。
 * 已绑术语区按 glossary 命名空间首段判定（与分类体系不相交）。
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/catalog/rdf-search", () => ({
  termSuggestions: vi.fn(),
}));
vi.mock("@/ontology/api/governance/glossary", () => ({
  listGlossaries: vi.fn(),
}));
vi.mock("@/ontology/api/shared/entityEngine", () => ({
  upsertEntity: vi.fn(),
}));

import { termSuggestions } from "@/ontology/api/catalog/rdf-search";
import { listGlossaries } from "@/ontology/api/governance/glossary";
import { upsertEntity } from "@/ontology/api/shared/entityEngine";
import TermsPanel from "@/ontology/components/detail/TermsPanel.vue";

const ENTITY = {
  id: "t1",
  name: "orders",
  fullyQualifiedName: "pg.sales.orders",
  description: "订单表",
  tags: [
    { tagFQN: "gls.客户", labelType: "Manual" },
    { tagFQN: "PII.Sensitive", labelType: "Derived" },
  ],
};

const SUGGESTION = {
  id: "term-9",
  name: "交易",
  fullyQualifiedName: "gls.交易",
  displayName: "交易",
  description: "交易相关术语",
  score: 0.85,
  reasons: ["语义相似", "同域"],
};

function mountPanel(props: Record<string, unknown> = {}) {
  return mount(TermsPanel, {
    props: {
      entityType: "table",
      entityId: "t1",
      collection: "tables",
      entity: ENTITY as never,
      canEdit: true,
      ...props,
    },
  });
}

describe("TermsPanel 资产术语面板", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listGlossaries).mockResolvedValue([
      { id: "g1", name: "gls", fullyQualifiedName: "gls" },
    ] as never);
  });

  it("已绑术语按 glossary 首段过滤，推荐区渲染理由与相似度", async () => {
    vi.mocked(termSuggestions).mockResolvedValue({
      data: [SUGGESTION],
      total: 1,
      vectorReady: true,
    } as never);
    const wrapper = mountPanel();
    await flushPromises();

    // PII 分类标签不算术语通道
    expect(wrapper.text()).toContain("gls.客户");
    expect(wrapper.text()).not.toContain("PII.Sensitive");
    expect(wrapper.text()).toContain("语义相似");
    expect(wrapper.text()).toContain("0.85");
    expect(wrapper.find('[data-testid="terms-suggestion-gls.交易"]').exists()).toBe(true);
  });

  it("接受调 upsert 通道：Manual/Confirmed 合并既有 tags 并触发刷新", async () => {
    vi.mocked(termSuggestions).mockResolvedValue({
      data: [SUGGESTION],
      total: 1,
      vectorReady: true,
    } as never);
    vi.mocked(upsertEntity).mockResolvedValue(ENTITY as never);
    const wrapper = mountPanel();
    await flushPromises();

    await wrapper.find('[data-testid="terms-accept-gls.交易"]').trigger("click");
    await flushPromises();

    expect(upsertEntity).toHaveBeenCalledWith("tables", {
      name: "orders",
      fullyQualifiedName: "pg.sales.orders",
      description: "订单表",
      tags: [
        { tagFQN: "gls.客户", labelType: "Manual" },
        { tagFQN: "PII.Sensitive", labelType: "Derived" },
        { tagFQN: "gls.交易", labelType: "Manual", state: "Confirmed" },
      ],
    });
    // 通道刷新事件（父组件 loadEntity 责任）
    expect(wrapper.emitted("refreshed")).toHaveLength(1);
  });

  it("解绑走 upsert 移除对应 tagFQN", async () => {
    vi.mocked(termSuggestions).mockResolvedValue({ data: [], total: 0 } as never);
    vi.mocked(upsertEntity).mockResolvedValue(ENTITY as never);
    const wrapper = mountPanel();
    await flushPromises();

    await wrapper.find('[data-testid="terms-unbind-gls.客户"]').trigger("click");
    await flushPromises();

    expect(upsertEntity).toHaveBeenCalledWith("tables", {
      name: "orders",
      fullyQualifiedName: "pg.sales.orders",
      description: "订单表",
      tags: [{ tagFQN: "PII.Sensitive", labelType: "Derived" }],
    });
  });

  it("忽略为会话级隐藏：仅被忽略项消失，其余保留且不调写通道", async () => {
    const other = { ...SUGGESTION, id: "term-8", fullyQualifiedName: "gls.订单" };
    vi.mocked(termSuggestions).mockResolvedValue({
      data: [SUGGESTION, other],
      total: 2,
      vectorReady: true,
    } as never);
    const wrapper = mountPanel();
    await flushPromises();

    await wrapper.find('[data-testid="terms-ignore-gls.交易"]').trigger("click");
    expect(wrapper.find('[data-testid="terms-suggestion-gls.交易"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="terms-suggestion-gls.订单"]').exists()).toBe(true);
    expect(upsertEntity).not.toHaveBeenCalled();
    // 非全部忽略时空态不出现
    expect(wrapper.find('[data-testid="terms-empty"]').exists()).toBe(false);
  });

  it("无写权限只读：不渲染接受/忽略/解绑入口", async () => {
    vi.mocked(termSuggestions).mockResolvedValue({
      data: [SUGGESTION],
      total: 1,
      vectorReady: true,
    } as never);
    const wrapper = mountPanel({ canEdit: false });
    await flushPromises();

    expect(wrapper.find('[data-testid="terms-accept-gls.交易"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="terms-ignore-gls.交易"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="terms-unbind-gls.客户"]').exists()).toBe(false);
    // 推荐内容仍可见
    expect(wrapper.text()).toContain("gls.交易");
  });

  it("接口失败降级：推荐区展示失败态不抛错", async () => {
    vi.mocked(termSuggestions).mockRejectedValue(new Error("500"));
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="terms-degraded"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("推荐加载失败");
  });

  it("vectorReady=false 降级为「暂无推荐（向量未就绪）」", async () => {
    vi.mocked(termSuggestions).mockResolvedValue({
      data: [],
      total: 0,
      vectorReady: false,
    } as never);
    const wrapper = mountPanel();
    await flushPromises();

    expect(wrapper.find('[data-testid="terms-degraded"]').exists()).toBe(true);
    expect(wrapper.text()).toContain("向量未就绪");
  });
});
