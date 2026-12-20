import { computed, ref } from "vue";
import { toast } from "vue-sonner";

import { type InsightFilterOption, type Kpi, metadataClient } from "@/ontology/api/om";

export interface InsightDateRange {
  end: string;
  start: string;
}

export interface InsightFilters {
  dateRange: InsightDateRange;
  teams: string[];
  tiers: string[];
}

const DAY_MS = 24 * 60 * 60 * 1000;

function toDateInputValue(date: Date) {
  return date.toISOString().slice(0, 10);
}

export function startOfDateInput(value: string) {
  const date = new Date(`${value}T00:00:00`);
  return date.getTime();
}

export function endOfDateInput(value: string) {
  const date = new Date(`${value}T23:59:59.999`);
  return date.getTime();
}

export function defaultInsightDateRange(): InsightDateRange {
  const end = new Date();
  const start = new Date(end.getTime() - 6 * DAY_MS);

  return {
    end: toDateInputValue(end),
    start: toDateInputValue(start),
  };
}

export function useDataInsights() {
  const dateRange = ref<InsightDateRange>(defaultInsightDateRange());
  const teams = ref<string[]>([]);
  const tiers = ref<string[]>([]);
  const teamOptions = ref<InsightFilterOption[]>([]);
  const tierOptions = ref<InsightFilterOption[]>([]);
  const kpis = ref<Kpi[]>([]);
  const kpiLoading = ref(false);
  const refreshKey = ref(0);
  const sideBarOpen = ref(true);

  const filters = computed<InsightFilters>(() => ({
    dateRange: dateRange.value,
    teams: teams.value,
    tiers: tiers.value,
  }));

  const timeRange = computed(() => ({
    end: endOfDateInput(dateRange.value.end),
    start: startOfDateInput(dateRange.value.start),
  }));

  const systemFilter = computed(() => {
    const parts = [
      ...teams.value.map((team) => `team:${team}`),
      ...tiers.value.map((tier) => `tier:${tier}`),
    ];

    return parts.length > 0 ? parts.join(",") : undefined;
  });

  function setDateRange(range: InsightDateRange) {
    dateRange.value = range;
    refresh();
  }

  function setTeams(values: string[]) {
    teams.value = values;
    refresh();
  }

  function setTiers(values: string[]) {
    tiers.value = values;
    refresh();
  }

  function refresh() {
    refreshKey.value += 1;
  }

  function toggleSidebar() {
    sideBarOpen.value = !sideBarOpen.value;
  }

  async function loadKpis() {
    kpiLoading.value = true;

    try {
      const response = await metadataClient.api.kpi.list();
      kpis.value = response.data ?? [];
    } catch (error) {
      kpis.value = [];
      toast.error(error instanceof Error ? error.message : "治理目标列表加载失败");
    } finally {
      kpiLoading.value = false;
    }
  }

  async function refreshAll() {
    await loadKpis();
    refresh();
  }

  return {
    dateRange,
    filters,
    kpiLoading,
    kpis,
    loadKpis,
    refresh,
    refreshAll,
    refreshKey,
    setDateRange,
    setTeams,
    setTiers,
    sideBarOpen,
    systemFilter,
    teamOptions,
    teams,
    tierOptions,
    tiers,
    timeRange,
    toggleSidebar,
  };
}
