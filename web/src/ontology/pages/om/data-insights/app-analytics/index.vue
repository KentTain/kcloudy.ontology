<script lang="ts" setup>
import AppAnalyticsView from "@/ontology/components/om/data-insights/AppAnalyticsView.vue";
import DataInsightsLayout from "@/ontology/components/om/data-insights/DataInsightsLayout.vue";
</script>

<template>
  <DataInsightsLayout active-tab="app-analytics" v-slot="{ filters, refreshKey, timeRange }">
    <AppAnalyticsView :filters="filters" :refresh-key="refreshKey" :time-range="timeRange" />
  </DataInsightsLayout>
</template>
