<script lang="ts" setup>
import DataAssetsInsightsView from "@/ontology/components/om/data-insights/DataAssetsInsightsView.vue";
import DataInsightsLayout from "@/ontology/components/om/data-insights/DataInsightsLayout.vue";
</script>

<template>
  <DataInsightsLayout active-tab="data-assets" v-slot="{ filters, kpis, openAddKpi, refreshAll, refreshKey, systemFilter, timeRange }">
    <DataAssetsInsightsView
      :filters="filters"
      :kpis="kpis"
      :open-add-kpi="openAddKpi"
      :refresh-all="refreshAll"
      :refresh-key="refreshKey"
      :system-filter="systemFilter"
      :time-range="timeRange" />
  </DataInsightsLayout>
</template>
