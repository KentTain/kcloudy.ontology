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
import { metadataClient } from "@/ontology/api/om";
import {
  NULL_OPTION_KEY,
  type SearchFilterField,
  type SearchFilterOption,
} from "./search-filter.types";
import { getSelectedOptionLabelString, sortOptionsWithSelectedFirst } from "./search-filter-utils";

type ApiSearchSource = Record<string, unknown>;

export type ApiSearchOptionMapper = (source: ApiSearchSource) => SearchFilterOption | null;

const props = withDefaults(
  defineProps<{
    deleted?: boolean;
    disabled?: boolean;
    field: SearchFilterField;
    hasNullOption?: boolean;
    hideCounts?: boolean;
    hideSearchBar?: boolean;
    index: string | string[];
    optionMapper?: ApiSearchOptionMapper;
    optionPageSize?: number;
    queryBuilder?: (searchValue: string) => string;
    queryFilter?: Record<string, unknown>;
    selectedKeys?: SearchFilterOption[];
    showSelectedCounts?: boolean;
    /** 是否直接展示已选内容。 */
    showSelectedValue?: boolean;
    singleSelect?: boolean;
  }>(),
  {
    deleted: false,
    hideCounts: true,
    optionPageSize: 15,
    selectedKeys: () => [],
    showSelectedCounts: true,
    showSelectedValue: false,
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
const loading = ref(false);
const tempSelected = ref<SearchFilterOption[]>([]);
const nullSelected = ref(false);
let loadRequestId = 0;

const selectedTooltip = computed(() => getSelectedOptionLabelString(props.selectedKeys, true));
const selectedSummary = computed(() => {
  if (props.selectedKeys.length === 0) {
    return "";
  }
  if (props.showSelectedCounts) {
    return `（${props.selectedKeys.length}）`;
  }

  return getSelectedOptionLabelString(props.selectedKeys);
});
const isSelected = computed(() => props.selectedKeys.length > 0);
const resolvedHideCounts = computed(() => props.hideCounts);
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

  loading.value = true;
  try {
    const response = await metadataClient.api.search.query<ApiSearchSource>({
      deleted: props.deleted,
      fetchSource: true,
      from: 0,
      index: props.index,
      query: props.queryBuilder
        ? props.queryBuilder(normalizedValue)
        : normalizedValue
          ? `*${normalizedValue}*`
          : "*",
      queryFilter: props.queryFilter,
      size: props.optionPageSize,
    });

    if (requestId !== loadRequestId || normalizedValue !== searchValue.value.trim()) {
      return;
    }

    const loadedOptions = dedupeOptions(
      response.hits.hits
        .map((hit) => toOption(hit._source))
        .filter((option): option is SearchFilterOption => option !== null)
    );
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
  } finally {
    if (requestId === loadRequestId) {
      loading.value = false;
    }
  }
}

function toOption(source: ApiSearchSource): SearchFilterOption | null {
  const option = props.optionMapper ? props.optionMapper(source) : defaultOptionMapper(source);
  if (!option?.key) {
    return null;
  }

  return {
    ...option,
    raw: option.raw ?? source,
  };
}

function defaultOptionMapper(source: ApiSearchSource): SearchFilterOption | null {
  const key = getSourceString(source, ["fullyQualifiedName", "name", "id"]);
  if (!key) {
    return null;
  }

  return {
    key,
    label: getSourceString(source, ["displayName", "fullyQualifiedName", "name"]) ?? key,
  };
}

function getSourceString(source: ApiSearchSource, keys: string[]): string | undefined {
  for (const key of keys) {
    const value = source[key];
    if (typeof value === "string" && value.trim()) {
      return value;
    }
    if (typeof value === "number") {
      return String(value);
    }
  }

  return undefined;
}

function dedupeOptions(optionList: SearchFilterOption[]) {
  const seen = new Set<string>();
  return optionList.filter((option) => {
    if (seen.has(option.key)) {
      return false;
    }
    seen.add(option.key);
    return true;
  });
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

void [
  Badge,
  Button,
  Checkbox,
  ChevronDownIcon,
  Input,
  Loader2Icon,
  Popover,
  PopoverAnchor,
  PopoverContent,
  RadioGroup,
  RadioGroupItem,
  SearchIcon,
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
  cn,
  clearAll,
  handleSearchValueUpdate,
  handleSingleSelect,
  isSelected,
  loading,
  nullLabel,
  resolvedHideCounts,
  resolvedHideSearchBar,
  resolvedSingleSelect,
  selectedSummary,
  selectedTooltip,
  showClearAll,
  singleSelectedKey,
  tempSelectedKeySet,
  toggleNullOption,
  toggleOpen,
  toggleOption,
  visibleOptions,
];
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
                    isSelected && 'border-primary/50 text-primary hover:bg-transparent hover:text-primary',
                  )
                "
                :data-testid="`api-search-filter-${field.key}`"
                :disabled="disabled"
                @click="toggleOpen">
                <span class="min-w-0 truncate font-normal">{{ field.label }}</span>
                <span class="min-w-0 truncate text-primary" v-if="showSelectedValue && selectedTooltip">：{{ selectedTooltip }}</span>
                <span class="min-w-0 truncate text-primary" v-else-if="selectedSummary">:{{ selectedSummary }} </span>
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

    <PopoverContent align="start" :class="cn('z-51 w-70 p-0', field.dropdownClass)" :data-testid="`api-search-filter-dropdown-${field.key}`">
      <div class="flex flex-col">
        <div class="px-1 py-1" v-if="!resolvedHideSearchBar">
          <div class="relative">
            <SearchIcon class="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              class="h-8 border-none pl-8 shadow-none"
              :model-value="searchValue"
              :placeholder="`搜索${field.label}...`"
              @update:model-value="handleSearchValueUpdate" />
          </div>
        </div>

        <div class="flex justify-start border-t py-1" v-if="showClearAll">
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
          <div class="max-h-72 overflow-x-hidden overflow-y-auto" v-else>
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
                <Badge class="ml-2 h-6 shrink-0 rounded-lg px-2 leading-5" variant="secondary" v-if="!resolvedHideCounts">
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
                <Badge class="ml-2 h-6 shrink-0 rounded-lg px-2 leading-5" variant="secondary" v-if="!resolvedHideCounts">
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
