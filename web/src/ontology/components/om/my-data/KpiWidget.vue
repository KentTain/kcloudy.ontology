<script lang="ts" setup>
import { ActivityIcon, BarChart3Icon } from "lucide-vue-next";
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";
import {
  ChartAxis,
  type ChartConfig,
  ChartContainer,
  ChartCrosshair,
  ChartLine,
  ChartTooltip,
  ChartTooltipContent,
  ChartXYContainer,
  componentToString,
} from "@/components/ui/chart";
import {
  type Kpi,
  type KpiChartPoint,
  type MyDataKpiResult,
  metadataClient,
} from "@/ontology/api/om";
import MyDataEmptyState from "./MyDataEmptyState.vue";
import MyDataWidgetHeader from "./MyDataWidgetHeader.vue";
import MyDataWidgetShell from "./MyDataWidgetShell.vue";
import {
  CHART_WIDGET_DAYS_DURATION,
  chartPalette,
  formatTime,
  getMillisForPastDays,
  normalizeKpiChartData,
  normalizeLatestKpi,
} from "./my-data-utils";

const router = useRouter();
const loading = ref(false);
const kpis = ref<Kpi[]>([]);
const kpiResults = ref<MyDataKpiResult[]>([]);
const updatedAt = ref<number>();

const chartData = computed(() => normalizeKpiChartData(kpiResults.value));
const series = computed(() =>
  kpiResults.value.map((item) => item.kpi.fullyQualifiedName ?? item.kpi.name)
);
const chartConfig = computed<ChartConfig>(() =>
  Object.fromEntries(
    kpiResults.value.map((item, index) => {
      const key = item.kpi.fullyQualifiedName ?? item.kpi.name;
      return [
        key,
        {
          color: chartPalette[index % chartPalette.length],
          label: item.kpi.displayName ?? item.kpi.name,
        },
      ];
    })
  )
);
const latest = computed(() =>
  kpiResults.value.map((item) => normalizeLatestKpi(item.kpi, item.latest)).slice(0, 4)
);

const chartLineColor = computed(() =>
  series.value.map((name) => chartConfig.value[name]?.color ?? chartPalette[0] ?? "#2563eb")
);
const chartYAccessors = computed(() =>
  series.value.map((name) => (point: KpiChartPoint) => Number(point[name] ?? 0))
);

function getChartX(point: KpiChartPoint): number {
  return point.day;
}

function getChartMaxValue(point: KpiChartPoint): number {
  return Math.max(...series.value.map((name) => Number(point[name] ?? 0)));
}

function getChartSeriesColor(_data: unknown, index: number): string {
  return chartLineColor.value[index] ?? chartPalette[0] ?? "#2563eb";
}

function formatChartDate(value: number | Date): string {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return date.toLocaleDateString("zh-CN", {
    day: "2-digit",
    month: "2-digit",
  });
}

function formatChartValue(value: number): string {
  return Number(value ?? 0).toLocaleString("zh-CN");
}

function formatTooltipValue(value: unknown, key: string): string {
  const numericValue = Number(value ?? 0);
  const kpi = kpiResults.value.find(
    (item) => (item.kpi.fullyQualifiedName ?? item.kpi.name) === key
  )?.kpi;

  return kpi?.metricType === "PERCENTAGE"
    ? `${numericValue.toFixed(1)}%`
    : numericValue.toLocaleString("zh-CN");
}

async function loadKpis() {
  loading.value = true;
  try {
    const response = await metadataClient.api.kpi.list({
      fields: "dataInsightChart,startDate,endDate,metricType",
      limit: 100,
    });
    kpis.value = response.data ?? [];

    const startTs = getMillisForPastDays(CHART_WIDGET_DAYS_DURATION);
    const endTs = Date.now();
    const settled = await Promise.allSettled(
      kpis.value.map(async (kpi) => {
        const fqn = kpi.fullyQualifiedName ?? kpi.name;
        const [results, latestResult] = await Promise.allSettled([
          metadataClient.api.kpi.getResult(fqn, { endTs, startTs }),
          metadataClient.api.kpi.getLatestResult(fqn),
        ]);

        return {
          kpi,
          latest: latestResult.status === "fulfilled" ? latestResult.value : undefined,
          results: results.status === "fulfilled" ? results.value.results : [],
        };
      })
    );

    kpiResults.value = settled.flatMap((item) => (item.status === "fulfilled" ? [item.value] : []));
    updatedAt.value = Date.now();
  } catch (error) {
    kpis.value = [];
    kpiResults.value = [];
    updatedAt.value = undefined;
    toast.error(error instanceof Error ? error.message : "治理目标加载失败");
  } finally {
    loading.value = false;
  }
}

onMounted(loadKpis);
</script>

<template>
  <MyDataWidgetShell :loading="loading">
    <template #header>
      <MyDataWidgetHeader title="治理目标" :icon="ActivityIcon" @title-click="router.push('/ontology/governance/metrics?tab=kpis')">
        <template #actions>
          <span class="shrink-0 text-xs text-muted-foreground" v-if="updatedAt"> 更新时间：{{ formatTime(updatedAt) }} </span>
        </template>
      </MyDataWidgetHeader>
    </template>

    <div class="p-4" v-if="chartData.length && series.length">
      <div class="h-58 bg-background p-2">
        <ChartContainer class="h-full min-h-0" cursor :config="chartConfig">
          <ChartXYContainer :data="chartData" :padding="{ bottom: 24, left: 8, right: 8, top: 8 }">
            <ChartAxis type="x" :grid-line="false" :tick-format="formatChartDate" :tick-text-fit-mode="'trim'" :x="getChartX" />
            <ChartAxis type="y" :tick-format="formatChartValue" :y="getChartMaxValue" />
            <ChartLine :color="getChartSeriesColor" :line-width="3" :x="getChartX" :y="chartYAccessors" />
            <ChartTooltip :horizontal-shift="8" />
            <ChartCrosshair
              :color="getChartSeriesColor"
              :hide-when-far-from-pointer="false"
              :template="componentToString(chartConfig, ChartTooltipContent, { labelFormatter: formatChartDate, valueFormatter: formatTooltipValue })"
              :x="getChartX"
              :y="chartYAccessors" />
          </ChartXYContainer>
        </ChartContainer>
      </div>

      <div class="mt-4 flex flex-wrap justify-center gap-2">
        <div class="inline-flex max-w-[180px] items-center gap-2 text-xs sm:max-w-[220px]" v-for="(item, index) in latest" :key="item.label">
          <span class="size-2 rounded-full" :style="{ backgroundColor: chartPalette[index % chartPalette.length] }"></span>
          <span class="min-w-0 truncate">{{ item.label }}</span>
          <span class="font-medium">{{ item.value }}</span>
        </div>
      </div>
    </div>

    <MyDataEmptyState
      action-label="设置治理目标"
      description="暂无治理目标或治理目标历史结果。"
      title="暂无治理目标"
      v-else
      :icon="BarChart3Icon"
      @action="router.push('/ontology/governance/metrics?tab=kpis')" />
  </MyDataWidgetShell>
</template>
