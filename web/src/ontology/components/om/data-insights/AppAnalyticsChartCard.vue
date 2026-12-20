<script lang="ts" setup>
import { computed } from "vue";
import { Skeleton } from "@/components/ui/skeleton";
import type { DataInsightAggregateRow } from "@/ontology/api/om";
import { formatNumber, toChartSeries } from "./data-insights-utils";
import InsightEmptyState from "./InsightEmptyState.vue";
import InsightLineChart from "./InsightLineChart.vue";

const props = defineProps<{
  description: string;
  error?: string;
  loading?: boolean;
  rows: DataInsightAggregateRow[];
  title: string;
  valueKey: "activeUsers" | "pageViews";
}>();

const series = computed(() =>
  toChartSeries(
    {
      results: props.rows.map((row) => ({
        count: Number(row[props.valueKey] ?? row.count ?? 0),
        day: Number(row.timestamp ?? row.day ?? 0),
        group: String(row.entityType ?? row.entityFqn ?? row.userName ?? "总量"),
        term: String(row.entityFqn ?? row.userName ?? row.entityType ?? "总量"),
      })),
    },
    props.title
  )
);
const total = computed(() =>
  props.rows.reduce((sum, row) => sum + Number(row[props.valueKey] ?? row.count ?? 0), 0)
);
</script>

<template>
  <section class="rounded-lg border bg-background p-4 shadow-xs">
    <div class="mb-4 flex items-start justify-between gap-4">
      <div>
        <h2 class="text-base font-semibold">{{ title }}</h2>
        <p class="mt-1 text-sm leading-6 text-muted-foreground">{{ description }}</p>
      </div>
      <div class="rounded-md bg-muted/40 px-3 py-2 text-right">
        <p class="text-xs text-muted-foreground">总计</p>
        <p class="text-lg font-semibold">{{ formatNumber(total) }}</p>
      </div>
    </div>
    <Skeleton class="h-72 w-full" v-if="loading" />
    <InsightEmptyState title="图表加载失败" v-else-if="error" :description="error" />
    <InsightLineChart v-else :series="series" />
  </section>
</template>
