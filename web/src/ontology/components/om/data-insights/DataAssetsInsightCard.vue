<script lang="ts" setup>
import { XIcon } from "lucide-vue-next";
import { computed, ref } from "vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import type { DataInsightCustomChartResult, SystemChartType } from "@/ontology/api/om";
import { formatNumber, formatPercent, summarizeSeries, toChartSeries } from "./data-insights-utils";
import InsightEmptyState from "./InsightEmptyState.vue";
import InsightLineChart from "./InsightLineChart.vue";

const props = defineProps<{
  description: string;
  error?: string;
  id: SystemChartType;
  loading?: boolean;
  result?: DataInsightCustomChartResult;
  summaryLoading?: boolean;
  summaryValue?: number;
  title: string;
  valueType: "number" | "percent";
}>();

const groupSearch = ref("");
const selectedGroup = ref("");

const allSeries = computed(() => toChartSeries(props.result, props.title));
const filteredGroups = computed(() =>
  allSeries.value.filter((series) =>
    series.name.toLowerCase().includes(groupSearch.value.trim().toLowerCase())
  )
);
const visibleSeries = computed(() =>
  selectedGroup.value
    ? allSeries.value.filter((series) => series.name === selectedGroup.value)
    : allSeries.value
);
const summary = computed(() => summarizeSeries(visibleSeries.value, props.valueType));
const displayValue = computed(() =>
  !selectedGroup.value && props.summaryValue !== undefined
    ? props.summaryValue
    : summary.value.latest
);
const valueSuffix = computed(() => (props.valueType === "percent" ? "%" : ""));
const currentValue = computed(() =>
  props.valueType === "percent"
    ? formatPercent(displayValue.value)
    : formatNumber(displayValue.value)
);
const currentValueLabel = computed(() => (selectedGroup.value ? "分组当前值" : "汇总当前值"));
const changeValue = computed(() => {
  if (summary.value.change === undefined) {
    return "--";
  }
  return props.valueType === "percent"
    ? `${summary.value.change > 0 ? "+" : ""}${summary.value.change.toFixed(2)}%`
    : `${summary.value.change > 0 ? "+" : ""}${formatNumber(summary.value.change)}`;
});
const changeValueClass = computed(() => {
  if (summary.value.change === undefined || summary.value.change === 0) {
    return "text-muted-foreground";
  }

  return summary.value.change > 0 ? "text-emerald-600" : "text-destructive";
});
</script>

<template>
  <section class="rounded-lg border bg-background p-4 shadow-xs" :id="id">
    <div class="grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px]" v-if="loading">
      <div class="space-y-4">
        <div class="space-y-2">
          <Skeleton class="h-5 w-36" />
          <Skeleton class="h-4 w-80 max-w-full" />
        </div>
        <Skeleton class="h-72 w-full" />
      </div>
      <div class="space-y-3">
        <Skeleton class="h-20 w-full" />
        <Skeleton class="h-9 w-full" />
        <Skeleton class="h-8 w-full" v-for="i in 5" :key="i" />
      </div>
    </div>

    <InsightEmptyState title="图表加载失败" v-else-if="error" :description="error" />

    <div class="grid min-h-80 gap-4 lg:grid-cols-[minmax(0,1fr)_280px]" v-else>
      <div class="flex min-h-0 flex-col gap-4">
        <div>
          <h2 class="text-base font-semibold">{{ title }}</h2>
          <p class="mt-1 text-sm leading-6 text-muted-foreground">{{ description }}</p>
        </div>
        <InsightLineChart :max-value="valueType === 'percent' ? 100 : undefined" :series="visibleSeries" :value-suffix="valueSuffix" />
      </div>

      <aside class="space-y-4 rounded-md border bg-muted/20 p-3">
        <div class="flex items-start justify-between gap-4 rounded-md bg-background px-2">
          <div class="min-w-0">
            <p class="text-sm font-medium text-foreground">{{ currentValueLabel }}</p>
            <Skeleton class="mt-3 h-9 w-28" v-if="summaryLoading && !selectedGroup" />
            <div class="mt-2 truncate text-xl font-semibold tracking-normal" v-else>{{ currentValue }}</div>
          </div>
          <div class="shrink-0 text-right">
            <div class="text-base font-medium tracking-normal" :class="changeValueClass">{{ changeValue }}</div>
            <p class="mt-2 text-sm text-muted-foreground">区间变化</p>
          </div>
        </div>

        <div>
          <div class="flex items-center gap-2">
            <Input class="h-8 min-w-0 flex-1" placeholder="搜索分组" v-model="groupSearch" />
            <Button aria-label="清除筛选" size="icon-sm" type="button" variant="outline" v-if="selectedGroup" @click="selectedGroup = ''">
              <XIcon class="size-4" />
            </Button>
          </div>
          <div class="mt-2 max-h-52 space-y-1 overflow-auto pr-1">
            <button
              class="flex w-full items-center justify-between gap-3 rounded-md px-2 py-1.5 text-left text-sm hover:bg-background"
              type="button"
              v-for="series in filteredGroups"
              :key="series.name"
              :class="selectedGroup === series.name ? 'bg-background text-primary' : 'text-muted-foreground'"
              @click="selectedGroup = selectedGroup === series.name ? '' : series.name">
              <span class="flex min-w-0 items-center gap-2">
                <span class="size-2 shrink-0 rounded-full" :style="{ backgroundColor: series.color }"></span>
                <span class="truncate">{{ series.name }}</span>
              </span>
              <span class="shrink-0 text-xs">
                {{ valueType === "percent" ? formatPercent(series.points.at(-1)?.value) : formatNumber(series.points.at(-1)?.value) }}
              </span>
            </button>
            <p class="px-2 py-4 text-center text-sm text-muted-foreground" v-if="!filteredGroups.length">无匹配分组</p>
          </div>
        </div>
      </aside>
    </div>
  </section>
</template>
