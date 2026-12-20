<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { h, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import {
  type DataInsightAggregateRow,
  DataInsightChartType,
  DataReportIndex,
  metadataClient,
  type SuccessExtra,
} from "@/ontology/api/om";
import { getAssetDetailRoute, normalizeAssetRecord } from "@/ontology/components/om/asset-manager";
import type { InsightFilters } from "@/ontology/composables/use-data-insights";
import { decodeFqn, formatNumber } from "./data-insights-utils";

const props = defineProps<{
  filters: InsightFilters;
  refreshKey: number;
  timeRange: { end: number; start: number };
}>();

const columns: ColumnDef<DataInsightAggregateRow>[] = [
  {
    cell: ({ row }) =>
      h("div", { class: "min-w-0 min-h-8 flex items-center" }, [renderEntityLink(row.original)]),
    header: "数据资产",
    id: "entityFqn",
    size: 260,
  },
  {
    cell: ({ row }) => h(Badge, { variant: "secondary" }, () => row.original.entityType ?? "--"),
    header: "类型",
    id: "entityType",
    size: 140,
  },
  {
    cell: ({ row }) => row.original.owner ?? "--",
    header: "所有者",
    id: "owner",
    size: 140,
  },
  {
    cell: ({ row }) => formatNumber(Number(row.original.pageViews ?? row.original.count ?? 0)),
    header: "所有查看",
    id: "pageViews",
    size: 120,
  },
];

function renderEntityLink(row: DataInsightAggregateRow) {
  const label = decodeFqn(row.entityFqn);
  const route = getEntityDetailRoute(row);
  const className =
    "block max-w-full truncate font-medium text-black group-hover:text-primary hover:underline";

  return route
    ? h(RouterLink, { class: className, to: route }, () => label)
    : h("span", { class: className }, label);
}

function getEntityDetailRoute(row: DataInsightAggregateRow) {
  if (!row.entityFqn || !row.entityType) {
    return undefined;
  }

  const fullyQualifiedName = decodeFqn(row.entityFqn);
  return getAssetDetailRoute(
    normalizeAssetRecord({
      entityType: row.entityType,
      fullyQualifiedName,
      name: fullyQualifiedName,
    })
  );
}

const tableState = useDataTable<DataInsightAggregateRow>({
  columns,
  enabled: () => false,
  remoteFetchFn: fetchRows,
});

async function fetchRows(): Promise<SuccessExtra<DataInsightAggregateRow[]>> {
  try {
    const response = await metadataClient.api.dataInsights.getAggregateChartData({
      dataInsightChartName: DataInsightChartType.MostViewedEntities,
      dataReportIndex: DataReportIndex.WebAnalyticEntityViewReportDataIndex,
      endTs: props.timeRange.end,
      startTs: props.timeRange.start,
      team: props.filters.teams,
      tier: props.filters.tiers,
    });
    const rows = response.data ?? response.results ?? [];
    return {
      data: rows,
      page: 1,
      page_size: rows.length,
      total: rows.length,
    };
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "Top Viewed Entities 加载失败");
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
  <section class="flex min-h-105 flex-col rounded-lg border bg-background p-4 shadow-xs">
    <div class="mb-4">
      <h2 class="text-base font-semibold">查看次数最多的数据资产</h2>
      <p class="mt-1 text-sm text-muted-foreground">访问次数最高的数据资产。</p>
    </div>
    <DataTable fixed-layout :data-table="tableState" :show-pagination="false" />
  </section>
</template>
