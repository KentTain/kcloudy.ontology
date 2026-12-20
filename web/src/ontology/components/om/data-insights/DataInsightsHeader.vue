<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { parseDate } from "@internationalized/date";
import { CalendarDaysIcon, PlusIcon, RefreshCwIcon } from "lucide-vue-next";
import type { DateValue } from "reka-ui";
import { computed, onMounted, ref } from "vue";
import { toast } from "vue-sonner";
import type { TreeNode, TreeNodeValue } from "@/components";
import { TreeSelect } from "@/components";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { metadataClient, type TeamHierarchy } from "@/ontology/api/om";
import { type TagLabelOption, TierSelectPicker } from "@/ontology/components/om/common";
import type { InsightDateRange, InsightFilters } from "@/ontology/composables/use-data-insights";
import { entityDisplayName } from "../common/member-options";

const props = defineProps<{
  filters: InsightFilters;
}>();

const emit = defineEmits<{
  addKpi: [];
  refresh: [];
  setDateRange: [range: InsightDateRange];
  setTeams: [values: string[]];
  setTiers: [values: string[]];
}>();

const startCalendarOpen = ref(false);
const endCalendarOpen = ref(false);
const teamLoading = ref(false);
const teamTree = ref<TreeNode[]>([]);
const selectedTierOptionCache = ref<TagLabelOption[]>([]);

const startDateValue = computed(() => dateStringToValue(props.filters.dateRange.start));
const endDateValue = computed(() => dateStringToValue(props.filters.dateRange.end));

const selectedTierOptions = computed(() =>
  props.filters.tiers.map(
    (tier) =>
      selectedTierOptionCache.value.find((option) => option.value === tier) ??
      tierOptionFromFqn(tier)
  )
);

onMounted(() => {
  void loadTeams();
});

function dateStringToValue(value: string) {
  try {
    return value ? parseDate(value) : undefined;
  } catch {
    return undefined;
  }
}

function updateStart(value: DateValue | undefined) {
  if (!value) {
    return;
  }

  emit("setDateRange", {
    ...props.filters.dateRange,
    start: value.toString(),
  });
  startCalendarOpen.value = false;
}

function updateEnd(value: DateValue | undefined) {
  if (!value) {
    return;
  }

  emit("setDateRange", {
    ...props.filters.dateRange,
    end: value.toString(),
  });
  endCalendarOpen.value = false;
}

function updateTeams(value: TreeNodeValue | TreeNodeValue[] | null) {
  emit("setTeams", arrayValue(value));
}

function updateTiers(value: TagLabelOption | TagLabelOption[] | null) {
  const options = Array.isArray(value) ? value : value ? [value] : [];
  selectedTierOptionCache.value = options;
  emit("setTiers", options.map((option) => option.value).filter(Boolean));
}

function tierOptionFromFqn(tier: string): TagLabelOption {
  return {
    label: tier,
    tag: {
      source: "Classification",
      tagFQN: tier,
    },
    value: tier,
  };
}

async function loadTeams() {
  teamLoading.value = true;
  try {
    const response = await metadataClient.api.members.getTeamsHierarchy({
      isJoinable: false,
    });
    teamTree.value = response.data.map(teamHierarchyToTreeNode);
  } catch (error) {
    teamTree.value = [];
    toast.error(error instanceof Error ? error.message : "团队选项加载失败");
  } finally {
    teamLoading.value = false;
  }
}

function teamHierarchyToTreeNode(team: TeamHierarchy): TreeNode {
  const children = (team.children ?? []).map(teamHierarchyToTreeNode);
  return {
    children,
    disabled: children.length > 0,
    label: entityDisplayName(team),
    value: team.id,
  };
}

function arrayValue(value: TreeNodeValue | TreeNodeValue[] | null): string[] {
  if (Array.isArray(value)) {
    return value.map(String);
  }
  return value ? [String(value)] : [];
}
</script>

<template>
  <header class="shrink-0 rounded-t-lg border-b bg-background/95 px-4 py-4 backdrop-blur">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-wrap items-center gap-3">
        <TreeSelect
          checkable
          class="w-[260px]"
          empty-text="暂无团队"
          loading-text="团队加载中..."
          multiple
          placeholder="Team：全部"
          searchable
          :cascade="false"
          :data="teamTree"
          :disabled="teamLoading"
          :loading="teamLoading"
          :model-value="filters.teams"
          @update:model-value="updateTeams" />

        <TierSelectPicker
          class="w-[260px]"
          empty-text="暂无分级"
          multiple
          placeholder="Tier：全部"
          :max-tag-count="2"
          :model-value="selectedTierOptions"
          @update:model-value="updateTiers" />

        <div class="flex flex-wrap items-center gap-2 rounded-md border bg-background px-2 py-[3px] shadow-xs">
          <CalendarDaysIcon class="size-4 text-muted-foreground" />
          <Popover v-model:open="startCalendarOpen">
            <PopoverTrigger as-child>
              <Button class="h-7 px-2 font-normal" size="sm" type="button" variant="ghost">
                {{ filters.dateRange.start }}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" class="w-auto p-0">
              <Calendar
                layout="month-and-year"
                :default-placeholder="startDateValue"
                :max-value="endDateValue"
                :model-value="startDateValue"
                @update:model-value="updateStart" />
            </PopoverContent>
          </Popover>
          <span class="text-muted-foreground">-</span>
          <Popover v-model:open="endCalendarOpen">
            <PopoverTrigger as-child>
              <Button class="h-7 px-2 font-normal" size="sm" type="button" variant="ghost">
                {{ filters.dateRange.end }}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" class="w-auto p-0">
              <Calendar
                layout="month-and-year"
                :default-placeholder="endDateValue"
                :min-value="startDateValue"
                :model-value="endDateValue"
                @update:model-value="updateEnd" />
            </PopoverContent>
          </Popover>
        </div>

      <div class="flex flex-wrap items-center gap-2">
        <Button size="sm" type="button" variant="outline" @click="emit('refresh')">
          <RefreshCwIcon class="size-4" />
          刷新
        </Button>
        <Button size="sm" type="button" @click="emit('addKpi')">
          <PlusIcon class="size-4" />
          新增 KPI
        </Button>
      </div>
      </div>
    </div>
  </header>
</template>
