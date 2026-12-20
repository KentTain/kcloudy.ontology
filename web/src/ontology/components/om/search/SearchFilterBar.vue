<script lang="ts" setup>
import { computed } from "vue";

import { Button } from "@/components/ui/button";
import SearchFilterDropdown from "./SearchFilterDropdown.vue";
import type {
  SearchAggregations,
  SearchFilterField,
  SearchFilterOption,
} from "./search-filter.types";
import { getQuickFilterQuery, mergeSearchQueryFilters } from "./search-filter-utils";

const props = withDefaults(
  defineProps<{
    aggregations?: SearchAggregations;
    defaultQueryFilter?: Record<string, unknown>;
    deleted?: boolean;
    disabled?: boolean;
    fields: SearchFilterField[];
    fieldsWithNullValues?: string[];
    independent?: boolean;
    index: string | string[];
    modelValue?: SearchFilterField[];
    optionPageSize?: number;
    searchText?: string;
    showClearAll?: boolean;
    showSelectedCounts?: boolean;
  }>(),
  {
    fieldsWithNullValues: () => [],
    modelValue: () => [],
    showClearAll: true,
  }
);

const emit = defineEmits<{
  change: [field: SearchFilterField, fields: SearchFilterField[]];
  "query-filter-change": [queryFilter: Record<string, unknown> | undefined];
  "update:modelValue": [fields: SearchFilterField[]];
}>();

const selectedByKey = computed(() => {
  const map = new Map<string, SearchFilterOption[]>();
  for (const field of props.modelValue) {
    map.set(field.key, field.value ?? []);
  }

  return map;
});

const fieldsWithValue = computed(() =>
  props.fields.map((field) => ({
    ...field,
    value: selectedByKey.value.get(field.key) ?? field.value ?? [],
  }))
);
const activeCount = computed(() =>
  fieldsWithValue.value.reduce((total, field) => total + (field.value?.length ?? 0), 0)
);
const quickFilterQuery = computed(() => getQuickFilterQuery(fieldsWithValue.value));
const combinedQueryFilter = computed(() =>
  mergeSearchQueryFilters(props.defaultQueryFilter, quickFilterQuery.value)
);

function handleFieldChange(field: SearchFilterField, value: SearchFilterOption[]) {
  const nextField = { ...field, value };
  const nextFields = props.fields.map((item) =>
    item.key === field.key
      ? nextField
      : {
          ...item,
          value: selectedByKey.value.get(item.key) ?? item.value ?? [],
        }
  );

  emit("update:modelValue", nextFields);
  emit("change", nextField, nextFields);
  emit("query-filter-change", getQuickFilterQuery(nextFields));
}

function clearAll() {
  const nextFields = props.fields.map((field) => ({ ...field, value: [] }));
  emit("update:modelValue", nextFields);
  emit("query-filter-change", undefined);
}

defineExpose({
  clearAll,
  getQueryFilter: () => quickFilterQuery.value,
});
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <SearchFilterDropdown
      v-for="field in fieldsWithValue"
      :key="field.key"
      :aggregations="aggregations"
      :default-query-filter="combinedQueryFilter"
      :deleted="deleted"
      :disabled="disabled"
      :field="field"
      :has-null-option="fieldsWithNullValues.includes(field.key)"
      :hide-counts="field.hideCounts"
      :hide-search-bar="field.hideSearchBar"
      :independent="independent"
      :index="index"
      :option-page-size="optionPageSize"
      :search-text="searchText"
      :selected-keys="field.value ?? []"
      :show-selected-counts="showSelectedCounts"
      :single-select="field.singleSelect"
      @change="handleFieldChange" />

    <slot />

    <Button class="h-8 px-2 text-muted-foreground" size="sm" type="button" variant="ghost" v-if="showClearAll && activeCount > 0" @click="clearAll">
      清空筛选
    </Button>
  </div>
</template>
