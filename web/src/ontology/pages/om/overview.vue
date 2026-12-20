<script lang="ts" setup>
// T9：总览组装页（八工作台 IA 终态）——统计卡（my-data 迁入）+ 资产/应用分析
// 图表（洞察视图组件迁入，洞察菜单退役）+ KPI 概览卡（点击跳业务指标·治理目标 Tab）；
// 时间范围/团队/分级筛选沿用 DataInsightsLayout 既有交互。
import { onMounted, ref } from "vue";

import AddKpiDialog from "@/ontology/components/om/data-insights/AddKpiDialog.vue";
import AppAnalyticsView from "@/ontology/components/om/data-insights/AppAnalyticsView.vue";
import DataAssetsInsightsView from "@/ontology/components/om/data-insights/DataAssetsInsightsView.vue";
import DataInsightsHeader from "@/ontology/components/om/data-insights/DataInsightsHeader.vue";
import KpiWidget from "@/ontology/components/om/my-data/KpiWidget.vue";
import TotalDataAssetsWidget from "@/ontology/components/om/my-data/TotalDataAssetsWidget.vue";
import { useDataInsights } from "@/ontology/composables/use-data-insights";

const {
  filters,
  kpis,
  loadKpis,
  refreshAll,
  refreshKey,
  setDateRange,
  setTeams,
  setTiers,
  systemFilter,
  timeRange,
} = useDataInsights();

const addKpiOpen = ref(false);

onMounted(loadKpis);
</script>

<template>
  <main class="h-full overflow-y-auto bg-muted/20">
    <div class="flex min-h-full flex-col gap-4 p-4">
      <header class="shrink-0">
        <h1 class="text-lg font-semibold">总览</h1>
        <p class="mt-1 max-w-3xl text-sm leading-6 text-muted-foreground">
          全局视角一页：数据资产规模与覆盖度、平台使用趋势和 KPI 目标完成情况。
        </p>
      </header>

      <section class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg bg-white">
        <DataInsightsHeader
          :filters="filters"
          @add-kpi="addKpiOpen = true"
          @refresh="refreshAll"
          @set-date-range="setDateRange"
          @set-teams="setTeams"
          @set-tiers="setTiers" />

        <div class="flex min-h-0 flex-1 flex-col gap-8 p-4">
          <div class="grid gap-4 xl:grid-cols-2" data-testid="overview-stats">
            <TotalDataAssetsWidget />
            <KpiWidget />
          </div>

          <section class="flex min-h-0 flex-col gap-3" data-testid="overview-data-assets">
            <h2 class="text-base font-semibold">资产分析</h2>
            <DataAssetsInsightsView
              :filters="filters"
              :kpis="kpis"
              :open-add-kpi="() => { addKpiOpen = true }"
              :refresh-all="refreshAll"
              :refresh-key="refreshKey"
              :system-filter="systemFilter"
              :time-range="timeRange" />
          </section>

          <section class="flex min-h-0 flex-col gap-3" data-testid="overview-app-analytics">
            <h2 class="text-base font-semibold">应用分析</h2>
            <AppAnalyticsView :filters="filters" :refresh-key="refreshKey" :time-range="timeRange" />
          </section>
        </div>
      </section>
    </div>

    <AddKpiDialog v-model:open="addKpiOpen" :kpis="kpis" @request-kpis="loadKpis" @saved="refreshAll" />
  </main>
</template>
