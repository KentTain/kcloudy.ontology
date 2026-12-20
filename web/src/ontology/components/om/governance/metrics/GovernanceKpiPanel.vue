<script lang="ts" setup>
/**
 * 业务指标·治理目标 Tab 面板（T3 自洞察域迁入）：
 * KPI 列表/趋势卡 + 新增弹窗（编辑弹窗内置于 KpiListView）；
 * 数据源复用 use-data-insights（组件级实例，本面板自治加载）。
 */
import { onMounted, ref } from "vue";

import AddKpiDialog from "@/ontology/components/om/data-insights/AddKpiDialog.vue";
import KpiListView from "@/ontology/components/om/data-insights/KpiListView.vue";
import { useDataInsights } from "@/ontology/composables/use-data-insights";

const { filters, kpis, loadKpis, refreshAll, refreshKey } = useDataInsights();
const addKpiOpen = ref(false);

onMounted(loadKpis);
</script>

<template>
  <div class="flex min-h-0 flex-col gap-4" data-testid="governance-kpi-panel">
    <KpiListView
      :date-range="filters.dateRange"
      :kpis="kpis"
      :open-add-kpi="() => (addKpiOpen = true)"
      :refresh-all="refreshAll"
      :refresh-key="refreshKey" />
    <AddKpiDialog v-model:open="addKpiOpen" :kpis="kpis" @request-kpis="loadKpis" @saved="refreshAll" />
  </div>
</template>
