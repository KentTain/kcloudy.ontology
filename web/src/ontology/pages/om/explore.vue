<script lang="ts" setup>
import { MenuIcon } from "lucide-vue-next";
import { AnimatePresence, Motion } from "motion-v";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { metadataClient } from "@/ontology/api/om";
import type { ExploreTreeNode } from "@/ontology/api/om/schemas";
import type { AssetQuery, AssetRecord } from "@/ontology/components/om/asset-manager";
import AssetManagerComponent from "@/ontology/components/om/asset-manager/AssetManager.vue";
import { getGovernanceAssetIconClass } from "@/ontology/components/om/asset-manager/asset-icon-utils";
import { getAssetDetailRoute } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import ExploreTree from "@/ontology/components/om/explore/ExploreTree.vue";
import {
  createSearchFilterField,
  DATA_ASSET_FILTER_FIELDS,
  getQuickFilterQuery,
  mergeSearchQueryFilters,
  type SearchAggregations,
  type SearchFilterField,
  type SearchTopHit,
} from "@/ontology/components/om/search";
import { useExploreData } from "@/ontology/composables/use-explore-data";
import { getEntityDetailConfig } from "@/ontology/config/entityDetailRegistry";

/**
 * 资产探索页（Alon 移植 · 垂直切片）。
 * 页面差异：definePage（文件路由）→ 显式路由表；资产详情入口接本项目
 * 通用实体详情兜底路由（F5 增强——专属详情页随批 1 落地后切换）。
 */
defineOptions({
  name: "OmExplorePage",
});

const { loadTree, loadTreeChildren, selectNode, selectedNode, treeError, treeLoading, treeNodes } =
  useExploreData();

const route = useRoute();
const router = useRouter();
const sideBarOpen = ref(true);
const quickFilterFields = ref<SearchFilterField[]>(
  DATA_ASSET_FILTER_FIELDS.map((field) => ({ ...field, value: [] }))
);
const quickFilterQuery = ref<Record<string, unknown>>();
const filterAggregations = ref<SearchAggregations>();
const topHit = ref<SearchTopHit | null>(null);
const assetManagerComponent = AssetManagerComponent;
const assetManagerRef = ref<InstanceType<typeof AssetManagerComponent>>();
const defaultVisibleFilterFieldKeys = ["entityType.keyword", "tags.tagFQN"];

const routeSearchKeyword = computed(
  () => getRouteQueryValue("search") || getRouteQueryValue("fqn")
);
const routeQueryFilter = computed(() => {
  const fields = [
    createRouteFilterField("serviceType", "serviceType"),
    createRouteFilterField("entityType", "entityType"),
    createRouteFilterField("domainFqn", "domains.fullyQualifiedName.keyword"),
  ].filter((field): field is SearchFilterField => Boolean(field));

  return getQuickFilterQuery(fields);
});

const baseQueryFilter = computed(() => {
  const fields =
    selectedNode.value?.meta.filterFields.map((field) =>
      createSearchFilterField(field.key, field.value)
    ) ?? [];

  return mergeSearchQueryFilters(getQuickFilterQuery(fields), routeQueryFilter.value);
});
const combinedQueryFilter = computed(() =>
  mergeSearchQueryFilters(baseQueryFilter.value, quickFilterQuery.value)
);
const assetQuery = computed<AssetQuery>(() => ({
  keyword: routeSearchKeyword.value || undefined,
  rawQueryFilter: baseQueryFilter.value,
  searchIndex: "dataAsset",
}));

function getRouteQueryValue(key: string) {
  const value = route.query[key];

  return Array.isArray(value) ? value[0] || "" : value || "";
}

function createRouteFilterField(queryKey: string, filterKey: string) {
  const value = getRouteQueryValue(queryKey).trim();

  return value ? createSearchFilterField(filterKey, value) : undefined;
}

async function refreshAll() {
  await loadTree();
  await loadFilterAggregations();
  await refreshAssets(true);
}

async function refreshAssets(firstPage = false) {
  await nextTick();
  await assetManagerRef.value?.refresh(firstPage);
}

/** 批1/批3/批6：已落地专属详情页的类型直跳；其余注册表类型走通用兜底（F5） */
const DEDICATED_DETAIL_TYPES = new Set([
  "table",
  "database",
  "databaseSchema",
  "apiCollection",
  "glossaryTerm",
  "tag",
  "metric",
  "domain",
  "dataProduct",
  "topic",
  "pipeline",
]);

function handleTopHitClick() {
  const source = topHit.value?._source;
  if (!source) {
    return;
  }
  handleAssetDetail(source as unknown as AssetRecord);
}

function handleAssetDetail(asset: AssetRecord) {
  if (DEDICATED_DETAIL_TYPES.has(asset.entityType)) {
    const detailRoute = getAssetDetailRoute(asset.entityType as unknown as AssetRecord);
    if (detailRoute) {
      void router.push(detailRoute);
      return;
    }
  }
  // 批 3/6 专属详情页落地后逐步并入 DEDICATED_DETAIL_TYPES；其余类型通用兜底
  if (getEntityDetailConfig(asset.entityType)) {
    void router.push(
      `/ontology/entities/${asset.entityType}/${encodeURIComponent(asset.fullyQualifiedName)}`
    );
    return;
  }
  toast.warning(`暂无${asset.fullyQualifiedName}的详情页`);
}

async function handleNodeSelect(node: ExploreTreeNode) {
  selectNode(node);
  await loadFilterAggregations();
  await refreshAssets(true);
}

async function handleQuickFilterChange(queryFilter: Record<string, unknown> | undefined) {
  quickFilterQuery.value = queryFilter;
  await loadFilterAggregations();
}

function handleMenuClick() {
  sideBarOpen.value = !sideBarOpen.value;
}

function assetIconClass(asset: AssetRecord) {
  return getGovernanceAssetIconClass(asset.entityType);
}

async function loadFilterAggregations() {
  const response = await metadataClient.api.search.query({
    fetchSource: false,
    includeTopHit: Boolean(routeSearchKeyword.value),
    index: "dataAsset",
    query: routeSearchKeyword.value || undefined,
    queryFilter: combinedQueryFilter.value,
    size: 0,
    trackTotalHits: true,
  });

  filterAggregations.value = response.aggregations as SearchAggregations;
  topHit.value = (response.topHit as SearchTopHit | undefined) ?? null;
}

onMounted(async () => {
  await refreshAll();
});

watch(
  () => [
    route.query.search,
    route.query.fqn,
    route.query.serviceType,
    route.query.entityType,
    route.query.domainFqn,
  ],
  () => {
    void loadFilterAggregations();
    void refreshAssets(true);
  }
);
</script>

<template>
  <main class="relative h-full overflow-hidden bg-muted/60">
    <div class="flex h-full min-h-0 overflow-hidden p-4">
      <AnimatePresence>
        <Motion
          as="div"
          class="h-full overflow-hidden"
          exit="close"
          :animate="sideBarOpen ? 'open' : 'closed'"
          :initial="false"
          :variants="{ closed: { width: 0 }, open: { width: 300 } }">
          <div class="flex h-full w-75 min-w-60">
            <ExploreTree
              :error="treeError"
              :load-children="loadTreeChildren"
              :loading="treeLoading"
              :nodes="treeNodes"
              :selected-node="selectedNode"
              @refresh="refreshAll"
              @select="handleNodeSelect" />
            <div class="w-4"></div>
          </div>
        </Motion>
      </AnimatePresence>

      <section class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg bg-white">
        <div class="shrink-0 bg-background/95 pt-4 pb-3 backdrop-blur px-3">
          <div class="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <div class="flex items-center gap-2">
                <MenuIcon class="size-5 cursor-pointer hover:text-primary" @click="handleMenuClick" />
                <h1 class="text-base font-semibold">资产列表</h1>
              </div>
              <button
                class="mt-2 inline-flex items-center gap-1.5 rounded-md border bg-muted/40 px-2.5 py-1 text-xs text-foreground hover:border-primary hover:text-primary"
                type="button"
                v-if="topHit && routeSearchKeyword"
                @click="handleTopHitClick">
                最佳匹配：
                <span class="font-medium">{{ (topHit._source?.displayName as string) || (topHit._source?.name as string) }}</span>
              </button>
              <p class="mt-1 text-sm text-muted-foreground">按数据资产类型、服务和层级探索元数据资产。</p>
            </div>
          </div>
        </div>

        <div class="flex min-h-0 flex-1 flex-col overflow-hidden px-3">
          <component
            context="explore"
            :is="assetManagerComponent"
            ref="assetManagerRef"
            v-model:filter-value="quickFilterFields"
            :filter-aggregations="filterAggregations"
            :filter-default-query-filter="baseQueryFilter"
            :filter-default-visible-field-keys="defaultVisibleFilterFieldKeys"
            :filter-fields="DATA_ASSET_FILTER_FIELDS"
            :filter-search-text="routeSearchKeyword || undefined"
            :icon-class="assetIconClass"
            :query="assetQuery"
            @detail="handleAssetDetail"
            @filter-query-change="handleQuickFilterChange" />
        </div>
      </section>
    </div>
  </main>
</template>
