import {
  DataInsightChart,
  type DataInsightChartPoint,
  type DataInsightCustomChartResult,
  type DataInsightTab,
  type Kpi,
  type KpiChartType,
  type KpiPatchOperation,
  type KpiResult,
  type KpiResultPoint,
  KpiTargetType,
  SystemChartType,
} from "@/ontology/api/om";

export interface ChartSeries {
  color?: string;
  name: string;
  points: Array<{
    label: string;
    ts: number;
    value: number;
  }>;
}

export const insightMenuItems: Array<{
  description: string;
  label: string;
  path: string;
  value: DataInsightTab;
}> = [
  {
    description: "数据资产规模、描述、Owner 和 Tier 覆盖率",
    label: "数据资产",
    path: "/ontology/data-insights/data-assets",
    value: "data-assets",
  },
  {
    description: "平台访问、页面浏览和活跃用户",
    label: "应用分析",
    path: "/ontology/data-insights/app-analytics",
    value: "app-analytics",
  },
];

export const insightColors = [
  "#416BB3",
  "#66B5AD",
  "#E7B85D",
  "#8D6AF1",
  "#D87F7F",
  "#699994",
  "#6A86EB",
  "#AD4F82",
];

export function formatNumber(value?: number) {
  if (value === undefined || Number.isNaN(value)) {
    return "--";
  }

  return new Intl.NumberFormat("zh-CN").format(value);
}

export function formatPercent(value?: number) {
  if (value === undefined || Number.isNaN(value)) {
    return "--";
  }

  return `${value.toFixed(2)}%`;
}

export function formatDate(value?: number | string) {
  if (!value) {
    return "--";
  }

  const date = typeof value === "number" ? new Date(value) : new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "--";
  }

  return date.toLocaleDateString("zh-CN");
}

export function formatDuration(seconds?: number) {
  if (!seconds && seconds !== 0) {
    return "--";
  }

  const total = Math.max(0, Math.round(seconds));
  const minutes = Math.floor(total / 60);
  const remainingSeconds = total % 60;
  if (minutes === 0) {
    return `${remainingSeconds} 秒`;
  }

  return `${minutes} 分 ${remainingSeconds} 秒`;
}

export function decodeFqn(value?: string) {
  if (!value) {
    return "--";
  }

  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

export function scrollIntoNearestContainer(element: HTMLElement) {
  let container = element.parentElement;

  while (container) {
    const style = window.getComputedStyle(container);
    const canScroll =
      /(auto|scroll)/.test(style.overflowY) && container.scrollHeight > container.clientHeight;

    if (canScroll) {
      const elementRect = element.getBoundingClientRect();
      const containerRect = container.getBoundingClientRect();
      container.scrollTo({
        behavior: "smooth",
        top: container.scrollTop + elementRect.top - containerRect.top,
      });
      return;
    }

    container = container.parentElement;
  }

  element.scrollIntoView({
    behavior: "smooth",
    block: "start",
  });
}

export function latestPoint(points: DataInsightChartPoint[] = []) {
  return [...points].sort((a, b) => (b.day ?? 0) - (a.day ?? 0))[0];
}

export function getPointValue(point?: DataInsightChartPoint | KpiResultPoint) {
  return Number(point?.count ?? 0);
}

export function toChartSeries(
  result?: DataInsightCustomChartResult,
  fallbackName = "总量"
): ChartSeries[] {
  const groups = new Map<string, DataInsightChartPoint[]>();

  for (const point of result?.results ?? []) {
    const name = point.group || point.term || point.metric || fallbackName;
    groups.set(name, [...(groups.get(name) ?? []), point]);
  }

  return [...groups.entries()].map(([name, points], index) => ({
    color: insightColors[index % insightColors.length],
    name,
    points: points
      .map((point) => ({
        label: formatDate(point.day),
        ts: point.day,
        value: getPointValue(point),
      }))
      .sort((a, b) => a.ts - b.ts),
  }));
}

export function summarizeSeries(series: ChartSeries[], valueType: "number" | "percent" = "number") {
  const pointsByTime = new Map<number, number[]>();

  for (const point of series.flatMap((item) => item.points)) {
    pointsByTime.set(point.ts, [...(pointsByTime.get(point.ts) ?? []), point.value]);
  }

  const summarizedPoints = [...pointsByTime.entries()]
    .map(([ts, values]) => {
      const value =
        valueType === "percent"
          ? values.reduce((total, item) => total + item, 0) / values.length
          : values.reduce((total, item) => total + item, 0);

      return {
        ts,
        value,
      };
    })
    .sort((a, b) => a.ts - b.ts);

  const first = summarizedPoints[0];
  const latest = summarizedPoints.at(-1);
  const change = latest && first ? Number((latest.value - first.value).toFixed(2)) : undefined;

  return {
    change,
    latest: latest?.value,
  };
}

export function kpiDisplayName(kpi: Kpi) {
  return kpi.displayName || kpi.name || kpi.fullyQualifiedName || "未命名治理目标";
}

export function getDataInsightChartForKpi(
  chartType: KpiChartType,
  metricType: KpiTargetType
): DataInsightChart | undefined {
  if (chartType === "description") {
    return metricType === KpiTargetType.Percentage
      ? DataInsightChart.PercentageOfDataAssetWithDescriptionKpi
      : DataInsightChart.NumberOfDataAssetWithDescriptionKpi;
  }
  if (chartType === "owner") {
    return metricType === KpiTargetType.Percentage
      ? DataInsightChart.PercentageOfDataAssetWithOwnerKpi
      : DataInsightChart.NumberOfDataAssetWithOwnerKpi;
  }
  // 总量族目标（totalAssets/glossaryTerms）评估按快照 metric 键直读，
  // 不绑系统图表（dataInsightChart 可选）
  return undefined;
}

export function getKpiChartType(kpi?: Kpi): KpiChartType {
  const chart = kpi?.dataInsightChart?.fullyQualifiedName ?? "";
  if (chart.includes("owner")) {
    return "owner";
  }
  if (chart.includes("description")) {
    return "description";
  }
  // 无 chart 绑定（总量族/手建 KPI）：按快照维度键回显
  const metric = kpi?.metric;
  if (metric === "totalAssets" || metric === "glossaryTerms") {
    return metric;
  }
  return "description";
}

/** 图表类型语义标签（弹窗下拉与徽章共用） */
export const CHART_TYPE_LABELS: Record<KpiChartType, string> = {
  description: "描述覆盖率目标",
  owner: "Owner 覆盖率目标",
  totalAssets: "资产总量目标",
  glossaryTerms: "术语总量目标",
};

/** 总量族目标 → 快照统计维度键（评估任务按此读快照值） */
const CHART_TYPE_METRIC: Partial<Record<KpiChartType, string>> = {
  totalAssets: "totalAssets",
  glossaryTerms: "glossaryTerms",
};

export function getKpiMetricKey(chartType: KpiChartType): string | undefined {
  return CHART_TYPE_METRIC[chartType];
}

export function getAvailableKpiChartTypes(kpis: Kpi[]) {
  const added = kpis.map((kpi) => kpi.dataInsightChart?.fullyQualifiedName ?? "");

  return (["description", "owner", "totalAssets", "glossaryTerms"] as KpiChartType[]).filter(
    (type) => added.every((chart) => !chart.includes(type))
  );
}

export function toKebabCase(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export function createKpiPatch(original: Kpi, next: Partial<Kpi>) {
  const patch: KpiPatchOperation[] = [];

  (["displayName", "description", "targetValue", "startDate", "endDate"] as const)
    .filter((key) => next[key] !== undefined && next[key] !== original[key])
    .forEach((key) => {
      patch.push({
        op: original[key] === undefined ? "add" : "replace",
        path: `/${key}`,
        value: next[key],
      });
    });

  return patch;
}

export function getKpiProgress(kpi: Kpi, latest?: KpiResult) {
  const current = getKpiResultValue(latest);
  const target = Number(kpi.targetValue ?? latest?.targetValue ?? 0);

  if (target <= 0) {
    return 0;
  }

  return Math.min(100, Math.max(0, (current / target) * 100));
}

export function getKpiResultValue(result?: KpiResult): number {
  const targetValue = result?.targetResult?.[0]?.value;
  return Number(targetValue ?? result?.value ?? result?.count ?? 0);
}

export function getKpiFqn(kpi: Kpi) {
  return kpi.fullyQualifiedName || kpi.name;
}

export const dataAssetsChartConfigs = [
  {
    description: "展示平台内各类数据资产数量随时间变化。",
    id: SystemChartType.TotalDataAssets,
    summaryType: SystemChartType.TotalDataAssetsSummaryCard,
    title: "数据资产总量趋势",
    valueType: "number",
  },
  {
    description: "统计已填写描述的数据资产比例。",
    id: SystemChartType.PercentageOfDataAssetWithDescription,
    summaryType: SystemChartType.DataAssetsWithDescriptionSummaryCard,
    title: "数据资产描述覆盖率",
    valueType: "percent",
  },
  {
    description: "统计已配置 Owner 的数据资产比例。",
    id: SystemChartType.PercentageOfDataAssetWithOwner,
    summaryType: SystemChartType.DataAssetsWithOwnerSummaryCard,
    title: "数据资产 Owner 覆盖率",
    valueType: "percent",
  },
  {
    description: "统计已填写描述的服务比例。",
    id: SystemChartType.PercentageOfServiceWithDescription,
    title: "服务描述覆盖率",
    valueType: "percent",
  },
  {
    description: "统计已配置 Owner 的服务比例。",
    id: SystemChartType.PercentageOfServiceWithOwner,
    title: "服务 Owner 覆盖率",
    valueType: "percent",
  },
  {
    description: "按 Tier 分组展示数据资产分布。",
    id: SystemChartType.TotalDataAssetsByTier,
    summaryType: SystemChartType.TotalDataAssetsWithTierSummaryCard,
    title: "Tier 分布",
    valueType: "number",
  },
] as const;
