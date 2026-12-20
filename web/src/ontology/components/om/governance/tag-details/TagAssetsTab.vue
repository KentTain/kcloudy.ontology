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
import { buildTagAssetQueryFilter, TAG_ASSET_SEARCH_INDEX } from "./tag-detail-types";

const props = defineProps<{
  refreshKey?: number;
  tagId?: string;
  tagFqn: string;
}>();

const emit = defineEmits<{
  assetCountChange: [count: number | undefined];
  error: [error: unknown];
}>();

const defaultVisibleFilterFieldKeys: string[] = [];

const managerRef = ref<InstanceType<typeof AssetManager>>();
const filterFields = ref<SearchFilterField[]>(
  DATA_ASSET_FILTER_FIELDS.map((field) => ({ ...field, value: [] }))
);
const filterAggregations = ref<SearchAggregations>();
const quickFilterQuery = ref<Record<string, unknown>>();
const filterSearchText = ref("");
let aggregationRequestId = 0;

const tagQueryFilter = computed(() => buildTagAssetQueryFilter(props.tagFqn));
const tagFilterRecord = computed(() => tagQueryFilter.value as Record<string, unknown>);
const combinedQueryFilter = computed(() =>
  mergeSearchQueryFilters(tagFilterRecord.value, quickFilterQuery.value)
);
const query = computed<AssetQuery>(() => ({
  rawQueryFilter: tagQueryFilter.value,
  searchIndex: TAG_ASSET_SEARCH_INDEX,
}));

async function loadFilterAggregations() {
  const requestId = ++aggregationRequestId;
  if (!props.tagFqn) {
    filterAggregations.value = undefined;
    return;
  }

  try {
    const response = await metadataClient.api.search.query({
      fetchSource: false,
      index: TAG_ASSET_SEARCH_INDEX,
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
  if (!props.tagId) {
    emit("error", new Error("标签标识缺失，无法移除资产"));
    return;
  }

  try {
    await metadataClient.api.categories.removeAssetsFromTag(props.tagId, [
      assetToEntityReference(asset),
    ]);
    toast.success("资产已从标签移除");
    await managerRef.value?.refresh(true);
    await loadFilterAggregations();
  } catch (error) {
    emit("error", error);
  }
}

void [
  AssetManager,
  defaultVisibleFilterFieldKeys,
  exploreAssetEntityTypes,
  filterAggregations,
  filterFields,
  filterSearchText,
  handleFilterQueryChange,
  handleLoaded,
  handleQueryChange,
  removeAsset,
  tagFilterRecord,
  tagQueryFilter,
  query,
];

watch(
  () => props.tagFqn,
  (nextTagFqn, previousTagFqn) => {
    filterFields.value = DATA_ASSET_FILTER_FIELDS.map((field) => ({
      ...field,
      value: [],
    }));
    quickFilterQuery.value = undefined;
    filterSearchText.value = "";
    if (previousTagFqn !== undefined && nextTagFqn !== previousTagFqn) {
      emit("assetCountChange", undefined);
    }
    void loadFilterAggregations();
    void managerRef.value?.refresh(true);
  },
  { immediate: true }
);

watch(
  () => props.refreshKey,
  (nextRefreshKey, previousRefreshKey) => {
    if (
      nextRefreshKey === undefined ||
      previousRefreshKey === undefined ||
      nextRefreshKey === previousRefreshKey
    ) {
      return;
    }
    void loadFilterAggregations();
    void managerRef.value?.refresh(true);
  }
);

defineExpose({
  refresh: (firstPage = false) => managerRef.value?.refresh(firstPage),
});
</script>

<template>
  <section class="flex h-[calc(100dvh-14.5rem)] min-h-0 flex-col overflow-hidden">
    <AssetManager
      context="tag-assets"
      filter-index="all"
      ref="managerRef"
      v-model:filter-value="filterFields"
      :default-entity-types="exploreAssetEntityTypes"
      :filter-aggregations="filterAggregations"
      :filter-default-query-filter="tagFilterRecord"
      :filter-default-visible-field-keys="defaultVisibleFilterFieldKeys"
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
