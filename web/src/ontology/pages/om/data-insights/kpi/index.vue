<template>
  <DataInsightsLayout active-tab="kpi" v-slot="{ filters, kpis, openAddKpi, refreshAll, refreshKey }">
    <KpiListView :date-range="filters.dateRange" :kpis="kpis" :open-add-kpi="openAddKpi" :refresh-all="refreshAll" :refresh-key="refreshKey" />
  </DataInsightsLayout>
</template>

<script lang="ts" setup>
import DataInsightsLayout from "@/ontology/components/om/data-insights/DataInsightsLayout.vue";
import KpiListView from "@/ontology/components/om/data-insights/KpiListView.vue";
</script>
