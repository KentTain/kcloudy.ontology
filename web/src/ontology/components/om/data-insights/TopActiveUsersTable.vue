<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, useDataTable } from "@/components";
import {
  type DataInsightAggregateRow,
  DataInsightChartType,
  DataReportIndex,
  metadataClient,
  type SuccessExtra,
} from "@/ontology/api/om";
import type { InsightFilters } from "@/ontology/composables/use-data-insights";
import { formatDate, formatDuration, formatNumber } from "./data-insights-utils";

const props = defineProps<{
  filters: InsightFilters;
  refreshKey: number;
  timeRange: { end: number; start: number };
}>();

const columns: ColumnDef<DataInsightAggregateRow>[] = [
  {
    accessorKey: "userName",
    cell: ({ row }) => row.original.userName ?? "--",
    header: "User",
    size: 180,
  },
  {
    cell: ({ row }) => row.original.team ?? "--",
    header: "Team",
    id: "team",
    size: 150,
  },
  {
    cell: ({ row }) => formatDate(row.original.lastSession),
    header: "Most Recent Session",
    id: "lastSession",
    size: 160,
  },
  {
    cell: ({ row }) => formatNumber(Number(row.original.sessions ?? row.original.count ?? 0)),
    header: "Total Sessions",
    id: "sessions",
    size: 130,
  },
  {
    cell: ({ row }) => formatDuration(Number(row.original.avgSessionDuration ?? 0)),
    header: "Average Session",
    id: "avgSessionDuration",
    size: 150,
  },
];

const tableState = useDataTable<DataInsightAggregateRow>({
  columns,
  enabled: () => false,
  remoteFetchFn: fetchRows,
});

async function fetchRows({
  page,
  page_size,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<DataInsightAggregateRow[]>> {
  try {
    const response = await metadataClient.api.dataInsights.getAggregateChartData({
      dataInsightChartName: DataInsightChartType.MostActiveUsers,
      dataReportIndex: DataReportIndex.WebAnalyticUserActivityReportDataIndex,
      endTs: props.timeRange.end,
      from: (page - 1) * page_size,
      size: page_size,
      startTs: props.timeRange.start,
      team: props.filters.teams,
      tier: props.filters.tiers,
    });
    const rows = response.data ?? response.results ?? [];
    return {
      data: rows,
      page,
      page_size,
      total: rows.length < page_size ? (page - 1) * page_size + rows.length : page * page_size + 1,
    };
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "Top Active Users 加载失败");
    throw error;
  }
}

watch(
  () => [
    props.timeRange.start,
    props.timeRange.end,
    props.filters.teams,
    props.filters.tiers,
    props.refreshKey,
  ],
  () => tableState.refresh(true),
  { deep: true, immediate: true }
);
</script>

<template>
  <section class="flex min-h-[420px] flex-col rounded-lg border bg-background p-4 shadow-xs">
    <div class="mb-4">
      <h2 class="text-base font-semibold">最活跃用户</h2>
      <p class="mt-1 text-sm text-muted-foreground">显示平台上最活跃的用户(基于页面浏览量)</p>
    </div>
    <DataTable fixed-layout :data-table="tableState" />
  </section>
</template>
