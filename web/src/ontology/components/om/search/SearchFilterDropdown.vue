<script lang="ts" setup>
import { useDebounceFn } from "@vueuse/core";
import { ChevronDownIcon, Loader2Icon, SearchIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { SearchAggregations, SearchFilterField } from "./search-filter.types";
import { NULL_OPTION_KEY, type SearchFilterOption } from "./search-filter.types";
import { getSelectedOptionLabelString, sortOptionsWithSelectedFirst } from "./search-filter-utils";
import { useSearchAggregationOptions } from "./use-search-aggregation-options";

const props = withDefaults(
  defineProps<{
    aggregations?: SearchAggregations;
    defaultQueryFilter?: Record<string, unknown>;
    deleted?: boolean;
    disabled?: boolean;
    field: SearchFilterField;
    hasNullOption?: boolean;
    hideCounts?: boolean;
    hideSearchBar?: boolean;
    index: string | string[];
    independent?: boolean;
    optionPageSize?: number;
    searchText?: string;
    selectedKeys?: SearchFilterOption[];
    showSelectedCounts?: boolean;
    singleSelect?: boolean;
  }>(),
  {
    selectedKeys: () => [],
  }
);

const emit = defineEmits<{
  change: [field: SearchFilterField, value: SearchFilterOption[]];
  "update:selectedKeys": [value: SearchFilterOption[]];
}>();

const open = ref(false);
const searchValue = ref("");
const options = ref<SearchFilterOption[]>([]);
const defaultOptionsSnapshot = ref<SearchFilterOption[]>([]);
const hasDefaultOptionsSnapshot = ref(false);
const tempSelected = ref<SearchFilterOption[]>([]);
const nullSelected = ref(false);
let loadRequestId = 0;
const { getOptions, loading } = useSearchAggregationOptions({
  aggregations: () => props.aggregations,
  index: () => props.index,
});

const selectedTooltip = computed(() => getSelectedOptionLabelString(props.selectedKeys, true));
const selectedSummary = computed(() => {
  if (props.selectedKeys.length === 0) {
    return "";
  }
  if (props.showSelectedCounts) {
    return `(${props.selectedKeys.length})`;
  }

  return getSelectedOptionLabelString(props.selectedKeys);
});
const isSelected = computed(() => props.selectedKeys.length > 0);
const resolvedHideCounts = computed(() => props.hideCounts ?? props.field.hideCounts ?? false);
const resolvedHideSearchBar = computed(
  () => props.hideSearchBar ?? props.field.hideSearchBar ?? false
);
const resolvedSingleSelect = computed(
  () => props.singleSelect ?? props.field.singleSelect ?? false
);
const visibleOptions = computed(() =>
  sortOptionsWithSelectedFirst(options.value, tempSelected.value)
);
const tempSelectedKeySet = computed(() => new Set(tempSelected.value.map((option) => option.key)));
const singleSelectedKey = computed(() =>
  nullSelected.value ? NULL_OPTION_KEY : (tempSelected.value[0]?.key ?? "")
);
const showClearAll = computed(() => !resolvedSingleSelect.value && tempSelected.value.length > 1);
const nullLabel = computed(() => `无${props.field.label}`);

watch(
  () => open.value,
  (value) => {
    if (!value) {
      return;
    }

    syncTemporarySelection();
    hasDefaultOptionsSnapshot.value = false;
    defaultOptionsSnapshot.value = [];
    searchValue.value = "";
    void loadOptions("", { refreshDefault: true });
  }
);

watch(
  () => props.selectedKeys,
  () => {
    if (open.value) {
      syncTemporarySelection();
    }
  },
  { deep: true }
);

const debouncedSearch = useDebounceFn((value: string) => {
  void loadOptions(value);
}, 500);

function syncTemporarySelection() {
  nullSelected.value = props.selectedKeys.some((option) => option.key === NULL_OPTION_KEY);
  tempSelected.value = props.selectedKeys.filter((option) => option.key !== NULL_OPTION_KEY);
}

async function loadOptions(value: string, optionsConfig: { refreshDefault?: boolean } = {}) {
  const normalizedValue = value.trim();
  const requestId = ++loadRequestId;

  if (!normalizedValue && hasDefaultOptionsSnapshot.value && !optionsConfig.refreshDefault) {
    options.value = [...defaultOptionsSnapshot.value];
    return;
  }

  try {
    const loadedOptions = await getOptions(props.field, normalizedValue, {
      defaultQueryFilter: props.defaultQueryFilter,
      deleted: props.deleted,
      independent: props.independent,
      optionPageSize: props.optionPageSize,
      searchText: props.searchText,
    });
    if (requestId !== loadRequestId || normalizedValue !== searchValue.value.trim()) {
      return;
    }

    options.value = loadedOptions;
    if (!normalizedValue) {
      defaultOptionsSnapshot.value = [...loadedOptions];
      hasDefaultOptionsSnapshot.value = true;
    }
  } catch (error) {
    if (requestId !== loadRequestId) {
      return;
    }
    toast.error(error instanceof Error ? error.message : "筛选项加载失败");
    options.value = [];
  }
}

function handleSearchValueUpdate(value: string | number) {
  const normalizedValue = String(value);
  searchValue.value = normalizedValue;
  debouncedSearch(normalizedValue);
}

function toggleOption(option: SearchFilterOption) {
  if (resolvedSingleSelect.value) {
    const selected = tempSelected.value.some((item) => item.key === option.key);
    tempSelected.value = selected ? [] : [option];
    if (!selected) {
      nullSelected.value = false;
    }
    commitSelection();
    return;
  }

  if (tempSelectedKeySet.value.has(option.key)) {
    tempSelected.value = tempSelected.value.filter((item) => item.key !== option.key);
    commitSelection();
    return;
  }

  tempSelected.value = [...tempSelected.value, option];
  commitSelection();
}

function handleSingleSelect(value: string) {
  if (value === NULL_OPTION_KEY) {
    nullSelected.value = true;
    tempSelected.value = [];
    commitSelection();
    return;
  }

  const option = visibleOptions.value.find((item) => item.key === value);
  if (option) {
    nullSelected.value = false;
    tempSelected.value = [option];
    commitSelection();
  }
}

function toggleNullOption(checked: boolean | "indeterminate") {
  nullSelected.value = checked === true;
  if (resolvedSingleSelect.value && nullSelected.value) {
    tempSelected.value = [];
  }
  commitSelection();
}

function clearAll() {
  tempSelected.value = [];
  nullSelected.value = false;
  commitSelection();
}

function toggleOpen() {
  if (props.disabled) {
    return;
  }

  open.value = !open.value;
}

function commitSelection() {
  const value = [
    ...(nullSelected.value ? [{ key: NULL_OPTION_KEY, label: nullLabel.value }] : []),
    ...(resolvedSingleSelect.value && nullSelected.value ? [] : tempSelected.value),
  ];

  emit("update:selectedKeys", value);
  emit("change", props.field, value);
}
</script>

<template>
  <Popover v-model:open="open">
    <PopoverAnchor as-child>
      <span class="inline-flex">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <Button
                aria-haspopup="dialog"
                type="button"
                variant="outline"
                :aria-expanded="open"
                :class="
                  cn(
                    'max-w-52 justify-between gap-1 px-2 text-sm',
                    isSelected && 'border-primary/50 text-primary hover:text-primary hover:bg-transparent',
                  )
                "
                :data-testid="`search-filter-${field.key}`"
                :disabled="disabled"
                @click="toggleOpen">
                <span class="min-w-0 truncate font-normal">{{ field.label }}</span>
                <span class="min-w-0 truncate text-primary" v-if="selectedSummary">:{{ selectedSummary }}</span>
                <ChevronDownIcon class="size-4 shrink-0 opacity-70" />
              </Button>
            </TooltipTrigger>
            <TooltipContent class="max-w-80" side="top" v-if="selectedTooltip">
              {{ selectedTooltip }}
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </span>
    </PopoverAnchor>

    <PopoverContent align="start" :class="cn('w-70 p-0 z-51', field.dropdownClass)" :data-testid="`search-filter-dropdown-${field.key}`">
      <div class="flex flex-col">
        <div class="py-1 px-1" v-if="!resolvedHideSearchBar">
          <div class="relative">
            <SearchIcon class="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              class="h-8 pl-8 border-none shadow-none"
              :model-value="searchValue"
              :placeholder="`搜索${field.label}...`"
              @update:model-value="handleSearchValueUpdate" />
          </div>
        </div>

        <div class="border-t py-1 flex justify-start" v-if="showClearAll">
          <Button class="h-7 text-xs" type="button" variant="link" @click="clearAll"> 清空 </Button>
        </div>

        <div class="border-t px-3 py-2" v-if="hasNullOption">
          <button class="flex w-full items-center gap-2 text-left text-sm" type="button" v-if="!resolvedSingleSelect" @click="toggleNullOption(!nullSelected)">
            <Checkbox :model-value="nullSelected" @click="$event.stopPropagation()" @update:model-value="toggleNullOption" />
            <span class="min-w-0 flex-1 truncate">{{ nullLabel }}</span>
          </button>
        </div>

        <div class="border-t">
          <div class="flex h-28 items-center justify-center text-muted-foreground" v-if="loading">
            <Loader2Icon class="mr-2 size-4 animate-spin" />
            加载中
          </div>
          <div class="flex h-24 items-center justify-center text-sm text-muted-foreground" v-else-if="visibleOptions.length === 0 && !hasNullOption">
            暂无数据
          </div>
          <div class="max-h-72 overflow-y-auto overflow-x-hidden" v-else>
            <RadioGroup class="gap-0" v-if="resolvedSingleSelect" :model-value="singleSelectedKey" @update:model-value="handleSingleSelect(String($event))">
              <label class="flex cursor-pointer items-center gap-2 px-3 py-2 text-sm hover:bg-muted/70" v-if="hasNullOption">
                <RadioGroupItem :value="NULL_OPTION_KEY" />
                <span class="min-w-0 flex-1 truncate">{{ nullLabel }}</span>
              </label>
              <label class="flex cursor-pointer items-start gap-2 px-3 py-2 text-sm hover:bg-muted/70" v-for="option in visibleOptions" :key="option.key">
                <RadioGroupItem class="mt-0.5" :value="option.key" />
                <span class="min-w-0 flex-1">
                  <span class="block truncate" :title="option.label">{{ option.label }}</span>
                  <span class="block truncate text-xs text-muted-foreground" v-if="option.description">
                    {{ option.description }}
                  </span>
                </span>
                <Badge class="ml-2 shrink-0 h-6 px-2 leading-5 rounded-lg" variant="secondary" v-if="!resolvedHideCounts">
                  {{ option.count ?? 0 }}
                </Badge>
              </label>
            </RadioGroup>
            <div class="py-1" v-else>
              <button
                class="flex w-full items-start gap-2 px-3 py-2 text-left text-sm hover:bg-muted/70"
                type="button"
                v-for="option in visibleOptions"
                :key="option.key"
                @click="toggleOption(option)">
                <Checkbox
                  class="mt-0.5"
                  :model-value="tempSelectedKeySet.has(option.key)"
                  @click="$event.stopPropagation()"
                  @update:model-value="toggleOption(option)" />
                <span class="min-w-0 flex-1">
                  <span class="block truncate" :title="option.label">{{ option.label }}</span>
                  <span class="block truncate text-xs text-muted-foreground" v-if="option.description">
                    {{ option.description }}
                  </span>
                </span>
                <Badge class="ml-2 shrink-0 h-6 px-2 leading-5 rounded-lg" variant="secondary" v-if="!resolvedHideCounts">
                  {{ option.count ?? 0 }}
                </Badge>
              </button>
            </div>
          </div>
        </div>
      </div>
    </PopoverContent>
  </Popover>
</template>
