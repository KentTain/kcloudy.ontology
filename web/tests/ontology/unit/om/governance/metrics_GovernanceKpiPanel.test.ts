/**
 * 业务指标·治理目标 Tab 面板（T3 自洞察域迁入）单元测试：
 * 挂载即拉取 KPI 并向 KpiListView 传参、open-add-kpi 打开新增弹窗、
 * 弹窗 saved/request-kpis 事件回连刷新。
 */
import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h, nextTick } from "vue";

import GovernanceKpiPanel from "@/ontology/components/om/governance/metrics/GovernanceKpiPanel.vue";
import { useDataInsights } from "@/ontology/composables/use-data-insights";

vi.mock("@/ontology/composables/use-data-insights", () => ({
  useDataInsights: vi.fn(),
}));

const MOCK_KPIS = [
  {
    name: "description_coverage",
    displayName: "描述覆盖率",
    fullyQualifiedName: "kpi.description_coverage",
  },
  { name: "owner_coverage", displayName: "Owner 覆盖率", fullyQualifiedName: "kpi.owner_coverage" },
];
const MOCK_DATE_RANGE = { start: "2026-01-01", end: "2026-03-31" };
const loadKpis = vi.fn();
const refreshAll = vi.fn();

let kpiListProps: Record<string, unknown> = {};
let dialogProps: Record<string, unknown> = {};
let dialogEmit: ((event: any, ...args: any[]) => void) | undefined;

vi.mock("@/ontology/components/om/data-insights/KpiListView.vue", () => ({
  default: defineComponent({
    props: {
      dateRange: { default: undefined },
      kpis: { default: undefined },
      openAddKpi: { type: Function, default: undefined },
      refreshAll: { type: Function, default: undefined },
      refreshKey: { default: undefined },
    },
    setup(props) {
      kpiListProps = props;
      return () => h("div", { "data-testid": "kpi-list-view" });
    },
  }),
}));

vi.mock("@/ontology/components/om/data-insights/AddKpiDialog.vue", () => ({
  default: defineComponent({
    props: {
      open: { type: Boolean, default: false },
      kpis: { default: undefined },
    },
    emits: ["update:open", "request-kpis", "saved"],
    setup(props, { emit }) {
      dialogProps = props;
      dialogEmit = emit;
      return () => h("div", { "data-testid": "add-kpi-dialog" });
    },
  }),
}));

function mountPanel() {
  return mount(GovernanceKpiPanel);
}

describe("GovernanceKpiPanel 治理目标面板", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    kpiListProps = {};
    dialogProps = {};
    dialogEmit = undefined;
    vi.mocked(useDataInsights).mockReturnValue({
      filters: { dateRange: MOCK_DATE_RANGE },
      kpis: MOCK_KPIS,
      loadKpis,
      refreshAll,
      refreshKey: 3,
    } as never);
  });

  it("挂载即拉取 KPI 并向 KpiListView 传参", () => {
    mountPanel();

    expect(loadKpis).toHaveBeenCalled();
    expect(kpiListProps.kpis).toBe(MOCK_KPIS);
    expect(kpiListProps.dateRange).toBe(MOCK_DATE_RANGE);
    expect(kpiListProps.refreshKey).toBe(3);
    expect(kpiListProps.refreshAll).toBe(refreshAll);
  });

  it("open-add-kpi 回调打开新增弹窗", async () => {
    mountPanel();
    expect(dialogProps.open).toBe(false);

    (kpiListProps.openAddKpi as () => void)();
    await nextTick();

    expect(dialogProps.open).toBe(true);
    expect(dialogProps.kpis).toBe(MOCK_KPIS);
  });

  it("弹窗 saved 事件触发 refreshAll", () => {
    mountPanel();

    dialogEmit?.("saved");
    expect(refreshAll).toHaveBeenCalled();
  });

  it("弹窗 request-kpis 事件触发 loadKpis", () => {
    mountPanel();
    loadKpis.mockClear();

    dialogEmit?.("request-kpis");
    expect(loadKpis).toHaveBeenCalled();
  });
});
