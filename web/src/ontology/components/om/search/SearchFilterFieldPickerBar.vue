<script lang="ts" setup>
import { CheckIcon, ListFilterIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";
import SearchFilterBar from "./SearchFilterBar.vue";
import type {
  SearchAggregations,
  SearchFilterField,
  SearchFilterOption,
} from "./search-filter.types";
import { getQuickFilterQuery } from "./search-filter-utils";

const props = withDefaults(
  defineProps<{
    aggregations?: SearchAggregations;
    clearHiddenOnRemove?: boolean;
    defaultQueryFilter?: Record<string, unknown>;
    defaultVisibleFieldKeys?: string[];
    deleted?: boolean;
    disabled?: boolean;
    fields: SearchFilterField[];
    fieldsWithNullValues?: string[];
    independent?: boolean;
    index: string | string[];
    modelValue?: SearchFilterField[];
    optionPageSize?: number;
    pickerLabel?: string;
    searchText?: string;
    showClearAll?: boolean;
    showSelectedCounts?: boolean;
    visibleFieldKeys?: string[];
  }>(),
  {
    clearHiddenOnRemove: true,
    defaultVisibleFieldKeys: () => [],
    fieldsWithNullValues: () => [],
    modelValue: () => [],
    pickerLabel: "筛选",
    showClearAll: true,
  }
);

const emit = defineEmits<{
  change: [field: SearchFilterField, fields: SearchFilterField[]];
  "query-filter-change": [queryFilter: Record<string, unknown> | undefined];
  "update:modelValue": [fields: SearchFilterField[]];
  "update:visibleFieldKeys": [fieldKeys: string[]];
}>();

const fieldPickerOpen = ref(false);
const internalVisibleFieldKeys = ref<string[]>([]);

const selectedByKey = computed(() => {
  const map = new Map<string, SearchFilterOption[]>();
  for (const field of props.modelValue) {
    map.set(field.key, field.value ?? []);
  }

  return map;
});
const availableFieldKeySet = computed(() => new Set(props.fields.map((field) => field.key)));
const allFieldsWithValue = computed(() => props.fields.map((field) => hydrateFieldValue(field)));
const activeFieldKeys = computed(() =>
  allFieldsWithValue.value
    .filter((field) => (field.value?.length ?? 0) > 0)
    .map((field) => field.key)
);
const currentVisibleFieldKeys = computed(() =>
  uniqueValidFieldKeys([...internalVisibleFieldKeys.value, ...activeFieldKeys.value])
);
const visibleFieldKeySet = computed(() => new Set(currentVisibleFieldKeys.value));
const visibleFields = computed(() =>
  allFieldsWithValue.value.filter((field) => visibleFieldKeySet.value.has(field.key))
);
const pickerButtonText = computed(() =>
  currentVisibleFieldKeys.value.length > 0
    ? `${props.pickerLabel} (${currentVisibleFieldKeys.value.length})`
    : props.pickerLabel
);

internalVisibleFieldKeys.value = getInitialVisibleFieldKeys();

watch(
  () => props.visibleFieldKeys,
  (value) => {
    if (!value) {
      return;
    }
    internalVisibleFieldKeys.value = uniqueValidFieldKeys([...value, ...activeFieldKeys.value]);
  },
  { deep: true }
);

watch(
  () => props.fields,
  () => {
    internalVisibleFieldKeys.value = uniqueValidFieldKeys([
      ...internalVisibleFieldKeys.value,
      ...activeFieldKeys.value,
    ]);
  },
  { deep: true }
);

watch(
  activeFieldKeys,
  (value) => {
    internalVisibleFieldKeys.value = uniqueValidFieldKeys([
      ...internalVisibleFieldKeys.value,
      ...value,
    ]);
  },
  { deep: true }
);

function getInitialVisibleFieldKeys() {
  return uniqueValidFieldKeys([
    ...(props.visibleFieldKeys ?? props.defaultVisibleFieldKeys),
    ...activeFieldKeys.value,
  ]);
}

function uniqueValidFieldKeys(keys: string[]) {
  const seen = new Set<string>();
  const result: string[] = [];

  for (const key of keys) {
    if (!availableFieldKeySet.value.has(key) || seen.has(key)) {
      continue;
    }
    seen.add(key);
    result.push(key);
  }

  return result;
}

function hydrateFieldValue(field: SearchFilterField) {
  return {
    ...field,
    value: selectedByKey.value.get(field.key) ?? field.value ?? [],
  };
}

function setVisibleFieldKeys(keys: string[]) {
  const nextKeys = uniqueValidFieldKeys(keys);
  internalVisibleFieldKeys.value = nextKeys;
  emit("update:visibleFieldKeys", nextKeys);

  return nextKeys;
}

function isFieldVisible(fieldKey: string) {
  return visibleFieldKeySet.value.has(fieldKey);
}

function toggleField(field: SearchFilterField) {
  if (isFieldVisible(field.key)) {
    const nextKeys = setVisibleFieldKeys(
      currentVisibleFieldKeys.value.filter((key) => key !== field.key)
    );
    if (props.clearHiddenOnRemove) {
      clearHiddenField(field, nextKeys);
    }
    return;
  }

  setVisibleFieldKeys([...currentVisibleFieldKeys.value, field.key]);
}

function clearHiddenField(field: SearchFilterField, visibleKeys: string[]) {
  const hydratedField = hydrateFieldValue(field);
  if ((hydratedField.value?.length ?? 0) === 0) {
    return;
  }

  const nextFields = mergeVisibleFields(
    visibleFields.value.filter((item) => item.key !== field.key),
    visibleKeys
  );
  const nextField = { ...hydratedField, value: [] };

  emit("update:modelValue", nextFields);
  emit("change", nextField, nextFields);
  emit("query-filter-change", getQuickFilterQuery(nextFields));
}

function mergeVisibleFields(
  updatedVisibleFields: SearchFilterField[],
  visibleKeys = currentVisibleFieldKeys.value
) {
  const visibleKeySet = new Set(visibleKeys);
  const updatedByKey = new Map(updatedVisibleFields.map((field) => [field.key, field.value ?? []]));

  return props.fields.map((field) => ({
    ...field,
    value: visibleKeySet.has(field.key)
      ? (updatedByKey.get(field.key) ?? hydrateFieldValue(field).value ?? [])
      : [],
  }));
}

function handleBarModelValueUpdate(fields: SearchFilterField[]) {
  emit("update:modelValue", mergeVisibleFields(fields));
}

function handleBarChange(field: SearchFilterField, fields: SearchFilterField[]) {
  emit("change", field, mergeVisibleFields(fields));
}

defineExpose({
  getQueryFilter: () => getQuickFilterQuery(visibleFields.value),
  getVisibleFields: () => visibleFields.value,
});
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <Popover v-model:open="fieldPickerOpen">
      <PopoverTrigger as-child>
        <Button
          aria-haspopup="menu"
          class="gap-1.5 px-2 text-sm font-normal"
          data-testid="search-filter-field-picker"
          type="button"
          variant="outline"
          :aria-expanded="fieldPickerOpen"
          :disabled="disabled">
          <ListFilterIcon class="size-4 shrink-0" />
          <span class="max-w-32 truncate">{{ pickerButtonText }}</span>
        </Button>
      </PopoverTrigger>

      <PopoverContent align="start" class="w-40 p-1 z-51">
        <div class="max-h-72 overflow-y-auto overflow-x-hidden py-1" role="menu">
          <button
            role="menuitemcheckbox"
            type="button"
            v-for="field in allFieldsWithValue"
            :key="field.key"
            :aria-checked="isFieldVisible(field.key)"
            :class="
              cn(
                'flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-sm hover:bg-muted/70',
                isFieldVisible(field.key) && 'text-primary',
              )
            "
            :data-testid="`search-filter-field-option-${field.key}`"
            @click="toggleField(field)">
            <span class="min-w-0 flex-1 truncate" :title="field.label">{{ field.label }}</span>
            <CheckIcon
              :class="
                cn(
                  'size-4 shrink-0',
                  isFieldVisible(field.key) ? 'opacity-100' : 'opacity-0',
                )
              " />
          </button>
        </div>
      </PopoverContent>
    </Popover>

    <SearchFilterBar
      :aggregations="aggregations"
      :default-query-filter="defaultQueryFilter"
      :deleted="deleted"
      :disabled="disabled"
      :fields="visibleFields"
      :fields-with-null-values="fieldsWithNullValues"
      :independent="independent"
      :index="index"
      :model-value="visibleFields"
      :option-page-size="optionPageSize"
      :search-text="searchText"
      :show-clear-all="showClearAll"
      :show-selected-counts="showSelectedCounts"
      @change="handleBarChange"
      @query-filter-change="$emit('query-filter-change', $event)"
      @update:model-value="handleBarModelValueUpdate">
      <slot />
    </SearchFilterBar>
  </div>
</template>
