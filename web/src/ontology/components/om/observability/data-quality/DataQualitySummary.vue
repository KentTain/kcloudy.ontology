<script lang="ts" setup>
import {
  ActivityIcon,
  BadgeCheckIcon,
  BellIcon,
  CheckCircle2Icon,
  CircleHelpIcon,
  Clock3Icon,
  Code2Icon,
  FingerprintIcon,
  GitCompareArrowsIcon,
  ListChecksIcon,
  RefreshCwIcon,
  ShieldCheckIcon,
  TargetIcon,
  TimerResetIcon,
  TriangleAlertIcon,
} from "lucide-vue-next";
import { type Component, computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { StatCard, type StatCardAccent } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  type DataQualityDashboardFilters,
  type DataQualityDimension,
  type DataQualityReportRow,
  INITIAL_TEST_SUMMARY,
  metadataClient,
  type TestSummary,
} from "@/ontology/api/om";
import type { SearchFilterOption } from "@/ontology/components/om/search/search-filter.types";
import DashboardFilters from "./DataQualityDashboardFilters.vue";
import DataQualitySummaryPanel from "./DataQualitySummaryPanel.vue";
import {
  buildDashboardMustFilters,
  buildReportQuery,
  DEFAULT_DIMENSIONS,
  dateInputToEndTs,
  dateInputToStartTs,
  getDefaultDateRange,
  getReportCount,
  mergeSummary,
  normalizeStatus,
  toNumber,
  transformStatusRows,
} from "./data-quality-utils";

type DimensionRow = {
  aborted: number;
  dimension: string;
  failed: number;
  success: number;
  total: number;
};

type DimensionCardMeta = {
  accentClass: string;
  icon: Component;
  iconClass: string;
  label: string;
};

type TestCaseStatusKey = "Success" | "Aborted" | "Failed";
type IncidentMetricKey = "New" | "Resolved" | "response" | "resolution";

type TrendCardMeta<T extends string> = {
  barClass: string;
  description: string;
  emptyText: string;
  gradientClass: string;
  icon: Component;
  iconClass: string;
  key: T;
  label: string;
};

const props = withDefaults(
  defineProps<{
    fixedFilters?: Partial<DataQualityDashboardFilters>;
    fixedFilterLabel?: string;
    hiddenFilters?: string[];
    showFixedFilter?: boolean;
  }>(),
  {
    fixedFilterLabel: "",
    showFixedFilter: true,
  }
);

const emit = defineEmits<{
  switchTab: [tab: "test-cases", query?: Record<string, string>];
}>();

const DIMENSION_CARD_META: Record<DataQualityDimension, DimensionCardMeta> = {
  Accuracy: {
    accentClass: "bg-sky-500",
    icon: TargetIcon,
    iconClass: "bg-sky-50 text-sky-600",
    label: "准确性",
  },
  Completeness: {
    accentClass: "bg-violet-500",
    icon: ListChecksIcon,
    iconClass: "bg-violet-50 text-violet-600",
    label: "完整性",
  },
  Consistency: {
    accentClass: "bg-cyan-500",
    icon: GitCompareArrowsIcon,
    iconClass: "bg-cyan-50 text-cyan-600",
    label: "一致性",
  },
  Integrity: {
    accentClass: "bg-indigo-500",
    icon: ShieldCheckIcon,
    iconClass: "bg-indigo-50 text-indigo-600",
    label: "完整性",
  },
  NoDimension: {
    accentClass: "bg-slate-400",
    icon: CircleHelpIcon,
    iconClass: "bg-slate-100 text-slate-600",
    label: "无维度",
  },
  SQL: {
    accentClass: "bg-amber-500",
    icon: Code2Icon,
    iconClass: "bg-amber-50 text-amber-600",
    label: "SQL",
  },
  Uniqueness: {
    accentClass: "bg-emerald-500",
    icon: FingerprintIcon,
    iconClass: "bg-emerald-50 text-emerald-600",
    label: "唯一性",
  },
  Validity: {
    accentClass: "bg-rose-500",
    icon: BadgeCheckIcon,
    iconClass: "bg-rose-50 text-rose-600",
    label: "有效性",
  },
};
const DIMENSION_SKELETON_ROWS = DEFAULT_DIMENSIONS;
const TEST_CASE_STATUS_CARDS: Array<TrendCardMeta<TestCaseStatusKey>> = [
  {
    barClass: "bg-emerald-500/75",
    description: "最近一次成功通过的检查项趋势",
    emptyText: "暂无成功趋势数据",
    gradientClass:
      "border-emerald-200/70 bg-gradient-to-br from-emerald-50 via-background to-emerald-100/70 hover:border-emerald-300",
    icon: CheckCircle2Icon,
    iconClass: "bg-emerald-100 text-emerald-700",
    key: "Success",
    label: "成功",
  },
  {
    barClass: "bg-amber-500/75",
    description: "最近一次中止执行的检查项趋势",
    emptyText: "暂无中止趋势数据",
    gradientClass:
      "border-amber-200/70 bg-gradient-to-br from-amber-50 via-background to-amber-100/70 hover:border-amber-300",
    icon: TriangleAlertIcon,
    iconClass: "bg-amber-100 text-amber-700",
    key: "Aborted",
    label: "中止",
  },
  {
    barClass: "bg-red-500/75",
    description: "最近一次失败的检查项趋势",
    emptyText: "暂无失败趋势数据",
    gradientClass:
      "border-red-200/70 bg-gradient-to-br from-red-50 via-background to-red-100/70 hover:border-red-300",
    icon: ActivityIcon,
    iconClass: "bg-red-100 text-red-700",
    key: "Failed",
    label: "失败",
  },
];
const INCIDENT_METRIC_CARDS: Array<
  TrendCardMeta<IncidentMetricKey> & {
    clickable?: boolean;
    status?: "New" | "Resolved";
    valueType: "count" | "duration";
  }
> = [
  {
    barClass: "bg-sky-500/75",
    clickable: true,
    description: "当前打开的问题趋势",
    emptyText: "暂无打开问题数据",
    gradientClass:
      "border-sky-200/70 bg-gradient-to-br from-sky-50 via-background to-sky-100/70 hover:border-sky-300",
    icon: BellIcon,
    iconClass: "bg-sky-100 text-sky-700",
    key: "New",
    label: "打开问题",
    status: "New",
    valueType: "count",
  },
  {
    barClass: "bg-emerald-500/75",
    clickable: true,
    description: "已解决问题趋势",
    emptyText: "暂无已解决问题数据",
    gradientClass:
      "border-emerald-200/70 bg-gradient-to-br from-emerald-50 via-background to-emerald-100/70 hover:border-emerald-300",
    icon: CheckCircle2Icon,
    iconClass: "bg-emerald-100 text-emerald-700",
    key: "Resolved",
    label: "已解决问题",
    status: "Resolved",
    valueType: "count",
  },
  {
    barClass: "bg-violet-500/75",
    description: "问题首次响应平均时长",
    emptyText: "暂无响应时长数据",
    gradientClass:
      "border-violet-200/70 bg-gradient-to-br from-violet-50 via-background to-violet-100/70",
    icon: Clock3Icon,
    iconClass: "bg-violet-100 text-violet-700",
    key: "response",
    label: "响应时长",
    valueType: "duration",
  },
  {
    barClass: "bg-indigo-500/75",
    description: "问题解决平均时长",
    emptyText: "暂无解决时长数据",
    gradientClass:
      "border-indigo-200/70 bg-gradient-to-br from-indigo-50 via-background to-indigo-100/70",
    icon: TimerResetIcon,
    iconClass: "bg-indigo-100 text-indigo-700",
    key: "resolution",
    label: "解决时长",
    valueType: "duration",
  },
];

const router = useRouter();

/** 统一统计卡色板映射（StatCard 六色板） */
const STATUS_CARD_ACCENTS: Record<TestCaseStatusKey, StatCardAccent> = {
  Aborted: "orange",
  Failed: "pink",
  Success: "green",
};

const INCIDENT_CARD_ACCENTS: Record<IncidentMetricKey, StatCardAccent> = {
  New: "blue",
  Resolved: "green",
  resolution: "orange",
  response: "purple",
};

const DIMENSION_CARD_ACCENTS: Record<string, StatCardAccent | undefined> = {
  Accuracy: "blue",
  Completeness: "purple",
  Consistency: "teal",
  Integrity: "blue",
  SQL: "orange",
  Uniqueness: "green",
  Validity: "pink",
};

const defaultRange = getDefaultDateRange();
const startDate = ref(defaultRange.startDate);
const endDate = ref(defaultRange.endDate);
const selectedCertification = ref<SearchFilterOption[]>([]);
const selectedDataProducts = ref<SearchFilterOption[]>([]);
const selectedGlossaryTerms = ref<SearchFilterOption[]>([]);
const selectedOwner = ref<SearchFilterOption[]>([]);
const selectedTags = ref<SearchFilterOption[]>([]);
const selectedTier = ref<SearchFilterOption[]>([]);
const loading = ref(false);
const errorMessage = ref("");
const summary = ref<TestSummary>(INITIAL_TEST_SUMMARY);
const dimensionRows = ref<DimensionRow[]>([]);
const statusMetrics = ref<Record<string, number[]>>({
  Aborted: [],
  Failed: [],
  Success: [],
});
const incidentMetrics = ref<Record<string, number[]>>({
  New: [],
  Resolved: [],
  resolution: [],
  response: [],
});

function mergeFilterValues(...values: Array<string[] | undefined>) {
  return [...new Set(values.flatMap((items) => items ?? []))];
}

const filters = computed<DataQualityDashboardFilters>(() => ({
  ...props.fixedFilters,
  certification: mergeFilterValues(
    props.fixedFilters?.certification,
    selectedCertification.value.map((item) => item.key)
  ),
  dataProductFqns: mergeFilterValues(
    props.fixedFilters?.dataProductFqns,
    selectedDataProducts.value.map((item) => item.key)
  ),
  endTs: dateInputToEndTs(endDate.value),
  glossaryTerms: mergeFilterValues(
    props.fixedFilters?.glossaryTerms,
    selectedGlossaryTerms.value.map((item) => item.key)
  ),
  ownerFqn: selectedOwner.value[0]?.key ?? props.fixedFilters?.ownerFqn,
  startTs: dateInputToStartTs(startDate.value),
  tags: mergeFilterValues(
    props.fixedFilters?.tags,
    selectedTags.value.map((item) => item.key)
  ),
  tier: mergeFilterValues(
    props.fixedFilters?.tier,
    selectedTier.value.map((item) => item.key)
  ),
}));

watch(
  filters,
  () => {
    void refresh();
  },
  {
    deep: true,
  }
);

onMounted(() => {
  void refresh();
});

async function fetchReport(args: {
  aggregationQuery: string;
  index: string;
  must?: unknown[];
  mustNot?: unknown[];
}) {
  const response = await metadataClient.api.dataQuality.fetchDataQualityReport({
    aggregationQuery: args.aggregationQuery,
    index: args.index,
    q: buildReportQuery(args.must ?? [], args.mustNot),
  });
  return response.data ?? [];
}

async function refresh() {
  loading.value = true;
  errorMessage.value = "";
  try {
    const baseMust = buildDashboardMustFilters(filters.value);
    const [statusRows, unhealthyRows, coveredRows, entityRows, dimensionReport, noDimensionRows] =
      await Promise.all([
        fetchReport({
          aggregationQuery: "bucketName=status:aggType=terms:field=testCaseResult.testCaseStatus",
          index: "testCase",
          must: baseMust,
        }),
        fetchReport({
          aggregationQuery: "bucketName=entityWithTests:aggType=cardinality:field=originEntityFQN",
          index: "testCase",
          must: buildDashboardMustFilters(filters.value, { unhealthy: true }),
        }),
        fetchReport({
          aggregationQuery: "bucketName=entityWithTests:aggType=cardinality:field=originEntityFQN",
          index: "testCase",
          must: baseMust,
        }),
        fetchReport({
          aggregationQuery: "bucketName=count:aggType=cardinality:field=fullyQualifiedName",
          index: "table",
          must: buildDashboardMustFilters(filters.value, { isTableIndex: true }),
        }),
        fetchReport({
          aggregationQuery:
            "bucketName=dimension:aggType=terms:field=dataQualityDimension,bucketName=status:aggType=terms:field=testCaseResult.testCaseStatus",
          index: "testCase",
          must: baseMust,
        }),
        fetchReport({
          aggregationQuery: "bucketName=status:aggType=terms:field=testCaseResult.testCaseStatus",
          index: "testCase",
          must: baseMust,
          mustNot: [{ exists: { field: "dataQualityDimension" } }],
        }),
      ]);

    const statusSummary = transformStatusRows(statusRows);
    const unhealthy = getReportCount(unhealthyRows[0], "originEntityFQN");
    const covered = getReportCount(coveredRows[0], "originEntityFQN");
    const entityCount = Math.max(getReportCount(entityRows[0], "fullyQualifiedName"), covered);
    summary.value = mergeSummary({
      ...statusSummary,
      healthy: Math.max(covered - unhealthy, 0),
      totalDQEntities: covered,
      totalEntityCount: entityCount,
      unhealthy,
    });
    dimensionRows.value = createDimensionRows(dimensionReport, noDimensionRows);
    await refreshMetricCharts();
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "数据质控概要加载失败";
    toast.error(errorMessage.value);
  } finally {
    loading.value = false;
  }
}

function createDimensionRows(
  rows: DataQualityReportRow[],
  noDimensionRows: DataQualityReportRow[]
) {
  const map = new Map<string, DimensionRow>();
  for (const dimension of DEFAULT_DIMENSIONS) {
    map.set(dimension, {
      aborted: 0,
      dimension,
      failed: 0,
      success: 0,
      total: 0,
    });
  }

  for (const row of rows) {
    const dimension = String(row.dataQualityDimension ?? row.dimension ?? "NoDimension");
    const entry = map.get(dimension) ?? {
      aborted: 0,
      dimension,
      failed: 0,
      success: 0,
      total: 0,
    };
    const count = getReportCount(row);
    const status = normalizeStatus(
      String(row["testCaseResult.testCaseStatus"] ?? row.status ?? "")
    );
    if (status === "Success") entry.success += count;
    if (status === "Failed") entry.failed += count;
    if (status === "Aborted") entry.aborted += count;
    entry.total += count;
    map.set(dimension, entry);
  }

  const noDimension = map.get("NoDimension") ?? {
    aborted: 0,
    dimension: "NoDimension",
    failed: 0,
    success: 0,
    total: 0,
  };
  for (const row of noDimensionRows) {
    const count = getReportCount(row);
    const status = normalizeStatus(
      String(row["testCaseResult.testCaseStatus"] ?? row.status ?? "")
    );
    if (status === "Success") noDimension.success += count;
    if (status === "Failed") noDimension.failed += count;
    if (status === "Aborted") noDimension.aborted += count;
    noDimension.total += count;
  }
  map.set("NoDimension", noDimension);
  return [...map.values()];
}

function getDimensionMeta(dimension: string) {
  return DIMENSION_CARD_META[dimension as DataQualityDimension] ?? DIMENSION_CARD_META.NoDimension;
}

async function refreshMetricCharts() {
  const statusResult = await Promise.all(
    ["Success", "Aborted", "Failed"].map(async (status) => {
      const rows = await fetchReport({
        aggregationQuery:
          "bucketName=byDay:aggType=date_histogram:field=timestamp&calendar_interval=day,bucketName=newIncidents:aggType=cardinality:field=testCase.fullyQualifiedName",
        index: "testCaseResult",
        must: [
          { term: { testCaseStatus: status } },
          ...buildDashboardMustFilters(filters.value, { isResultIndex: true }),
        ],
      });
      return [
        status,
        rows.map((row) => getMetricCount(row, ["newIncidents", "testCase.fullyQualifiedName"])),
      ] as const;
    })
  );
  statusMetrics.value = Object.fromEntries(statusResult);

  const incidentResult = await Promise.all(
    [
      ["New", "New"],
      ["Resolved", "Resolved"],
    ].map(async ([key, status]) => {
      const rows = await fetchReport({
        aggregationQuery:
          "bucketName=byDay:aggType=date_histogram:field=timestamp&calendar_interval=day,bucketName=newIncidents:aggType=cardinality:field=stateId",
        index: "testCaseResolutionStatus",
        must: [
          { term: { testCaseResolutionStatusType: status } },
          ...buildDashboardMustFilters(filters.value, { isResultIndex: true }),
        ],
      });
      return [key, rows.map((row) => getMetricCount(row, ["newIncidents", "stateId"]))] as const;
    })
  );

  const timeMetricResult = await Promise.all(
    [
      ["response", "timeToResponse"],
      ["resolution", "timeToResolution"],
    ].map(async ([key, type]) => {
      const rows = await fetchReport({
        aggregationQuery:
          "bucketName=byDay:aggType=date_histogram:field=timestamp&calendar_interval=day,bucketName=metrics:aggType=nested:path=metrics,bucketName=byName:aggType=terms:field=metrics.name.keyword,bucketName=avgValue:aggType=avg:field=metrics.value",
        index: "testCaseResolutionStatus",
        must: [
          {
            nested: {
              path: "metrics",
              query: {
                bool: {
                  must: [{ match: { "metrics.name.keyword": type } }],
                },
              },
            },
          },
          ...buildDashboardMustFilters(filters.value, { isResultIndex: true }),
        ],
      });
      return [
        key,
        rows
          .filter((row) => row["metrics.value"] !== null)
          .map((row) => getMetricCount(row, ["metrics.value", "avgValue"])),
      ] as const;
    })
  );
  incidentMetrics.value = {
    ...incidentMetrics.value,
    ...Object.fromEntries(incidentResult),
    ...Object.fromEntries(timeMetricResult),
  };
}

function resetFilters() {
  const range = getDefaultDateRange();
  selectedCertification.value = [];
  selectedDataProducts.value = [];
  selectedGlossaryTerms.value = [];
  selectedOwner.value = [];
  selectedTags.value = [];
  selectedTier.value = [];
  startDate.value = range.startDate;
  endDate.value = range.endDate;
}

function maxValue(values: number[]) {
  return Math.max(...values, 1);
}

function getMetricCount(row: DataQualityReportRow, keys: string[]) {
  for (const key of keys) {
    if (row[key] !== undefined && row[key] !== null) {
      return toNumber(row[key]);
    }
  }
  return getReportCount(row);
}

function hasTrendData(values?: number[]) {
  return Boolean(values?.some((value) => toNumber(value) > 0));
}

function latestMetricValue(values?: number[]) {
  return toNumber(values?.at(-1));
}

function averageMetricValue(values?: number[]) {
  const safeValues = values ?? [];
  const total = safeValues.reduce((sum, value) => sum + toNumber(value), 0);
  return total > 0 && safeValues.length > 0 ? total / safeValues.length : 0;
}

function metricBarHeight(value: number, values?: number[]) {
  return `${Math.max((toNumber(value) / maxValue(values ?? [0])) * 100, 10)}%`;
}

function formatDuration(milliseconds: number) {
  const value = toNumber(milliseconds);
  if (value <= 0) {
    return "--";
  }
  const seconds = Math.round(value / 1000);
  if (seconds < 60) {
    return `${seconds} 秒`;
  }
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) {
    return `${minutes} 分钟`;
  }
  const hours = Math.round(minutes / 60);
  if (hours < 24) {
    return `${hours} 小时`;
  }
  const days = Math.round(hours / 24);
  return `${days} 天`;
}

function incidentMetricValue(metric: (typeof INCIDENT_METRIC_CARDS)[number]) {
  const values = incidentMetrics.value[metric.key] ?? [];
  return metric.valueType === "duration"
    ? formatDuration(averageMetricValue(values))
    : latestMetricValue(values).toLocaleString();
}

function goToIncident(status: string) {
  void router.push({
    path: "/ontology/observability/incident-manager",
    query: {
      dateField: "timestamp",
      endTs: String(filters.value.endTs),
      startTs: String(filters.value.startTs),
      testCaseResolutionStatusType: status,
    },
  });
}

void [
  Badge,
  Button,
  DIMENSION_SKELETON_ROWS,
  DashboardFilters,
  DataQualitySummaryPanel,
  Skeleton,
  TEST_CASE_STATUS_CARDS,
  emit,
  endDate,
  errorMessage,
  getDimensionMeta,
  goToIncident,
  hasTrendData,
  incidentMetricValue,
  incidentMetrics,
  loading,
  metricBarHeight,
  resetFilters,
  refresh,
  selectedCertification,
  selectedDataProducts,
  selectedGlossaryTerms,
  selectedOwner,
  selectedTags,
  selectedTier,
  startDate,
  statusMetrics,
  summary,
  props.fixedFilterLabel,
];
</script>

<template>
  <div class="grid min-w-0 gap-4">
    <DashboardFilters
      v-model:certification="selectedCertification"
      v-model:data-products="selectedDataProducts"
      v-model:start-date="startDate"
      v-model:end-date="endDate"
      v-model:glossary-terms="selectedGlossaryTerms"
      v-model:owner="selectedOwner"
      v-model:tags="selectedTags"
      v-model:tier="selectedTier"
      :hidden-filters="hiddenFilters"
      @reset="resetFilters" />

    <div class="flex min-w-0 items-center gap-2" v-if="showFixedFilter && fixedFilterLabel">
      <span class="text-xs text-muted-foreground">固定范围</span>
      <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" variant="outline">
        <span class="truncate">{{ fixedFilterLabel }}</span>
      </Badge>
    </div>

    <div class="flex flex-wrap items-center gap-3 rounded-md border border-destructive/35 bg-destructive/5 p-4" role="alert" v-if="errorMessage">
      <TriangleAlertIcon class="size-5 shrink-0 text-destructive" />
      <div class="min-w-0 flex-1">
        <p class="text-sm font-medium">数据质控概要加载失败</p>
        <p class="wrap-break-word text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
      <Button size="sm" type="button" variant="outline" :disabled="loading" @click="refresh">
        <RefreshCwIcon class="size-4" :class="{ 'animate-spin': loading }" />
        重试
      </Button>
    </div>

    <section class="grid gap-3">
      <div class="flex items-center justify-between gap-3">
        <div class="grid gap-1">
          <h2 class="text-base font-semibold">数据健康</h2>
          <p class="text-sm text-muted-foreground">跟踪数据资产的覆盖率、质量和测试结果，以监控整体数据健康状况并识别改进领域。</p>
        </div>
        <span class="text-xs text-muted-foreground" v-if="loading">加载中...</span>
      </div>
      <DataQualitySummaryPanel variant="dashboard" :loading="loading" :summary="summary" />
    </section>

    <section class="bg-background">
      <div class="flex items-center justify-between gap-3">
        <div class="grid gap-1">
          <h2 class="text-base font-semibold">Data Dimensions</h2>
          <p class="text-sm text-muted-foreground">深入了解关键数据质量维度——如准确性、一致性和完整性——以评估数据的完整性和可靠性。</p>
        </div>
      </div>
      <div class="mt-4 grid min-w-0 gap-4 sm:grid-cols-2 lg:grid-cols-4" v-if="loading">
        <div class="relative min-w-0 overflow-hidden rounded-md border bg-muted/20 p-3" v-for="dimension in DIMENSION_SKELETON_ROWS" :key="dimension">
          <div class="flex min-w-0 items-center gap-2 pt-1">
            <Skeleton class="size-9 shrink-0 rounded-md" />
            <div class="min-w-0 flex-1">
              <Skeleton class="h-4 w-20 max-w-full" />
              <Skeleton class="mt-2 h-3 w-28 max-w-full" />
            </div>
            <div class="grid justify-items-end">
              <Skeleton class="h-6 w-10 rounded-md" />
            </div>
          </div>
          <div class="mt-4 grid grid-cols-3 gap-3">
            <Skeleton class="h-9 rounded-md bg-emerald-100/80" />
            <Skeleton class="h-9 rounded-md bg-red-100/80" />
            <Skeleton class="h-9 rounded-md bg-amber-100/80" />
          </div>
        </div>
      </div>
      <div class="mt-4 grid min-w-0 gap-4 sm:grid-cols-2 lg:grid-cols-4" v-else>
        <StatCard
          as="button"
          type="button"
          class="text-left"
          v-for="row in dimensionRows"
          :key="row.dimension"
          :label="getDimensionMeta(row.dimension).label"
          :value="row.total"
          :description="row.dimension === 'NoDimension' ? 'No Dimension' : row.dimension"
          :icon="getDimensionMeta(row.dimension).icon"
          :accent="DIMENSION_CARD_ACCENTS[row.dimension]"
          @click="emit('switchTab', 'test-cases', { dataQualityDimension: row.dimension })">
          <template #footer>
            <div class="mt-4 grid grid-cols-3 gap-4">
              <div class="rounded-md border-emerald-150 bg-emerald-50 px-2 py-2 text-center text-emerald-700">
                <div class="text-base font-semibold leading-none">{{ row.success }}</div>
              </div>
              <div class="rounded-md border-red-150 bg-red-50 px-2 py-2 text-center text-red-700">
                <div class="text-base font-semibold leading-none">{{ row.failed }}</div>
              </div>
              <div class="rounded-md border-amber-150 bg-amber-50 px-2 py-2 text-center text-amber-700">
                <div class="text-base font-semibold leading-none">{{ row.aborted }}</div>
              </div>
            </div>
          </template>
        </StatCard>
      </div>
    </section>

    <section class="grid gap-3">
      <div class="grid gap-1">
        <h2 class="text-base font-semibold">检查项状态</h2>
        <p class="text-sm text-muted-foreground">按最近聚合结果查看成功、中止和失败检查项的变化趋势。</p>
      </div>
      <div class="grid min-w-0 gap-4 md:grid-cols-3">
        <StatCard
          as="button"
          type="button"
          class="text-left"
          v-for="status in TEST_CASE_STATUS_CARDS"
          :key="status.key"
          :label="status.label"
          :value="latestMetricValue(statusMetrics[status.key]).toLocaleString()"
          :description="status.description"
          :icon="status.icon"
          :accent="STATUS_CARD_ACCENTS[status.key]"
          @click="emit('switchTab', 'test-cases', { testCaseStatus: status.key })">
          <template #footer>
            <div class="mt-4 flex h-16 items-end gap-1" v-if="hasTrendData(statusMetrics[status.key])">
              <span
                class="w-full rounded-t transition-all"
                v-for="(value, index) in statusMetrics[status.key]"
                :key="index"
                :class="status.barClass"
                :style="{ height: metricBarHeight(value, statusMetrics[status.key]) }" />
            </div>
            <div class="mt-4 grid h-16 place-items-center rounded-md border border-dashed bg-background/55 px-3 text-xs text-muted-foreground" v-else>
              {{ status.emptyText }}
            </div>
          </template>
        </StatCard>
      </div>
    </section>

    <section class="grid gap-3">
      <div class="grid gap-1">
        <h2 class="text-base font-semibold">问题指标</h2>
        <p class="text-sm text-muted-foreground">跟踪打开问题、已解决问题以及问题响应和解决时长。</p>
      </div>
      <div class="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <StatCard
          class="text-left"
          :as="metric.clickable ? 'button' : 'div'"
          v-for="metric in INCIDENT_METRIC_CARDS"
          :key="metric.key"
          :label="metric.label"
          :value="incidentMetricValue(metric)"
          :description="metric.description"
          :icon="metric.icon"
          :accent="INCIDENT_CARD_ACCENTS[metric.key]"
          v-bind="metric.clickable ? { type: 'button' } : {}"
          @click="metric.clickable && metric.status ? goToIncident(metric.status) : undefined">
          <template #footer>
            <div class="mt-4 flex h-14 items-end gap-1" v-if="hasTrendData(incidentMetrics[metric.key])">
              <span
                class="w-full rounded-t transition-all"
                v-for="(value, index) in incidentMetrics[metric.key]"
                :key="index"
                :class="metric.barClass"
                :style="{ height: metricBarHeight(value, incidentMetrics[metric.key]) }" />
            </div>
            <div class="mt-4 grid h-14 place-items-center rounded-md border border-dashed bg-background/55 px-3 text-xs text-muted-foreground" v-else>
              {{ metric.emptyText }}
            </div>
          </template>
        </StatCard>
      </div>
    </section>
  </div>
</template>
