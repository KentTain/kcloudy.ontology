<script lang="ts" setup>
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";

import { metadataClient } from "@/ontology/api/om";
import AssetManager from "@/ontology/components/om/asset-manager/AssetManager.vue";
import { exploreAssetEntityTypes } from "@/ontology/components/om/asset-manager/asset-manager-config";
import type {
  AssetQuery,
  AssetRecord,
} from "@/ontology/components/om/asset-manager/asset-manager-types";
import { assetToEntityReference } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import {
  DATA_ASSET_FILTER_FIELDS,
  mergeSearchQueryFilters,
  type SearchAggregations,
  type SearchFilterField,
} from "@/ontology/components/om/search";
import {
  buildGlossaryTermAssetQueryFilter,
  GLOSSARY_TERM_ASSET_SEARCH_INDEX,
} from "./glossary-term-detail-types";

const props = defineProps<{
  refreshKey?: number;
  termId?: string;
  termFqn: string;
}>();

const emit = defineEmits<{
  assetCountChange: [count: number | undefined];
  error: [error: unknown];
}>();

const managerRef = ref<InstanceType<typeof AssetManager>>();
const filterFields = ref<SearchFilterField[]>(
  DATA_ASSET_FILTER_FIELDS.map((field) => ({ ...field, value: [] }))
);
const filterAggregations = ref<SearchAggregations>();
const quickFilterQuery = ref<Record<string, unknown>>();
const filterSearchText = ref("");
let aggregationRequestId = 0;

const termQueryFilter = computed(() => buildGlossaryTermAssetQueryFilter(props.termFqn));
const termFilterRecord = computed(() => termQueryFilter.value as Record<string, unknown>);
const combinedQueryFilter = computed(() =>
  mergeSearchQueryFilters(termFilterRecord.value, quickFilterQuery.value)
);
const query = computed<AssetQuery>(() => ({
  rawQueryFilter: termQueryFilter.value,
  searchIndex: GLOSSARY_TERM_ASSET_SEARCH_INDEX,
}));

async function loadFilterAggregations() {
  const requestId = ++aggregationRequestId;
  if (!props.termFqn) {
    filterAggregations.value = undefined;
    return;
  }

  try {
    const response = await metadataClient.api.search.query({
      fetchSource: false,
      index: GLOSSARY_TERM_ASSET_SEARCH_INDEX,
      query: filterSearchText.value,
      queryFilter: combinedQueryFilter.value,
      size: 0,
      trackTotalHits: true,
    });
    if (requestId === aggregationRequestId) {
      filterAggregations.value = response.aggregations as SearchAggregations;
    }
  } catch (error) {
    if (requestId === aggregationRequestId) {
      filterAggregations.value = undefined;
    }
    emit("error", error);
  }
}

function handleFilterQueryChange(queryFilter: Record<string, unknown> | undefined) {
  quickFilterQuery.value = queryFilter;
  void loadFilterAggregations();
}

function handleQueryChange(assetQuery: AssetQuery) {
  const nextSearchText = assetQuery.keyword?.trim() ?? "";
  if (filterSearchText.value !== nextSearchText) {
    filterSearchText.value = nextSearchText;
    void loadFilterAggregations();
  }
}

function handleLoaded(_assets: AssetRecord[], total: number) {
  emit("assetCountChange", total);
}

async function removeAsset(asset: AssetRecord) {
  if (!props.termId) {
    emit("error", new Error("术语标识缺失，无法移除资产"));
    return;
  }

  try {
    await metadataClient.api.glossary.removeAssetsFromGlossaryTerm(props.termId, [
      assetToEntityReference(asset),
    ]);
    toast.success("资产已从术语移除");
    await managerRef.value?.refresh(true);
    await loadFilterAggregations();
  } catch (error) {
    emit("error", error);
  }
}

watch(
  () => props.termFqn,
  (nextFqn, previousFqn) => {
    filterFields.value = DATA_ASSET_FILTER_FIELDS.map((field) => ({ ...field, value: [] }));
    quickFilterQuery.value = undefined;
    filterSearchText.value = "";
    if (previousFqn !== undefined && nextFqn !== previousFqn) {
      emit("assetCountChange", undefined);
    }
    void loadFilterAggregations();
    void managerRef.value?.refresh(true);
  },
  { immediate: true }
);

watch(
  () => props.refreshKey,
  (next, previous) => {
    if (next !== undefined && previous !== undefined && next !== previous) {
      void loadFilterAggregations();
      void managerRef.value?.refresh(true);
    }
  }
);

defineExpose({ refresh: (firstPage = false) => managerRef.value?.refresh(firstPage) });

void [
  AssetManager,
  emit,
  exploreAssetEntityTypes,
  filterAggregations,
  filterFields,
  filterSearchText,
  handleFilterQueryChange,
  handleLoaded,
  handleQueryChange,
  managerRef,
  query,
  removeAsset,
  termFilterRecord,
];
</script>

<template>
  <section class="flex h-[calc(100dvh-14.5rem)] min-h-96 flex-col overflow-hidden">
    <AssetManager
      context="glossary-assets"
      filter-index="all"
      ref="managerRef"
      v-model:filter-value="filterFields"
      :default-entity-types="exploreAssetEntityTypes"
      :filter-aggregations="filterAggregations"
      :filter-default-query-filter="termFilterRecord"
      :filter-default-visible-field-keys="[]"
      :filter-fields="filterFields"
      :filter-search-text="filterSearchText"
      :query="query"
      :show-detail-action="true"
      :show-edit-action="false"
      :show-remove-action="true"
      @error="emit('error', $event)"
      @filter-query-change="handleFilterQueryChange"
      @loaded="handleLoaded"
      @query-change="handleQueryChange"
      @remove="removeAsset" />
  </section>
</template>
