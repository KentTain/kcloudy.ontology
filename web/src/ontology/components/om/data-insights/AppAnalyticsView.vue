<script lang="ts" setup>
import { computed, ref, watch } from "vue";

import {
  type DataInsightAggregateRow,
  DataInsightChartType,
  DataReportIndex,
  metadataClient,
} from "@/ontology/api/om";
import type { InsightFilters } from "@/ontology/composables/use-data-insights";
import AppAnalyticsChartCard from "./AppAnalyticsChartCard.vue";
import DataInsightsSummaryCards from "./DataInsightsSummaryCards.vue";
import { formatNumber, scrollIntoNearestContainer } from "./data-insights-utils";
import TopActiveUsersTable from "./TopActiveUsersTable.vue";
import TopViewedEntitiesTable from "./TopViewedEntitiesTable.vue";

const props = defineProps<{
  filters: InsightFilters;
  refreshKey: number;
  timeRange: { end: number; start: number };
}>();

const loading = ref(false);
const errors = ref<Record<string, string>>({});
const pageViewRows = ref<DataInsightAggregateRow[]>([]);
const dailyActiveRows = ref<DataInsightAggregateRow[]>([]);
const topActiveRows = ref<DataInsightAggregateRow[]>([]);

const summaryItems = computed(() => {
  const pageViews = pageViewRows.value.reduce(
    (sum, row) => sum + Number(row.pageViews ?? row.count ?? 0),
    0
  );
  const dailyAverage = dailyActiveRows.value.length
    ? dailyActiveRows.value.reduce(
        (sum, row) => sum + Number(row.activeUsers ?? row.count ?? 0),
        0
      ) / dailyActiveRows.value.length
    : 0;

  return [
    {
      id: "page-views",
      label: "数据资产页面浏览量",
      value: formatNumber(pageViews),
    },
    {
      id: "daily-active-users",
      label: "平台上的每日活跃用户",
      value: formatNumber(Number(dailyAverage.toFixed(0))),
    },
    {
      id: "top-active-users",
      label: "最活跃用户",
      value: topActiveRows.value[0]?.userName ?? "--",
    },
  ];
});

function scrollToCard(id?: string) {
  if (!id) {
    return;
  }
  const target = document.getElementById(id);
  if (target) {
    scrollIntoNearestContainer(target);
  }
}

async function loadCharts() {
  loading.value = true;
  errors.value = {};
  const requests = await Promise.allSettled([
    metadataClient.api.dataInsights.getAggregateChartData({
      dataInsightChartName: DataInsightChartType.PageViewsByEntities,
      dataReportIndex: DataReportIndex.WebAnalyticEntityViewReportDataIndex,
      endTs: props.timeRange.end,
      size: 50,
      startTs: props.timeRange.start,
      team: props.filters.teams,
      tier: props.filters.tiers,
    }),
    metadataClient.api.dataInsights.getAggregateChartData({
      dataInsightChartName: DataInsightChartType.DailyActiveUsers,
      dataReportIndex: DataReportIndex.WebAnalyticUserActivityReportDataIndex,
      endTs: props.timeRange.end,
      size: 50,
      startTs: props.timeRange.start,
      team: props.filters.teams,
      tier: props.filters.tiers,
    }),
    metadataClient.api.dataInsights.getAggregateChartData({
      dataInsightChartName: DataInsightChartType.MostActiveUsers,
      dataReportIndex: DataReportIndex.WebAnalyticUserActivityReportDataIndex,
      endTs: props.timeRange.end,
      size: 1,
      startTs: props.timeRange.start,
      team: props.filters.teams,
      tier: props.filters.tiers,
    }),
  ]);

  if (requests[0].status === "fulfilled") {
    pageViewRows.value = requests[0].value.data ?? requests[0].value.results ?? [];
  } else {
    errors.value.pageViews =
      requests[0].reason instanceof Error ? requests[0].reason.message : "页面访问图表加载失败";
    pageViewRows.value = [];
  }

  if (requests[1].status === "fulfilled") {
    dailyActiveRows.value = requests[1].value.data ?? requests[1].value.results ?? [];
  } else {
    errors.value.dailyActiveUsers =
      requests[1].reason instanceof Error ? requests[1].reason.message : "活跃用户图表加载失败";
    dailyActiveRows.value = [];
  }

  if (requests[2].status === "fulfilled") {
    topActiveRows.value = requests[2].value.data ?? requests[2].value.results ?? [];
  } else {
    topActiveRows.value = [];
  }
  loading.value = false;
}

watch(
  () => [
    props.timeRange.start,
    props.timeRange.end,
    props.filters.teams,
    props.filters.tiers,
    props.refreshKey,
  ],
  loadCharts,
  {
    deep: true,
    immediate: true,
  }
);
</script>

<template>
  <div class="space-y-4">
    <DataInsightsSummaryCards :column="3" :items="summaryItems" :loading="loading" @select="scrollToCard" />
    <TopViewedEntitiesTable :filters="filters" :refresh-key="refreshKey" :time-range="timeRange" />
    <AppAnalyticsChartCard
      description="按数据资产统计页面访问趋势。"
      id="page-views"
      title="数据资产页面浏览量"
      value-key="pageViews"
      :error="errors.pageViews"
      :loading="loading"
      :rows="pageViewRows" />
    <AppAnalyticsChartCard
      description="平台每日活跃用户趋势。"
      id="daily-active-users"
      title="平台上的每日活跃用户"
      value-key="activeUsers"
      :error="errors.dailyActiveUsers"
      :loading="loading"
      :rows="dailyActiveRows" />
    <TopActiveUsersTable id="top-active-users" :filters="filters" :refresh-key="refreshKey" :time-range="timeRange" />
  </div>
</template>
