<script lang="ts" setup>
import { AnimatePresence, Motion } from "motion-v";
import { onMounted, ref } from "vue";

import type { DataInsightTab } from "@/ontology/api/om";
import { useDataInsights } from "@/ontology/composables/use-data-insights";
import AddKpiDialog from "./AddKpiDialog.vue";
import DataInsightsHeader from "./DataInsightsHeader.vue";
import DataInsightsSideNav from "./DataInsightsSideNav.vue";

defineProps<{
  activeTab: DataInsightTab;
}>();

const {
  filters,
  kpis,
  loadKpis,
  refreshAll,
  refreshKey,
  setDateRange,
  setTeams,
  setTiers,
  sideBarOpen,
  systemFilter,
  teamOptions,
  tierOptions,
  timeRange,
  toggleSidebar,
} = useDataInsights();

const addKpiOpen = ref(false);

onMounted(loadKpis);
</script>

<template>
  <main class="relative h-full overflow-hidden bg-muted/60">
    <div class="flex h-full min-h-0 overflow-hidden p-4">
      <AnimatePresence>
        <Motion
          as="div"
          class="h-full overflow-hidden"
          exit="close"
          :animate="sideBarOpen ? 'open' : 'closed'"
          :initial="false"
          :variants="{ closed: { width: 0 }, open: { width: 300 } }">
          <div class="flex h-full w-[300px] min-w-[260px]">
            <DataInsightsSideNav :active-tab="activeTab" :open="sideBarOpen" @toggle="toggleSidebar" />
            <div class="w-4"></div>
          </div>
        </Motion>
      </AnimatePresence>

      <section class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg bg-white">
        <DataInsightsHeader
          :filters="filters"
          :team-options="teamOptions"
          :tier-options="tierOptions"
          @add-kpi="addKpiOpen = true"
          @refresh="refreshAll"
          @set-date-range="setDateRange"
          @set-teams="setTeams"
          @set-tiers="setTiers"
          @toggle-sidebar="toggleSidebar" />

        <div class="min-h-0 flex-1 overflow-auto p-4">
          <slot
            :filters="filters"
            :kpis="kpis"
            :open-add-kpi="() => { addKpiOpen = true }"
            :refresh-all="refreshAll"
            :refresh-key="refreshKey"
            :system-filter="systemFilter"
            :time-range="timeRange" />
        </div>
      </section>
    </div>

    <AddKpiDialog v-model:open="addKpiOpen" :kpis="kpis" @request-kpis="loadKpis" @saved="refreshAll" />
  </main>
</template>
