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
import { buildDomainScopedAssetFilter } from "./domain-utils";

const props = defineProps<{
  domainFqn: string;
  mode?: "split" | "standalone";
  refreshKey?: number;
}>();

const emit = defineEmits<{
  assetCountChange: [count: number | undefined];
  error: [error: unknown];
  refresh: [];
}>();

const DOMAIN_ASSET_SEARCH_INDEX = "all";
const managerRef = ref<InstanceType<typeof AssetManager>>();
const filterFields = ref<SearchFilterField[]>(createFilterFields());
const filterAggregations = ref<SearchAggregations>();
const quickFilterQuery = ref<Record<string, unknown>>();
const filterSearchText = ref("");
let aggregationRequestId = 0;

const domainQueryFilter = computed(() => buildDomainScopedAssetFilter(props.domainFqn));
const domainFilterRecord = computed(() => domainQueryFilter.value as Record<string, unknown>);
const combinedQueryFilter = computed(() =>
  mergeSearchQueryFilters(domainFilterRecord.value, quickFilterQuery.value)
);
const query = computed<AssetQuery>(() => ({
  rawQueryFilter: domainQueryFilter.value,
  searchIndex: DOMAIN_ASSET_SEARCH_INDEX,
}));
const sectionClass = computed(() => [
  "flex h-full min-h-96 flex-col overflow-hidden pb-4",
  props.mode === "standalone" ? "px-0" : "px-4",
]);

function createFilterFields() {
  return DATA_ASSET_FILTER_FIELDS.map((field) => ({ ...field, value: [] }));
}

async function loadFilterAggregations() {
  const requestId = ++aggregationRequestId;
  if (!props.domainFqn) {
    filterAggregations.value = undefined;
    return;
  }

  try {
    const response = await metadataClient.api.search.query({
      fetchSource: false,
      index: DOMAIN_ASSET_SEARCH_INDEX,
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
  if (filterSearchText.value === nextSearchText) {
    return;
  }
  filterSearchText.value = nextSearchText;
  void loadFilterAggregations();
}

function handleLoaded(_assets: AssetRecord[], total: number) {
  emit("assetCountChange", total);
}

async function removeAsset(asset: AssetRecord) {
  if (!props.domainFqn) {
    emit("error", new Error("域路径缺失，无法移除资产"));
    return;
  }

  try {
    await metadataClient.api.domain.removeAssetsFromDomain(props.domainFqn, {
      assets: [assetToEntityReference(asset)],
    });
    toast.success("资产已从域移除");
    await managerRef.value?.refresh(true);
    await loadFilterAggregations();
    emit("refresh");
  } catch (error) {
    emit("error", error);
  }
}

watch(
  () => props.domainFqn,
  (nextFqn, previousFqn) => {
    filterFields.value = createFilterFields();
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
</script>

<template>
  <section :class="sectionClass">
    <AssetManager
      context="domain-assets"
      filter-index="all"
      ref="managerRef"
      v-model:filter-value="filterFields"
      :default-entity-types="exploreAssetEntityTypes"
      :filter-aggregations="filterAggregations"
      :filter-default-query-filter="domainFilterRecord"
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
