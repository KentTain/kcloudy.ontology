<script lang="ts" setup>
import { CheckIcon, Loader2Icon, PlusIcon, SearchIcon } from "lucide-vue-next";
import { computed, nextTick, ref, shallowRef, watch } from "vue";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { metadataClient, type SearchQueryFilter } from "@/ontology/api/om";
import {
  DATA_ASSET_FILTER_FIELDS,
  mergeSearchQueryFilters,
  type SearchAggregations,
  type SearchFilterField,
  SearchFilterFieldPickerBar,
} from "@/ontology/components/om/search";
import AssetSelectionTable from "./AssetSelectionTable.vue";
import type { AssetRecord } from "./asset-manager-types";
import { buildAssetSelectionQueryFilter, normalizeAssetRecord } from "./asset-manager-utils";

const props = withDefaults(
  defineProps<{
    excludedEntityTypes?: readonly string[];
    excludeTagFqn?: string;
    open: boolean;
    queryFilter?: SearchQueryFilter;
    searchIndex?: string;
    submitting?: boolean;
    title?: string;
  }>(),
  {
    searchIndex: "all",
    submitting: false,
    title: "添加资产",
  }
);

const emit = defineEmits<{
  "update:open": [value: boolean];
  submit: [assets: AssetRecord[]];
}>();

const DEFAULT_VISIBLE_FILTER_FIELD_KEYS = ["entityType.keyword", "tags.tagFQN"];

const keyword = ref("");
const filterFields = ref(createFilterFields());
const filterAggregations = ref<SearchAggregations>();
const quickFilterQuery = ref<Record<string, unknown>>();
const selectedAssetMap = shallowRef(new Map<string, AssetRecord>());
const assetSelectionTableRef = ref<InstanceType<typeof AssetSelectionTable>>();
const aggregationController = ref<AbortController>();
let aggregationRequestId = 0;

const baseQueryFilter = computed<Record<string, unknown>>(
  () =>
    buildAssetSelectionQueryFilter(props.excludeTagFqn, props.excludedEntityTypes) as Record<
      string,
      unknown
    >
);
const combinedQueryFilter = computed(() =>
  mergeSearchQueryFilters(
    baseQueryFilter.value,
    props.queryFilter as Record<string, unknown> | undefined,
    quickFilterQuery.value
  )
);
const selectedCount = computed(() => selectedAssetMap.value.size);

watch(
  () => props.open,
  (open) => {
    if (open) {
      resetState();
      void loadFilterAggregations();
      return;
    }
    aggregationController.value?.abort();
  },
  { immediate: true }
);

watch(
  [() => props.excludeTagFqn, () => props.excludedEntityTypes, () => props.queryFilter],
  () => {
    if (!props.open) {
      return;
    }
    void refreshTable(true);
    void loadFilterAggregations();
  },
  { deep: true }
);

function createFilterFields(): SearchFilterField[] {
  return DATA_ASSET_FILTER_FIELDS.map((field) => ({
    ...field,
    value: [],
  }));
}

function resetState() {
  keyword.value = "";
  filterFields.value = createFilterFields();
  filterAggregations.value = undefined;
  quickFilterQuery.value = undefined;
  selectedAssetMap.value = new Map();
}

async function fetchAssets(page: number, pageSize: number, signal: AbortSignal) {
  try {
    const response = await metadataClient.api.explore.search(
      {
        deleted: false,
        index: props.searchIndex,
        page,
        query: keyword.value.trim(),
        queryFilter: combinedQueryFilter.value as SearchQueryFilter,
        size: pageSize,
        trackTotalHits: true,
      },
      { signal }
    );

    return {
      items: response.hits.hits.map((hit) =>
        normalizeAssetRecord({
          ...hit._source,
          id: hit._source.id ?? hit._id,
        })
      ),
      page,
      pageSize,
      total: response.hits.total.value,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "可选资产加载失败");
    }
    throw error;
  }
}

async function loadFilterAggregations() {
  if (!props.open) {
    return;
  }

  aggregationController.value?.abort();
  const controller = new AbortController();
  aggregationController.value = controller;
  const requestId = ++aggregationRequestId;

  try {
    const response = await metadataClient.api.search.query(
      {
        fetchSource: false,
        index: props.searchIndex,
        query: keyword.value.trim(),
        queryFilter: combinedQueryFilter.value as Record<string, unknown>,
        size: 0,
        trackTotalHits: true,
      },
      { signal: controller.signal }
    );
    if (requestId === aggregationRequestId) {
      filterAggregations.value = response.aggregations;
    }
  } catch (error) {
    if (!isAbortError(error) && requestId === aggregationRequestId) {
      filterAggregations.value = undefined;
    }
  }
}

async function refreshTable(firstPage = true) {
  await nextTick();
  if (!props.open) {
    return;
  }

  try {
    await assetSelectionTableRef.value?.refresh(firstPage);
  } catch {
    return;
  }
}

function handleFilterQueryChange(queryFilter: Record<string, unknown> | undefined) {
  quickFilterQuery.value = queryFilter;
  void refreshTable(true);
  void loadFilterAggregations();
}

/** 搜索按钮/回车触发：按当前关键词统一刷新表格与筛选聚合 */
function handleSearch() {
  void refreshTable(true);
  void loadFilterAggregations();
}

function handleOpenChange(value: boolean) {
  emit("update:open", value);
}

function submitSelection() {
  if (props.submitting || selectedAssetMap.value.size === 0) {
    return;
  }
  emit("submit", [...selectedAssetMap.value.values()]);
}

function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}

void [
  AssetSelectionTable,
  Button,
  CheckIcon,
  DATA_ASSET_FILTER_FIELDS,
  DEFAULT_VISIBLE_FILTER_FIELD_KEYS,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  Input,
  Loader2Icon,
  PlusIcon,
  SearchFilterFieldPickerBar,
  SearchIcon,
  baseQueryFilter,
  combinedQueryFilter,
  fetchAssets,
  filterAggregations,
  filterFields,
  handleFilterQueryChange,
  handleOpenChange,
  handleSearch,
  keyword,
  selectedCount,
  submitSelection,
];
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex h-[86vh] max-w-5xl flex-col gap-0 overflow-hidden p-0 sm:max-w-5xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription class="sr-only">选择要添加的资产。</DialogDescription>
      </DialogHeader>

      <div class="flex min-h-0 flex-1 flex-col gap-3 p-4 pb-0">
        <div class="flex shrink-0 flex-wrap items-center gap-2">
          <SearchFilterFieldPickerBar
            show-selected-counts
            :aggregations="filterAggregations"
            :default-query-filter="baseQueryFilter"
            :default-visible-field-keys="DEFAULT_VISIBLE_FILTER_FIELD_KEYS"
            :fields="filterFields"
            :index="searchIndex"
            :model-value="filterFields"
            :search-text="keyword"
            @query-filter-change="handleFilterQueryChange"
            @update:model-value="filterFields = $event" />
          <form class="flex min-w-60 flex-1 items-center gap-2" @submit.prevent="handleSearch">
            <div class="relative min-w-0 flex-1 sm:max-w-xs">
              <SearchIcon class="absolute top-2.5 left-2 size-4 text-muted-foreground" />
              <Input class="w-full pl-8" placeholder="搜索名称、描述" v-model="keyword" />
            </div>
            <Button type="submit" variant="outline"> 搜索 </Button>
          </form>
        </div>

        <div class="min-h-0 flex-1 overflow-hidden -mb-2">
          <AssetSelectionTable
            ref="assetSelectionTableRef"
            :active="open"
            :fetch-assets="fetchAssets"
            :selected-asset-map="selectedAssetMap"
            :selection-disabled="submitting"
            @update:selected-asset-map="selectedAssetMap = $event" />
        </div>
      </div>

      <DialogFooter class="m-0 shrink-0 justify-between border-t px-6 py-4">
        <div class="flex min-h-9 items-center gap-2 text-sm text-muted-foreground">
          <CheckIcon class="size-4 text-primary" v-if="selectedCount > 0" />
          <span v-if="selectedCount > 0">已选择 {{ selectedCount }} 个资产</span>
        </div>
        <div class="flex items-center gap-2">
          <Button type="button" variant="outline" :disabled="submitting" @click="handleOpenChange(false)"> 取消 </Button>
          <Button type="button" :disabled="selectedCount === 0 || submitting" @click="submitSelection">
            <Loader2Icon class="size-4 animate-spin" v-if="submitting" />
            <PlusIcon class="size-4" v-else />
            确定
          </Button>
        </div>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
