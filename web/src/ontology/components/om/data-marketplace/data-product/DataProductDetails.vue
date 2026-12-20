<script lang="ts" setup>
import type { DataProduct } from "@/ontology/api/om";
import DataProductDetailHeader from "./DataProductDetailHeader.vue";
import DataProductDetailTabs from "./DataProductDetailTabs.vue";
import type {
  DataProductDetailPermissions,
  DataProductDetailTab,
} from "./data-product-detail-types";

withDefaults(
  defineProps<{
    activeTab: DataProductDetailTab;
    assetCount?: number;
    dataProduct: DataProduct;
    deleting?: boolean;
    feedCount?: number;
    inputPortsCount?: number;
    loading?: boolean;
    outputPortsCount?: number;
    permissions: DataProductDetailPermissions;
    /** 列表合并页内嵌时提供侧栏开合入口（收起后仍可展开） */
    showSidebarToggle?: boolean;
    sideBarOpen?: boolean;
  }>(),
  {
    assetCount: 0,
    deleting: false,
    feedCount: 0,
    inputPortsCount: 0,
    loading: false,
    outputPortsCount: 0,
  }
);

const emit = defineEmits<{
  addAsset: [];
  announcement: [];
  delete: [];
  edit: [];
  "toggle-sidebar": [];
  "update:activeTab": [value: DataProductDetailTab];
}>();

void [DataProductDetailHeader, DataProductDetailTabs, emit];
</script>

<template>
  <div class="flex min-h-0 flex-1 flex-col gap-4">
    <DataProductDetailHeader
      :data-product="dataProduct"
      :deleting="deleting"
      :loading="loading"
      :permissions="permissions"
      :show-sidebar-toggle="showSidebarToggle"
      :side-bar-open="sideBarOpen"
      @add-asset="emit('addAsset')"
      @announcement="emit('announcement')"
      @delete="emit('delete')"
      @edit="emit('edit')"
      @toggle-sidebar="emit('toggle-sidebar')" />

    <DataProductDetailTabs
      :asset-count="assetCount"
      :feed-count="feedCount"
      :input-ports-count="inputPortsCount"
      :model-value="activeTab"
      :output-ports-count="outputPortsCount"
      :permissions="permissions"
      @update:model-value="emit('update:activeTab', $event)">
      <template #overview><slot name="overview" /></template>
      <template #activity-feed><slot name="activity-feed" /></template>
      <template #input-output-ports><slot name="input-output-ports" /></template>
      <template #assets><slot name="assets" /></template>
      <template #contract><slot name="contract" /></template>
      <template #custom-properties><slot name="custom-properties" /></template>
    </DataProductDetailTabs>
  </div>
</template>
