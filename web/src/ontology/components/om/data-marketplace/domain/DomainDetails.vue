<script lang="ts" setup>
import {
  DatabaseIcon,
  GlobeIcon,
  MenuIcon,
  MoreHorizontalIcon,
  PackagePlusIcon,
  PlusIcon,
  SquarePenIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { type Domain, metadataClient } from "@/ontology/api/om";
import DomainActivityFeed from "./DomainActivityFeed.vue";
import DomainAssetsTab from "./DomainAssetsTab.vue";
import DomainCustomPropertiesTab from "./DomainCustomPropertiesTab.vue";
import DomainDataProductsTab from "./DomainDataProductsTab.vue";
import DomainDetailTabs from "./DomainDetailTabs.vue";
import DomainOverviewTab from "./DomainOverviewTab.vue";
import DomainSubDomainsTab from "./DomainSubDomainsTab.vue";
import DomainTypeBadge from "./DomainTypeBadge.vue";
import type { DomainDetailsTab } from "./domain-options";
import {
  buildDomainScopedAssetFilter,
  buildDomainScopedDataProductFilter,
  domainDisplayName,
  domainFqn,
} from "./domain-utils";

type DomainDetailsMode = "split" | "standalone";

const props = withDefaults(
  defineProps<{
    activeTab?: DomainDetailsTab;
    domain?: Domain;
    domainFqn?: string;
    embedded?: boolean;
    expanded?: boolean;
    loading?: boolean;
    mode?: DomainDetailsMode;
    showSidebarToggle?: boolean;
  }>(),
  {
    activeTab: "overview",
    embedded: false,
    expanded: false,
    loading: false,
    showSidebarToggle: false,
  }
);

const emit = defineEmits<{
  "add-asset": [value: Domain];
  "add-data-product": [value: Domain];
  "add-sub-domain": [value: Domain];
  delete: [value: Domain];
  edit: [value: Domain];
  refresh: [];
  "tab-change": [value: DomainDetailsTab];
  "toggle-expanded": [];
  "toggle-sidebar": [];
}>();

const assetsTabRef = ref<InstanceType<typeof DomainAssetsTab>>();
const subDomainsTabRef = ref<InstanceType<typeof DomainSubDomainsTab>>();
const dataProductsTabRef = ref<InstanceType<typeof DomainDataProductsTab>>();
const assetCount = ref<number>();
const dataProductCount = ref<number>();
const subDomainCount = ref<number>();
let countRequestId = 0;

const currentTab = computed({
  get: () => props.activeTab,
  set: (value) => emit("tab-change", value),
});
const currentDomainFqn = computed(() => props.domainFqn || domainFqn(props.domain));
const displayMode = computed<DomainDetailsMode>(
  () => props.mode ?? (props.embedded ? "split" : "standalone")
);
const isSplitMode = computed(() => displayMode.value === "split");
const rootClass = computed(() => [
  "flex min-h-0 min-w-0 flex-1 flex-col gap-4 overflow-hidden bg-background",
  isSplitMode.value ? "rounded-md pt-4" : "",
]);
const headerClass = computed(() => ["shrink-0", isSplitMode.value ? "px-4" : "px-0"]);
const emptyStateText = computed(() =>
  isSplitMode.value
    ? "请从左侧域树选择一个节点查看详情。"
    : "当前域不存在或加载失败，请返回域列表重新选择。"
);
const subtitleParts = computed(() => {
  const current = props.domain;
  if (!current) {
    return [];
  }
  return [
    domainFqn(current),
    current.parent
      ? `父域：${current.parent.displayName || current.parent.name || current.parent.fullyQualifiedName || "--"}`
      : "",
    current.version === undefined ? "" : `v${current.version}`,
  ].filter(Boolean);
});

watch(
  [currentDomainFqn, () => props.domain?.childrenCount, () => props.domain?.children?.length],
  ([fqn, childrenCount, childrenLength], previous) => {
    if (!previous || previous[0] !== fqn) {
      assetCount.value = undefined;
      dataProductCount.value = undefined;
    }
    subDomainCount.value = childrenCount ?? childrenLength;
    void loadTabCounts(fqn);
  },
  { immediate: true }
);

defineExpose({
  applyDomainSaved,
  refreshAssets: async () => {
    await assetsTabRef.value?.refresh(true);
    await loadTabCounts(currentDomainFqn.value);
  },
  refreshDataProducts: async () => {
    await dataProductsTabRef.value?.refresh(true);
    await loadTabCounts(currentDomainFqn.value);
  },
  refreshSubDomains: async () => {
    await subDomainsTabRef.value?.refresh(true);
    await loadTabCounts(currentDomainFqn.value);
  },
});

function refreshAll() {
  void assetsTabRef.value?.refresh();
  void subDomainsTabRef.value?.refresh();
  void dataProductsTabRef.value?.refresh();
  void loadTabCounts(currentDomainFqn.value);
  emit("refresh");
}

function applyDomainSaved(saved: Domain) {
  subDomainsTabRef.value?.updateDomain(saved);
}

function handleAssetError(error: unknown) {
  toast.error(error instanceof Error ? error.message : "域资产操作失败");
}

async function loadTabCounts(fqn: string) {
  const requestId = ++countRequestId;
  if (!fqn) {
    assetCount.value = undefined;
    dataProductCount.value = undefined;
    subDomainCount.value = undefined;
    return;
  }

  const [assets, dataProducts, subDomains] = await Promise.allSettled([
    metadataClient.api.search.query({
      fetchSource: false,
      index: "all",
      query: "",
      queryFilter: buildDomainScopedAssetFilter(fqn) as Record<string, unknown>,
      size: 0,
      trackTotalHits: true,
    }),
    metadataClient.api.search.query({
      fetchSource: false,
      index: "dataProduct",
      query: "",
      queryFilter: buildDomainScopedDataProductFilter(fqn) as Record<string, unknown>,
      size: 0,
      trackTotalHits: true,
    }),
    metadataClient.api.domain.listDomainHierarchy({
      directChildrenOf: fqn,
      limit: 1,
      page: 1,
    }),
  ]);

  if (requestId !== countRequestId) {
    return;
  }
  if (assets.status === "fulfilled") {
    assetCount.value = assets.value.hits.total.value;
  }
  if (dataProducts.status === "fulfilled") {
    dataProductCount.value = dataProducts.value.hits.total.value;
  }
  if (subDomains.status === "fulfilled") {
    subDomainCount.value = subDomains.value.total;
  }
}
</script>

<template>
  <section :class="rootClass">
    <div :class="headerClass">
      <div class="grid gap-3" v-if="loading && !domain">
        <div class="flex items-center gap-3">
          <Skeleton class="size-12 rounded-lg" />
          <Skeleton class="h-6 w-56 max-w-full" />
        </div>
        <Skeleton class="h-4 w-1/2" />
      </div>

      <div v-else-if="domain">
        <div class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div class="flex min-w-0 items-start gap-3">
            <div class="flex size-12 shrink-0 items-center justify-center rounded-lg border bg-background text-primary" v-if="mode !== 'split'">
              <GlobeIcon class="size-6" />
            </div>
            <div class="flex min-w-0 items-start gap-2">
              <Button aria-label="切换域树" size="icon-sm" type="button" variant="ghost" v-if="showSidebarToggle" @click="emit('toggle-sidebar')">
                <MenuIcon class="size-5" />
              </Button>
              <div class="min-w-0 space-y-2">
                <div class="flex min-w-0 flex-wrap items-center gap-2">
                  <h1 class="truncate text-xl font-semibold tracking-normal" :title="domainDisplayName(domain)">
                    {{ domainDisplayName(domain) }}
                  </h1>
                  <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="domain.deleted">已删除</Badge>
                  <DomainTypeBadge :type="domain.domainType" />
                </div>
                <p class="break-all text-xs text-muted-foreground">{{ subtitleParts.join(" · ") || "domain" }}</p>
              </div>
            </div>
          </div>

          <div class="flex shrink-0 flex-wrap items-center gap-2">
            <Button type="button" :disabled="domain.deleted || loading" @click="emit('edit', domain)">
              <SquarePenIcon class="size-4" />
              编辑
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger as-child>
                <Button aria-label="更多操作" class="data-[state=open]:bg-muted" size="icon" title="更多操作" type="button" variant="outline">
                  <MoreHorizontalIcon class="size-4" />
                  <span class="sr-only">更多操作</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" class="w-44">
                <DropdownMenuItem :disabled="domain.deleted" @click="emit('add-asset', domain)">
                  <DatabaseIcon class="mr-2 size-4" />
                  添加资产
                </DropdownMenuItem>
                <DropdownMenuItem :disabled="domain.deleted" @click="emit('add-sub-domain', domain)">
                  <PlusIcon class="mr-2 size-4" />
                  添加子域
                </DropdownMenuItem>
                <DropdownMenuItem :disabled="domain.deleted" @click="emit('add-data-product', domain)">
                  <PackagePlusIcon class="mr-2 size-4" />
                  添加数据产品
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem variant="destructive" :disabled="domain.deleted" @click="emit('delete', domain)">
                  <Trash2Icon class="mr-2 size-4" />
                  删除域
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
      </div>

      <div class="rounded-md border border-dashed p-8 text-center text-sm text-muted-foreground" v-else>
        {{ emptyStateText }}
      </div>
    </div>

    <DomainDetailTabs
      v-if="domain"
      v-model="currentTab"
      :asset-count="assetCount"
      :children-count="subDomainCount"
      :data-product-count="dataProductCount"
      :mode="displayMode">
      <template #overview>
        <DomainOverviewTab :domain="domain" :mode="displayMode" />
      </template>
      <template #assets>
        <DomainAssetsTab
          ref="assetsTabRef"
          :domain-fqn="currentDomainFqn"
          :mode="displayMode"
          @asset-count-change="assetCount = $event"
          @error="handleAssetError"
          @refresh="emit('refresh')" />
      </template>
      <template #subdomains>
        <DomainSubDomainsTab
          ref="subDomainsTabRef"
          :domain="domain"
          :domain-fqn="currentDomainFqn"
          :mode="displayMode"
          @add-sub-domain="emit('add-sub-domain', $event)"
          @delete="emit('delete', $event)"
          @edit="emit('edit', $event)" />
      </template>
      <template #data-products>
        <DomainDataProductsTab ref="dataProductsTabRef" :domain="domain" :domain-fqn="currentDomainFqn" :mode="displayMode" @refresh="refreshAll" />
      </template>
      <template #activity-feed>
        <DomainActivityFeed :domain="domain" :domain-fqn="currentDomainFqn" :mode="displayMode" />
      </template>
      <template #custom-properties>
        <DomainCustomPropertiesTab :domain="domain" :mode="displayMode" />
      </template>
    </DomainDetailTabs>
  </section>
</template>
