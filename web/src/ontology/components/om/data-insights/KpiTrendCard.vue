<script lang="ts" setup>
import { PlusIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { type Kpi, type KpiResult, KpiTargetType, metadataClient } from "@/ontology/api/om";
import type { InsightDateRange } from "@/ontology/composables/use-data-insights";
import { endOfDateInput, startOfDateInput } from "@/ontology/composables/use-data-insights";
import {
  type ChartSeries,
  formatNumber,
  formatPercent,
  getKpiFqn,
  getKpiProgress,
  getKpiResultValue,
  insightColors,
  kpiDisplayName,
} from "./data-insights-utils";
import InsightEmptyState from "./InsightEmptyState.vue";
import InsightLineChart from "./InsightLineChart.vue";

const props = defineProps<{
  dateRange: InsightDateRange;
  kpis: Kpi[];
  refreshKey: number;
}>();

const emit = defineEmits<{
  add: [];
  refresh: [];
}>();

const loading = ref(false);
const error = ref("");
const latestResults = ref<Record<string, KpiResult | undefined>>({});
const series = ref<ChartSeries[]>([]);

const hasKpis = computed(() => props.kpis.length > 0);

function formatKpiValue(kpi: Kpi, value?: number) {
  return kpi.metricType === KpiTargetType.Percentage ? formatPercent(value) : formatNumber(value);
}

async function loadResults() {
  if (!hasKpis.value) {
    series.value = [];
    latestResults.value = {};
    return;
  }

  loading.value = true;
  error.value = "";

  const startTs = startOfDateInput(props.dateRange.start);
  const endTs = endOfDateInput(props.dateRange.end);

  try {
    const resultEntries = await Promise.all(
      props.kpis.map(async (kpi, index) => {
        const fqn = getKpiFqn(kpi);
        const [history, latest] = await Promise.allSettled([
          metadataClient.api.kpi.getResult(fqn, { endTs, startTs }),
          metadataClient.api.kpi.getLatestResult(fqn),
        ]);

        const points = history.status === "fulfilled" ? (history.value.results ?? []) : [];
        return {
          kpi,
          latest: latest.status === "fulfilled" ? latest.value : undefined,
          series: {
            color: insightColors[index % insightColors.length],
            name: kpiDisplayName(kpi),
            points: points
              .map((point) => ({
                label: new Date(point.day).toLocaleDateString("zh-CN"),
                ts: point.day,
                value: Number(point.count ?? 0),
              }))
              .sort((a, b) => a.ts - b.ts),
          },
        };
      })
    );

    series.value = resultEntries.map((entry) => entry.series);
    latestResults.value = Object.fromEntries(
      resultEntries.map((entry) => [entry.kpi.id, entry.latest])
    );
  } catch (loadError) {
    error.value = loadError instanceof Error ? loadError.message : "治理目标趋势加载失败";
  } finally {
    loading.value = false;
  }
}

watch(
  () => [props.kpis, props.dateRange.start, props.dateRange.end, props.refreshKey],
  loadResults,
  { deep: true, immediate: true }
);
</script>

<template>
  <section class="rounded-lg border bg-background p-4 shadow-xs">
    <div class="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div>
        <h2 class="text-base font-semibold">治理目标</h2>
        <p class="mt-1 text-sm text-muted-foreground">确定最能反映数据资产健康状况的治理目标。</p>
      </div>
      <div class="flex items-center gap-2">
        <Button size="sm" type="button" @click="emit('add')">
          <PlusIcon class="size-4" />
          新增治理目标
        </Button>
      </div>
    </div>

    <div class="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]" v-if="loading">
      <Skeleton class="h-72 w-full" />
      <div class="space-y-3">
        <Skeleton class="h-20 w-full" v-for="i in 3" :key="i" />
      </div>
    </div>

    <InsightEmptyState description="当前还没有治理目标，新增治理目标后可查看趋势和目标完成情况。" title="暂无治理目标" v-else-if="!hasKpis" />

    <InsightEmptyState title="治理目标趋势加载失败" v-else-if="error" :description="error" />

    <div class="grid min-h-80 gap-4 lg:grid-cols-[minmax(0,1fr)_320px]" v-else>
      <InsightLineChart :series="series" :value-suffix="props.kpis.some((item) => item.metricType === KpiTargetType.Percentage) ? '%' : ''" />
      <div class="space-y-3">
        <article class="rounded-md border bg-muted/20 p-3" v-for="kpi in kpis" :key="kpi.id">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <h3 class="truncate text-sm font-medium">{{ kpiDisplayName(kpi) }}</h3>
              <!-- <p class="mt-1 text-xs text-muted-foreground">
                目标 {{ formatKpiValue(kpi, kpi.targetValue) }}
              </p> -->
            </div>
            <span class="rounded-md bg-background px-2 py-1 text-xs text-muted-foreground">
              目标
              {{ formatKpiValue(kpi, kpi.targetValue) }}
              <!-- {{ kpi.metricType === KpiTargetType.Percentage ? "百分比" : "数值" }} -->
              <!-- {{ kpi.metricType === KpiTargetType.Percentage ? "百分比" : "数值" }} -->
              <!-- {{ kpi.metricType === KpiTargetType.Percentage ? "百分比" : "数值" }} -->
              <!-- {{ kpi.metricType === KpiTargetType.Percentage ? "百分比" : "数值" }} -->
            </span>
          </div>
          <Progress class="mt-2" :model-value="getKpiProgress(kpi, latestResults[kpi.id])" />
          <div class="mt-2 flex justify-between text-xs text-muted-foreground">
            <span>当前 {{ formatKpiValue(kpi, getKpiResultValue(latestResults[kpi.id])) }}</span>
            <span>{{ getKpiProgress(kpi, latestResults[kpi.id]).toFixed(0) }}%</span>
          </div>
        </article>
      </div>
    </div>
  </section>
</template>
