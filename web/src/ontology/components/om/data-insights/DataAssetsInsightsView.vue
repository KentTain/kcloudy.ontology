<script lang="ts" setup>
import { computed, ref, watch } from "vue";

import {
  type DataInsightCustomChartResult,
  type Kpi,
  metadataClient,
  SystemChartType,
} from "@/ontology/api/om";
import type { InsightFilters } from "@/ontology/composables/use-data-insights";
import DataAssetsInsightCard from "./DataAssetsInsightCard.vue";
import DataInsightsSummaryCards from "./DataInsightsSummaryCards.vue";
import {
  dataAssetsChartConfigs,
  formatNumber,
  formatPercent,
  latestPoint,
  scrollIntoNearestContainer,
} from "./data-insights-utils";
import KpiTrendCard from "./KpiTrendCard.vue";

const props = defineProps<{
  filters: InsightFilters;
  kpis: Kpi[];
  openAddKpi: () => void;
  refreshAll: () => Promise<void>;
  refreshKey: number;
  systemFilter?: string;
  timeRange: { end: number; start: number };
}>();

const loading = ref(false);
const summaryLoading = ref(false);
const chartResults = ref<Partial<Record<SystemChartType, DataInsightCustomChartResult>>>({});
const chartErrors = ref<Partial<Record<SystemChartType, string>>>({});
const summaries = ref<Partial<Record<SystemChartType, number>>>({});

type DataAssetsChartConfig = (typeof dataAssetsChartConfigs)[number];

const summaryItems = computed(() => [
  {
    id: SystemChartType.TotalDataAssets,
    label: "数据资产总量",
    value: formatNumber(summaries.value[SystemChartType.TotalDataAssetsSummaryCard]),
  },
  {
    id: SystemChartType.PercentageOfDataAssetWithDescription,
    label: "有描述的数据资产",
    value: formatPercent(summaries.value[SystemChartType.DataAssetsWithDescriptionSummaryCard]),
  },
  {
    id: SystemChartType.PercentageOfDataAssetWithOwner,
    label: "有 Owner 的数据资产",
    value: formatPercent(summaries.value[SystemChartType.DataAssetsWithOwnerSummaryCard]),
  },
  {
    id: SystemChartType.TotalDataAssetsByTier,
    label: "已配置 Tier 的数据资产",
    value: formatNumber(summaries.value[SystemChartType.TotalDataAssetsWithTierSummaryCard]),
  },
]);

function scrollToChart(id?: string) {
  if (!id) {
    return;
  }
  const target = document.getElementById(id);
  if (target) {
    scrollIntoNearestContainer(target);
  }
}

function summaryValueFor(config: DataAssetsChartConfig) {
  return "summaryType" in config ? summaries.value[config.summaryType] : undefined;
}

async function loadSummaries() {
  summaryLoading.value = true;
  try {
    const response = await metadataClient.api.dataInsights.getMultiChartsPreviewByName(
      [
        SystemChartType.TotalDataAssetsSummaryCard,
        SystemChartType.DataAssetsWithDescriptionSummaryCard,
        SystemChartType.DataAssetsWithOwnerSummaryCard,
        SystemChartType.TotalDataAssetsWithTierSummaryCard,
      ],
      {
        end: props.timeRange.end,
        filter: props.systemFilter,
        start: props.timeRange.start,
      }
    );
    summaries.value = Object.fromEntries(
      Object.entries(response).map(([key, value]) => [key, latestPoint(value.results)?.count ?? 0])
    );
  } catch {
    summaries.value = {};
  } finally {
    summaryLoading.value = false;
  }
}

async function loadCharts() {
  loading.value = true;
  chartErrors.value = {};

  const entries = await Promise.allSettled(
    dataAssetsChartConfigs.map(async (config) => {
      const result = await metadataClient.api.dataInsights.getChartPreviewByName(config.id, {
        end: props.timeRange.end,
        filter: props.systemFilter,
        start: props.timeRange.start,
      });
      return [config.id, result] as const;
    })
  );

  chartResults.value = {};
  for (const [index, entry] of entries.entries()) {
    const config = dataAssetsChartConfigs[index];
    if (!config) {
      continue;
    }
    if (entry.status === "fulfilled") {
      chartResults.value[entry.value[0]] = entry.value[1];
    } else {
      chartErrors.value[config.id] =
        entry.reason instanceof Error ? entry.reason.message : "图表加载失败";
    }
  }
  loading.value = false;
}

watch(
  () => [props.timeRange.start, props.timeRange.end, props.systemFilter, props.refreshKey],
  () => {
    loadSummaries();
    loadCharts();
  },
  { immediate: true }
);
</script>

<template>
  <div class="space-y-4">
    <DataInsightsSummaryCards :items="summaryItems" :loading="summaryLoading" @select="scrollToChart" />

    <KpiTrendCard :date-range="filters.dateRange" :kpis="kpis" :refresh-key="refreshKey" @add="openAddKpi" @refresh="refreshAll" />

    <DataAssetsInsightCard
      v-for="config in dataAssetsChartConfigs"
      :key="config.id"
      :description="config.description"
      :error="chartErrors[config.id]"
      :id="config.id"
      :loading="loading"
      :result="chartResults[config.id]"
      :summary-loading="summaryLoading"
      :summary-value="summaryValueFor(config)"
      :title="config.title"
      :value-type="config.valueType" />
  </div>
</template>
