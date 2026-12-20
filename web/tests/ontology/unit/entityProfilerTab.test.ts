/**
 * 画像 tab 单元测试（C10 余项 B4，组 5）
 * 列画像卡片按列去重 + 图表子组件数据透传 / 日期范围窗口请求参数 / 「最新」快捷清空 /
 * 配置弹窗接线（打开回填 + saved 事件走 putProfilerConfig）
 * unovis 在 jsdom 挂不稳：mock @unovis/vue 底层组件（VueFlow 先例），真实图表子组件参与渲染
 */

import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/ontology/api/shared/entityDataPlane", () => ({
  PROFILER_CONFIG_SECTION: {
    table: "tableProfilerConfig",
    databaseSchema: "databaseSchemaProfilerConfig",
  },
  getProfilerConfig: vi.fn(async () => null),
  putProfilerConfig: vi.fn(async () => ({ enabled: true })),
  deleteProfilerConfig: vi.fn(),
  getLatestTableProfile: vi.fn(async () => null),
  listColumnProfiles: vi.fn(async () => []),
}));

vi.mock("@unovis/vue", () => ({
  VisXYContainer: {
    name: "VisXYContainer",
    props: ["data", "height", "margin"],
    template: "<div />",
  },
  VisAxis: { name: "VisAxis", props: ["type", "numTicks"], template: "<div />" },
  VisGroupedBar: { name: "VisGroupedBar", props: ["x", "y", "barPadding"], template: "<div />" },
}));

vi.mock("@/ontology/components/detail/ProfilerConfigDialog.vue", () => ({
  default: {
    name: "ProfilerConfigDialog",
    props: ["open", "config", "columns"],
    emits: ["update:open", "saved"],
    template: '<div v-if="open" data-testid="profiler-config-dialog-stub" />',
  },
}));

import DateInput from "@/components/common/form/date-input/DateInput.vue";
import {
  getProfilerConfig,
  listColumnProfiles,
  putProfilerConfig,
} from "@/ontology/api/shared/entityDataPlane";
import EntityProfilerTab from "@/ontology/components/detail/EntityProfilerTab.vue";

const tableFixture = {
  id: "e1",
  name: "orders",
  fullyQualifiedName: "pg.prod.orders",
  serviceType: "Postgres",
  payload: { columns: [{ name: "amount" }, { name: "status" }] },
};

function mountTab(props: Record<string, unknown> = {}) {
  return mount(EntityProfilerTab, {
    props: { collection: "tables", entityType: "table", entity: tableFixture, ...props } as never,
  });
}

describe("EntityProfilerTab 画像可视化（C10 余项 B4，组 5）", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listColumnProfiles).mockResolvedValue([]);
  });

  it("列画像按列去重出卡片，图表子组件收到含 histogram/valueCounts 的最新条目", async () => {
    vi.mocked(listColumnProfiles).mockResolvedValue([
      {
        columnName: "amount",
        profiledAt: "2026-09-28T10:00:00Z",
        nullCount: 3,
        distinctCount: 4,
        min: 0,
        max: 100,
        histogram: { min: 0, max: 100, intervals: [[0, 10]], frequencies: [4] },
        valueCounts: [{ value: "50", count: 3 }],
      },
      { columnName: "amount", profiledAt: "2026-09-27T10:00:00Z", nullCount: 9 },
      { columnName: "status", profiledAt: "2026-09-28T10:00:00Z", nullCount: 0, distinctCount: 2 },
    ]);
    const wrapper = mountTab();
    await flushPromises();
    // 懒加载图表 chunk 落定后再刷渲染（动态 import 需真实落定，flushPromises 不够）
    await vi.dynamicImportSettled();
    await flushPromises();

    expect(wrapper.find('[data-testid="column-chart-amount"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="column-chart-status"]').exists()).toBe(true);
    // 直方图/频次区块随 metrics 存在性渲染
    expect(
      wrapper.find('[data-testid="column-chart-amount"] [data-testid="column-histogram"]').exists()
    ).toBe(true);
    expect(
      wrapper
        .find('[data-testid="column-chart-amount"] [data-testid="column-value-counts"]')
        .exists()
    ).toBe(true);
    expect(
      wrapper.find('[data-testid="column-chart-status"] [data-testid="column-histogram"]').exists()
    ).toBe(false);
    // 基础指标徽标不含 histogram/valueCounts 键
    const badges = wrapper.findAll('[data-testid="column-metric-badge"]');
    expect(badges.map((badge) => badge.text())).toEqual(
      expect.arrayContaining(["nullCount=3", "distinctCount=4"])
    );
    expect(badges.some((badge) => badge.text().startsWith("histogram"))).toBe(false);
    wrapper.unmount();
  });

  it("日期范围选择以 epoch 毫秒窗口请求列画像（startTs/endTs）", async () => {
    const wrapper = mountTab();
    await flushPromises();
    vi.mocked(listColumnProfiles).mockClear();

    const dates = wrapper.findAllComponents(DateInput);
    expect(dates).toHaveLength(2);
    dates[0].vm.$emit("update:modelValue", "2026-09-01");
    await flushPromises();
    dates[1].vm.$emit("update:modelValue", "2026-09-28");
    await flushPromises();

    expect(listColumnProfiles).toHaveBeenLastCalledWith("pg.prod.orders", 20, {
      startTs: new Date("2026-09-01T00:00:00").getTime(),
      endTs: new Date("2026-09-28T23:59:59.999").getTime(),
    });
    wrapper.unmount();
  });

  it("「最新」快捷清空日期范围后回到无窗口请求", async () => {
    const wrapper = mountTab();
    await flushPromises();
    const dates = wrapper.findAllComponents(DateInput);
    dates[0].vm.$emit("update:modelValue", "2026-09-01");
    await flushPromises();
    vi.mocked(listColumnProfiles).mockClear();

    await wrapper.find('[data-testid="profiler-range-latest"]').trigger("click");
    await flushPromises();

    expect(listColumnProfiles).toHaveBeenLastCalledWith("pg.prod.orders", 20, undefined);
    expect(wrapper.findAllComponents(DateInput)[0].props("modelValue")).toBeUndefined();
    wrapper.unmount();
  });

  it("编辑配置打开结构化弹窗（回填 config 与列清单），saved 事件走 putProfilerConfig 并收起", async () => {
    vi.mocked(getProfilerConfig).mockResolvedValue({ enabled: false, profileSample: 75 } as never);
    const wrapper = mountTab();
    await flushPromises();

    expect(wrapper.findComponent({ name: "ProfilerConfigDialog" }).props("open")).toBe(false);
    await wrapper.find('[data-testid="edit-profiler-config"]').trigger("click");
    const dialog = wrapper.findComponent({ name: "ProfilerConfigDialog" });
    expect(dialog.props("open")).toBe(true);
    expect(dialog.props("config")).toEqual({ enabled: false, profileSample: 75 });
    expect(dialog.props("columns")).toEqual(["amount", "status"]);

    dialog.vm.$emit("saved", { enabled: true, excludeColumns: ["amount"], includeColumns: [] });
    await flushPromises();
    expect(putProfilerConfig).toHaveBeenCalledWith("tables", "e1", "tableProfilerConfig", {
      enabled: true,
      excludeColumns: ["amount"],
      includeColumns: [],
    });
    expect(wrapper.findComponent({ name: "ProfilerConfigDialog" }).props("open")).toBe(false);
    wrapper.unmount();
  });
});
