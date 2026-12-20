/**
 * appliedTo 族前端面板单测（批A1-A4 前端三出口）：
 * MetricAssetsTab——挂载拉资产列表（方向/影响健康度标注）、canEdit 写门禁、
 * 摘除刷新、挂接弹窗批量提交（多行 FQN → ref 组装）；
 * MetricObservabilityTab——健康带/评分/状态计数/维度/未决事件/逐资产明细渲染，
 * Unknown 无评分不渲染评分块；
 * AssetMetricsBlock——byAsset 反查渲染 + 指标详情链接；
 * METRIC_DETAIL_TABS / TABLE_DETAIL_TABS 注册断言（资产/健康度/指标 tab 挂载）。
 */
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Metric, MetricAssetItem } from "@/ontology/api/om";

const mocks = vi.hoisted(() => ({
  addMetricAssets: vi.fn(),
  getMetricObservability: vi.fn(),
  listMetricAssets: vi.fn(),
  listMetricsByAsset: vi.fn(),
  removeMetricAssets: vi.fn(),
}));

vi.mock("@/ontology/api/om", () => ({
  metadataClient: {
    api: {
      metrics: mocks,
    },
  },
}));

vi.mock("vue-sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() } }));

// UniversalSelect stub（同 SemanticMappingPanel 先例：两键同 stub 覆盖统一入口消费）
vi.mock("@/components/common/form/universal-select/UniversalSelect.vue", async () => {
  const { defineComponent: define } = await import("vue");
  const UniversalSelectStub = define({
    name: "UniversalSelect",
    props: {
      modelValue: { type: null, default: null },
      options: { type: Array, default: () => [] },
      multiple: { type: Boolean, default: false },
      disabled: { type: Boolean, default: false },
      loading: { type: Boolean, default: false },
      clearable: { type: Boolean, default: false },
      emptyText: { type: String, default: "" },
      placeholder: { type: String, default: "" },
      labelKey: { type: String, default: "label" },
      valueKey: { type: String, default: "value" },
    },
    emits: ["update:modelValue", "search", "loadMore"],
    template: '<div data-testid="universal-select-stub" />',
  });
  return { default: UniversalSelectStub, UniversalSelect: UniversalSelectStub };
});

import { toast } from "vue-sonner";

import AssetMetricsBlock from "@/ontology/components/om/governance/metrics/AssetMetricsBlock.vue";
import MetricAssetsTab from "@/ontology/components/om/governance/metrics/metric-details/MetricAssetsTab.vue";
import MetricObservabilityTab from "@/ontology/components/om/governance/metrics/metric-details/MetricObservabilityTab.vue";
import { METRIC_DETAIL_TABS } from "@/ontology/components/om/governance/metrics/metric-details/metric-detail-types";
import { TABLE_DETAIL_TABS } from "@/ontology/components/om/settings/services/database-service/database-table-details/database-table-detail-types";

const METRIC = {
  deleted: false,
  displayName: "GMV 指标",
  fullyQualifiedName: "svc.metrics.gmv",
  id: "m1",
  name: "gmv",
} as Metric;

const ORDER_ASSET = {
  displayName: "订单表",
  fullyQualifiedName: "svc.db.public.orders",
  id: "a1",
  name: "orders",
  type: "table",
};

const ASSET_ITEM: MetricAssetItem = {
  affectsHealth: true,
  asset: ORDER_ASSET,
  direction: "upstream",
};

function mountAssetsTab(canEdit = true) {
  return mount(MetricAssetsTab, {
    attachTo: document.body,
    props: {
      canEdit,
      metric: METRIC,
    },
  });
}

describe("MetricAssetsTab（指标资产面板）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.listMetricAssets.mockResolvedValue({ assets: [ASSET_ITEM], paging: { total: 1 } });
    mocks.addMetricAssets.mockResolvedValue({ failed: [], success: [] });
    mocks.removeMetricAssets.mockResolvedValue({ failed: [], success: [] });
  });

  it("挂载拉取资产列表并渲染方向/影响健康度标注", async () => {
    const wrapper = mountAssetsTab();
    await flushPromises();

    expect(mocks.listMetricAssets).toHaveBeenCalledWith("m1", {
      direction: undefined,
      limit: 20,
      offset: 0,
      q: undefined,
    });
    expect(wrapper.get('[data-testid="metric-assets-table"]').text()).toContain("订单表");
    expect(wrapper.text()).toContain("上游");
    expect(wrapper.text()).toContain("影响健康度");
    expect(wrapper.get('[data-testid="metric-asset-total"]').text()).toContain("共 1 项资产");
    wrapper.unmount();
  });

  it("canEdit=false 隐藏挂接/摘除写操作", async () => {
    const wrapper = mountAssetsTab(false);
    await flushPromises();

    expect(wrapper.find('[data-testid="metric-asset-add"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="metric-asset-remove-a1"]').exists()).toBe(false);
    wrapper.unmount();
  });

  it("摘除资产调用 remove 并刷新列表", async () => {
    const wrapper = mountAssetsTab();
    await flushPromises();

    await wrapper.get('[data-testid="metric-asset-remove-a1"]').trigger("click");
    await flushPromises();

    expect(mocks.removeMetricAssets).toHaveBeenCalledWith("svc.metrics.gmv", [ORDER_ASSET]);
    expect(mocks.listMetricAssets).toHaveBeenCalledTimes(2);
    wrapper.unmount();
  });

  it("挂接弹窗批量提交：多行 FQN 组装 refs 调 add", async () => {
    mocks.addMetricAssets.mockResolvedValue({
      failed: [],
      success: [
        { fullyQualifiedName: "svc.db.orders", id: "", name: "svc.db.orders", type: "table" },
        { fullyQualifiedName: "svc.db.customers", id: "", name: "svc.db.customers", type: "table" },
      ],
    });
    const wrapper = mountAssetsTab();
    await flushPromises();

    await wrapper.get('[data-testid="metric-asset-add"]').trigger("click");
    await flushPromises();
    // reka Dialog 经 Portal 挂 body，wrapper.find 不可见
    const textarea = document.body.querySelector("textarea");
    expect(textarea).toBeTruthy();
    textarea!.value = "svc.db.orders\nsvc.db.customers\n\n";
    textarea!.dispatchEvent(new Event("input"));
    await flushPromises();
    const confirm = document.body.querySelector(
      '[data-testid="metric-asset-add-confirm"]'
    ) as HTMLElement | null;
    expect(confirm).toBeTruthy();
    confirm!.click();
    await flushPromises();

    expect(mocks.addMetricAssets).toHaveBeenCalledWith("svc.metrics.gmv", [
      { fullyQualifiedName: "svc.db.orders", id: "", name: "svc.db.orders", type: "table" },
      { fullyQualifiedName: "svc.db.customers", id: "", name: "svc.db.customers", type: "table" },
    ]);
    expect(toast.success).toHaveBeenCalledWith("已挂接 2 项资产");
    wrapper.unmount();
  });
});

describe("MetricObservabilityTab（指标健康度面板）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.getMetricObservability.mockResolvedValue({});
  });

  it("渲染健康带/评分/状态计数/维度/未决事件/逐资产明细", async () => {
    mocks.getMetricObservability.mockResolvedValue({
      assets: [
        {
          aborted: 0,
          asset: ORDER_ASSET,
          failed: 1,
          health: "Degraded",
          passed: 2,
          redacted: false,
          score: 66.7,
          total: 3,
        },
      ],
      dimensions: [{ aborted: 0, dimension: "Accuracy", failed: 0, passed: 2, score: 90 }],
      health: "AtRisk",
      incidents: [
        {
          asset: { fullyQualifiedName: "svc.db.public.orders", id: "a1", name: "orders" },
          id: "inc1",
          severity: "Severity2",
          status: "Failed",
          testCase: { fullyQualifiedName: "svc.tables.orders.email" },
          timestamp: 1,
        },
      ],
      metric: { fullyQualifiedName: "svc.metrics.gmv", id: "m1", name: "gmv" },
      reasonCode: "AtRisk",
      score: 88.5,
      statusCounts: { aborted: 0, failed: 1, missing: 1, passed: 3, queued: 2 },
    });
    const wrapper = mount(MetricObservabilityTab, {
      props: { metric: METRIC },
    });
    await flushPromises();

    expect(mocks.getMetricObservability).toHaveBeenCalledWith("m1");
    expect(wrapper.get('[data-testid="metric-health-band"]').text()).toContain("存在风险");
    expect(wrapper.get('[data-testid="metric-health-score"]').text()).toBe("88.5");
    expect(wrapper.get('[data-testid="metric-health-status-counts"]').text()).toContain("3");
    expect(wrapper.get('[data-testid="metric-health-incidents"]').text()).toContain(
      "svc.tables.orders.email"
    );
    expect(wrapper.get('[data-testid="metric-health-assets"]').text()).toContain("已降级");
    wrapper.unmount();
  });

  it("Unknown 无评分不渲染评分块", async () => {
    mocks.getMetricObservability.mockResolvedValue({
      health: "Unknown",
      reasonCode: "NoLinkedAssets",
    });
    const wrapper = mount(MetricObservabilityTab, {
      props: { metric: METRIC },
    });
    await flushPromises();

    expect(wrapper.get('[data-testid="metric-health-band"]').text()).toContain("暂无评估数据");
    expect(wrapper.find('[data-testid="metric-health-score"]').exists()).toBe(false);
    wrapper.unmount();
  });
});

describe("AssetMetricsBlock（资产侧指标反查）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.listMetricsByAsset.mockResolvedValue({ data: [] });
  });

  it("byAsset 反查渲染指标清单并链接指标详情页", async () => {
    mocks.listMetricsByAsset.mockResolvedValue({
      data: [
        {
          displayName: "GMV 指标",
          fullyQualifiedName: "svc.metrics.gmv",
          id: "m1",
          name: "gmv",
          type: "metric",
        },
      ],
    });
    const wrapper = mount(AssetMetricsBlock, {
      props: { assetRef: "svc.db.public.orders", collection: "table" },
    });
    await flushPromises();

    expect(mocks.listMetricsByAsset).toHaveBeenCalledWith("table", "svc.db.public.orders");
    expect(wrapper.get('[data-testid="asset-metrics-table"]').text()).toContain("GMV 指标");
    expect(wrapper.get("a").attributes("href")).toBe(
      "/ontology/governance/metrics/svc.metrics.gmv"
    );
    wrapper.unmount();
  });

  it("反查为空显示空态", async () => {
    const wrapper = mount(AssetMetricsBlock, {
      props: { assetRef: "svc.db.public.orders", collection: "table" },
    });
    await flushPromises();

    expect(wrapper.text()).toContain("暂无挂接该资产的治理指标");
    wrapper.unmount();
  });
});

describe("appliedTo tab 注册", () => {
  it("指标详情页注册资产/健康度 tab", () => {
    const values = METRIC_DETAIL_TABS.map((tab) => tab.value);
    expect(values).toContain("assets");
    expect(values).toContain("observability");
  });

  it("表详情页注册指标 tab", () => {
    const values = TABLE_DETAIL_TABS.map((tab) => tab.value);
    expect(values).toContain("metrics");
  });
});
