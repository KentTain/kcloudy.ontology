<script lang="ts" setup>
import { useDebounceFn } from "@vueuse/core";
import { Loader2Icon, PlusIcon } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import { type DataProduct, metadataClient, type SearchAggregations } from "@/ontology/api/om";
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
  type SearchFilterField,
} from "@/ontology/components/om/search";
import { buildDataProductAssetRelationFilter } from "./data-product-detail-types";

const props = defineProps<{
  canEdit: boolean;
  dataProduct: DataProduct;
  dataProductFqn: string;
  refreshKey?: number;
}>();

const emit = defineEmits<{
  add: [];
  "count-change": [count: number];
  error: [error: unknown];
  refresh: [];
}>();

const managerRef = ref<InstanceType<typeof AssetManager>>();
const filterFields = ref<SearchFilterField[]>(
  DATA_ASSET_FILTER_FIELDS.map((field) => ({ ...field, value: [] }))
);
const filterAggregations = ref<SearchAggregations>();
const quickFilterQuery = ref<Record<string, unknown>>();
const filterSearchText = ref("");
const loading = ref(false);
let aggregationController: AbortController | undefined;
let aggregationRequestId = 0;

const relationFilter = computed(() => buildDataProductAssetRelationFilter(props.dataProductFqn));
const relationFilterRecord = computed(() => relationFilter.value as Record<string, unknown>);
const combinedFilter = computed(() =>
  mergeSearchQueryFilters(relationFilterRecord.value as never, quickFilterQuery.value)
);
const query = computed<AssetQuery>(() => ({
  rawQueryFilter: relationFilter.value,
  searchIndex: "all",
}));

const refreshFilterAggregations = useDebounceFn(async () => {
  const requestId = ++aggregationRequestId;
  aggregationController?.abort();
  if (!props.dataProductFqn) {
    filterAggregations.value = undefined;
    return;
  }

  const controller = new AbortController();
  aggregationController = controller;
  try {
    const response = await metadataClient.api.search.query(
      {
        fetchSource: false,
        index: "all",
        query: filterSearchText.value,
        queryFilter: combinedFilter.value,
        size: 0,
        trackTotalHits: true,
      },
      { signal: controller.signal }
    );
    if (requestId === aggregationRequestId && !controller.signal.aborted) {
      filterAggregations.value = response.aggregations as SearchAggregations;
    }
  } catch (error) {
    if (requestId === aggregationRequestId && !isAbortError(error)) {
      filterAggregations.value = undefined;
      emit("error", error);
    }
  }
}, 150);

function handleFilterQueryChange(queryFilter: Record<string, unknown> | undefined) {
  quickFilterQuery.value = queryFilter;
  void refreshFilterAggregations();
}

function handleQueryChange(assetQuery: AssetQuery) {
  const nextValue = assetQuery.keyword?.trim() ?? "";
  if (nextValue === filterSearchText.value) {
    return;
  }
  filterSearchText.value = nextValue;
  void refreshFilterAggregations();
}

function handleLoaded(_assets: AssetRecord[], total: number) {
  emit("count-change", total);
}

async function removeAsset(asset: AssetRecord) {
  if (!props.canEdit || !props.dataProductFqn) {
    return;
  }

  loading.value = true;
  try {
    await metadataClient.api.dataProduct.removeAssetsFromDataProduct(props.dataProductFqn, {
      assets: [assetToEntityReference(asset)],
    });
    toast.success("资产已从数据产品移除");
    await managerRef.value?.refresh();
    await refreshFilterAggregations();
    emit("refresh");
  } catch (error) {
    emit("error", error);
    toast.error(error instanceof Error ? error.message : "移除资产失败");
  } finally {
    loading.value = false;
  }
}

function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}

watch(
  () => [props.dataProductFqn, props.refreshKey] as const,
  () => {
    filterFields.value = DATA_ASSET_FILTER_FIELDS.map((field) => ({
      ...field,
      value: [],
    }));
    quickFilterQuery.value = undefined;
    filterSearchText.value = "";
    void refreshFilterAggregations();
    void managerRef.value?.refresh(true);
  },
  { immediate: true }
);

onBeforeUnmount(() => {
  aggregationController?.abort();
});

defineExpose({
  refresh: (firstPage = false) => managerRef.value?.refresh(firstPage),
});

void [
  AssetManager,
  Button,
  Loader2Icon,
  PlusIcon,
  emit,
  exploreAssetEntityTypes,
  handleFilterQueryChange,
  handleLoaded,
  handleQueryChange,
  isAbortError,
  query,
  removeAsset,
];
</script>

<template>
  <section class="flex h-full min-h-0 flex-1 flex-col overflow-hidden pb-4">
    <div class="mb-3 flex shrink-0 flex-wrap items-center justify-between gap-3 px-1">
      <div>
        <h3 class="text-sm font-semibold">资产</h3>
        <p class="text-xs text-muted-foreground">当前数据产品关联的元数据资产</p>
      </div>
      <Button size="sm" type="button" :disabled="!canEdit || loading || !dataProductFqn" @click="emit('add')">
        <PlusIcon class="size-4" />
        添加资产
      </Button>
    </div>

    <div class="pointer-events-none absolute sr-only" v-if="loading">
      <Loader2Icon class="size-4 animate-spin" />
    </div>

    <div class="min-h-0 flex-1 overflow-hidden">
      <AssetManager
        context="data-product-assets"
        filter-index="all"
        ref="managerRef"
        v-model:filter-value="filterFields"
        :default-entity-types="exploreAssetEntityTypes"
        :filter-aggregations="filterAggregations"
        :filter-default-query-filter="relationFilterRecord"
        :filter-fields="filterFields"
        :filter-search-text="filterSearchText"
        :query="query"
        :readonly="!canEdit"
        :show-detail-action="true"
        :show-edit-action="false"
        :show-remove-action="canEdit"
        @error="emit('error', $event)"
        @filter-query-change="handleFilterQueryChange"
        @loaded="handleLoaded"
        @query-change="handleQueryChange"
        @remove="removeAsset" />
    </div>
  </section>
</template>
