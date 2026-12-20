<script lang="ts" setup>
import { useDebounceFn } from "@vueuse/core";
import { computed, nextTick, ref, watch } from "vue";

import {
  mergeSearchQueryFilters,
  type SearchAggregations,
  type SearchFilterField,
  SearchFilterFieldPickerBar,
} from "@/ontology/components/om/search";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import AssetEditDialog from "./AssetEditDialog.vue";
import AssetListToolbar from "./AssetListToolbar.vue";
import AssetTableComponent from "./AssetTable.vue";
import { exploreAssetEntityTypes } from "./asset-manager-config";
import type {
  AssetColumnVisibility,
  AssetEntityType,
  AssetManagerContext,
  AssetMetadataEditValues,
  AssetQuery,
  AssetRecord,
  AssetSelectionMode,
} from "./asset-manager-types";
import { useAssetManager } from "./use-asset-manager";

const props = withDefaults(
  defineProps<{
    context?: AssetManagerContext;
    defaultColumnVisibility?: AssetColumnVisibility;
    defaultEntityTypes?: AssetEntityType[];
    filterAggregations?: SearchAggregations;
    filterDefaultQueryFilter?: Record<string, unknown>;
    filterDefaultVisibleFieldKeys?: string[];
    filterFields?: SearchFilterField[];
    filterFieldsWithNullValues?: string[];
    filterIndex?: string | string[];
    filterOptionPageSize?: number;
    filterSearchText?: string;
    filterValue?: SearchFilterField[];
    filterVisibleFieldKeys?: string[];
    iconClass?: (asset: AssetRecord) => string | undefined;
    initialSelectedIds?: string[];
    query?: AssetQuery;
    readonly?: boolean;
    selectionMode?: AssetSelectionMode;
    showDetailAction?: boolean;
    showEditAction?: boolean;
    showAdvancedFilters?: boolean;
    showFilters?: boolean;
    showRemoveAction?: boolean;
    showSearch?: boolean;
    showToolbar?: boolean;
  }>(),
  {
    context: "explore",
    defaultColumnVisibility: () => ({
      certification: false,
      description: true,
      domains: true,
      glossaryTerms: true,
      owners: true,
      service: false,
      tags: false,
      type: true,
    }),
    defaultEntityTypes: () => exploreAssetEntityTypes,
    filterDefaultVisibleFieldKeys: () => [],
    filterFields: () => [],
    filterFieldsWithNullValues: () => [],
    filterValue: () => [],
    initialSelectedIds: () => [],
    readonly: false,
    selectionMode: "none",
    showAdvancedFilters: true,
    showDetailAction: true,
    showEditAction: true,
    showFilters: true,
    showRemoveAction: false,
    showSearch: true,
    showToolbar: true,
  }
);

const emit = defineEmits<{
  detail: [asset: AssetRecord];
  edit: [asset: AssetRecord];
  error: [error: unknown];
  "filter-query-change": [queryFilter: Record<string, unknown> | undefined];
  loaded: [assets: AssetRecord[], total: number];
  "query-change": [query: AssetQuery];
  remove: [asset: AssetRecord];
  "row-click": [asset: AssetRecord];
  "selection-change": [assets: AssetRecord[]];
  "update:filterValue": [fields: SearchFilterField[]];
  "update:filterVisibleFieldKeys": [fieldKeys: string[]];
  updated: [asset: AssetRecord];
}>();

const localFilterQuery = ref<Record<string, unknown>>();
const columnVisibility = ref<AssetColumnVisibility>({ ...props.defaultColumnVisibility });
const manager = useAssetManager({
  defaultEntityTypes: props.defaultEntityTypes,
  query: () => {
    const externalQuery = props.query ?? {};
    const rawQueryFilter = mergeSearchQueryFilters(
      externalQuery.rawQueryFilter as Record<string, unknown> | undefined,
      localFilterQuery.value
    ) as AssetQuery["rawQueryFilter"];

    return {
      ...externalQuery,
      rawQueryFilter,
    };
  },
});
const messageBox = useMessageBox();
const assetTableComponent = AssetTableComponent;
const tableRef = ref<InstanceType<typeof AssetTableComponent>>();
const editOpen = ref(false);
const editingAsset = ref<AssetRecord>();
const selectedIds = ref(new Set(props.initialSelectedIds));
const selectedAssets = ref(new Map<string, AssetRecord>());

const hasAdvancedFilters = computed(
  () => props.showAdvancedFilters && props.showFilters && props.filterFields.length > 0
);
const resolvedFilterIndex = computed(
  () => props.filterIndex ?? props.query?.searchIndex ?? "dataAsset"
);
const resolvedFilterDefaultQueryFilter = computed(
  () =>
    props.filterDefaultQueryFilter ??
    (props.query?.rawQueryFilter as Record<string, unknown> | undefined)
);

watch(
  () => props.query,
  () => {
    emit("query-change", manager.query.value);
    void refreshActive(true);
  },
  { deep: true }
);

const refreshForLocalQueryChange = useDebounceFn(() => {
  emit("query-change", manager.query.value);
  void refreshActive(true);
}, 250);

watch(
  [
    manager.keyword,
    manager.selectedEntityType,
    manager.includeDeleted,
    manager.sortField,
    manager.sortOrder,
  ],
  refreshForLocalQueryChange
);

function onLoaded(assets: AssetRecord[], total: number) {
  manager.rememberAssets(assets);
  for (const asset of assets) {
    if (selectedIds.value.has(asset.id)) {
      selectedAssets.value.set(asset.id, asset);
    }
  }
  emit("selection-change", [...selectedAssets.value.values()]);
  emit("loaded", assets, total);
}

async function refreshActive(firstPage = false) {
  await nextTick();
  try {
    await tableRef.value?.refresh(firstPage);
  } catch (error) {
    emit("error", error);
  }
}

async function handleAdvancedFilterQueryChange(queryFilter: Record<string, unknown> | undefined) {
  localFilterQuery.value = queryFilter;
  emit("filter-query-change", queryFilter);
  await refreshActive(true);
}

function openEdit(asset: AssetRecord) {
  emit("edit", asset);
  if (props.readonly || !props.showEditAction) {
    return;
  }
  editingAsset.value = asset;
  editOpen.value = true;
}

async function saveMetadata(asset: AssetRecord, values: AssetMetadataEditValues) {
  try {
    const updated = await manager.saveMetadata(asset.id, values);
    tableRef.value?.updateAsset(updated);
    editingAsset.value = updated;
    editOpen.value = false;
    emit("updated", updated);
  } catch (error) {
    emit("error", error);
  }
}

function requestRemove(asset: AssetRecord) {
  if (props.readonly || !props.showRemoveAction) {
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action === "confirm") {
        emit("remove", asset);
      }
      done();
    },
    confirmText: "移除",
    content: `确定从当前上下文移除「${asset.displayName || asset.name || asset.fullyQualifiedName}」吗？不会删除资产本身。`,
    title: "移除资产关联",
    type: "warning",
  });
}

defineExpose({
  refresh: refreshActive,
});

void [
  AssetEditDialog,
  AssetListToolbar,
  SearchFilterFieldPickerBar,
  assetTableComponent,
  handleAdvancedFilterQueryChange,
  hasAdvancedFilters,
  onLoaded,
  openEdit,
  requestRemove,
  resolvedFilterDefaultQueryFilter,
  resolvedFilterIndex,
  saveMetadata,
];
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-3 overflow-hidden">
    <div class="flex items-center gap-2 w-full">
      <SearchFilterFieldPickerBar
        show-selected-counts
        v-if="hasAdvancedFilters"
        :aggregations="filterAggregations"
        :default-query-filter="resolvedFilterDefaultQueryFilter"
        :default-visible-field-keys="filterDefaultVisibleFieldKeys"
        :deleted="manager.includeDeleted.value"
        :fields="filterFields"
        :fields-with-null-values="filterFieldsWithNullValues"
        :index="resolvedFilterIndex"
        :model-value="filterValue"
        :option-page-size="filterOptionPageSize"
        :search-text="filterSearchText ?? manager.keyword.value"
        :visible-field-keys="filterVisibleFieldKeys"
        @query-filter-change="handleAdvancedFilterQueryChange"
        @update:model-value="emit('update:filterValue', $event)"
        @update:visible-field-keys="emit('update:filterVisibleFieldKeys', $event)" />
      <AssetListToolbar
        v-if="showToolbar"
        :allowed-entity-types="defaultEntityTypes"
        :column-visibility="columnVisibility"
        :entity-type="manager.selectedEntityType.value"
        :include-deleted="manager.includeDeleted.value"
        :keyword="manager.keyword.value"
        :show-filters="showFilters"
        :show-search="showSearch"
        :sort-field="manager.sortField.value"
        :sort-order="manager.sortOrder.value"
        @refresh="refreshActive(false)"
        @update:column-visibility="columnVisibility = $event"
        @update:entity-type="manager.selectedEntityType.value = $event"
        @update:include-deleted="manager.includeDeleted.value = $event"
        @update:keyword="manager.keyword.value = $event"
        @update:sort-field="manager.sortField.value = $event"
        @update:sort-order="manager.sortOrder.value = $event" />
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
      <component
        active
        :is="assetTableComponent"
        ref="tableRef"
        :column-visibility="columnVisibility"
        :fetch-assets="manager.fetchAssets"
        :icon-class="iconClass"
        :readonly="readonly"
        :show-detail-action="showDetailAction"
        :show-edit-action="showEditAction"
        :show-remove-action="showRemoveAction"
        @detail="emit('detail', $event)"
        @edit="openEdit"
        @loaded="onLoaded"
        @remove="requestRemove" />
    </div>

    <AssetEditDialog v-model:open="editOpen" :asset="editingAsset" :submitting="manager.saving.value" @save="saveMetadata" />
  </div>
</template>
