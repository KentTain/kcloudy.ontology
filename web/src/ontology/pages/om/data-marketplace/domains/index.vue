<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="mx-auto flex h-full min-h-0 w-full min-w-0 flex-col gap-4 p-4 md:p-5" :class="{ 'pb-0 md:pb-0': viewMode === 'tree-table' }">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div class="min-w-0 space-y-1">
          <h1 class="truncate text-xl font-semibold tracking-normal">数据市场-域</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">管理数据市场中的业务域、子域、资产和数据产品。</p>
        </div>
        <div class="flex shrink-0 flex-wrap items-center gap-2">
          <Button type="button" @click="openCreateDomain">
            <PlusIcon class="size-4" />
            添加域
          </Button>
          <DomainViewModeToggle v-model="viewMode" />
          <Button aria-label="刷新域" size="icon" type="button" variant="outline" @click="refreshCurrent(viewMode === 'tree-table')">
            <RefreshCwIcon class="size-4" />
          </Button>
        </div>
      </header>

      <div class="flex min-h-0 flex-1 flex-col gap-4 overflow-hidden">
        <div class="flex shrink-0 flex-wrap items-center gap-2" v-if="viewMode === 'tree-table'">
          <SearchFilterFieldPickerBar
            show-selected-counts
            :aggregations="filterAggregations"
            :default-query-filter="DOMAIN_ROOT_QUERY_FILTER"
            :default-visible-field-keys="domainFilterFieldKeys"
            :fields="filterFields"
            :index="DOMAIN_SEARCH_INDEX"
            :model-value="filterFields"
            :search-text="searchKeyword"
            @query-filter-change="handleFilterQueryChange"
            @update:model-value="filterFields = $event" />
          <form class="relative w-full sm:w-80" @submit.prevent="treeTableRef?.refresh(true)">
            <SearchIcon class="absolute top-2.5 left-2 size-4 text-muted-foreground" />
            <Input class="pl-8" placeholder="搜索域名称或描述" v-model="searchKeyword" />
          </form>
        </div>

        <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
          <DomainTreeTable
            v-if="viewMode === 'tree-table'"
            ref="treeTableRef"
            :filter-query="filterQuery"
            :search-keyword="searchKeyword"
            @add-sub-domain="openCreateSubDomain"
            @aggregations-change="filterAggregations = $event"
            @delete="confirmDeleteDomain"
            @edit="openEditDomain" />

          <DomainSplitView
            v-else
            ref="splitViewRef"
            v-model:selected-fqn="selectedFqn"
            @add-asset="openAssetDialog"
            @add-data-product="openDataProductDialog"
            @add-sub-domain="openCreateSubDomain"
            @delete="confirmDeleteDomain"
            @edit="openEditDomain" />
        </div>
      </div>

      <DomainFormDialog
        v-model:open="formOpen"
        :domain="formState.mode === 'edit' ? formState.domain : undefined"
        :mode="formState.mode"
        :parent-domain="formState.mode === 'subdomain' ? formState.parentDomain : undefined"
        @saved="handleDomainSaved" />

      <DomainAssetPickerDialog v-model:open="assetDialogOpen" :domain="activeDomain" @saved="handleAssetSaved" />

      <DomainDataProductDialog v-model:open="dataProductDialogOpen" :domain="activeDomain" @saved="handleDataProductSaved" />
    </div>
  </main>
</template>

<script lang="ts" setup>
import { watchDebounced } from "@vueuse/core";
import { PlusIcon, RefreshCwIcon, SearchIcon } from "lucide-vue-next";
import { computed, nextTick, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { type Domain, metadataClient } from "@/ontology/api/om";
import DomainAssetPickerDialog from "@/ontology/components/om/data-marketplace/domain/DomainAssetPickerDialog.vue";
import DomainDataProductDialog from "@/ontology/components/om/data-marketplace/domain/DomainDataProductDialog.vue";
import DomainFormDialog from "@/ontology/components/om/data-marketplace/domain/DomainFormDialog.vue";
import DomainSplitView from "@/ontology/components/om/data-marketplace/domain/DomainSplitView.vue";
import DomainTreeTable from "@/ontology/components/om/data-marketplace/domain/DomainTreeTable.vue";
import DomainViewModeToggle from "@/ontology/components/om/data-marketplace/domain/DomainViewModeToggle.vue";
import {
  DOMAIN_FILTER_FIELDS,
  DOMAIN_ROOT_QUERY_FILTER,
  DOMAIN_SEARCH_INDEX,
  type DomainViewMode,
} from "@/ontology/components/om/data-marketplace/domain/domain-options";
import {
  domainDisplayName,
  domainFqn,
} from "@/ontology/components/om/data-marketplace/domain/domain-utils";
import {
  type SearchAggregations,
  type SearchFilterField,
  SearchFilterFieldPickerBar,
} from "@/ontology/components/om/search";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

defineOptions({
  name: "DataMarketplaceDomainsPage",
});

type DomainFormState =
  | { mode: "create"; domain?: undefined; parentDomain?: undefined }
  | { mode: "edit"; domain: Domain; parentDomain?: undefined }
  | { mode: "subdomain"; domain?: undefined; parentDomain: Domain };

const VIEW_MODE_STORAGE_KEY_PREFIX = "openmetadata:data-marketplace:domains:view-mode";

const messageBox = useMessageBox();
const userStore = useMetadataUserStore();
const viewMode = ref<DomainViewMode>("split");
const searchKeyword = ref("");
const filterFields = ref<SearchFilterField[]>(
  DOMAIN_FILTER_FIELDS.map((field) => ({ ...field, value: [] }))
);
const filterAggregations = ref<SearchAggregations>();
const filterQuery = ref<Record<string, unknown>>();
const selectedFqn = ref<string | undefined>();
const treeTableRef = ref<InstanceType<typeof DomainTreeTable>>();
const splitViewRef = ref<InstanceType<typeof DomainSplitView>>();
const formOpen = ref(false);
const formState = ref<DomainFormState>({ mode: "create" });
const assetDialogOpen = ref(false);
const dataProductDialogOpen = ref(false);
const activeDomain = ref<Domain | undefined>();
const deleting = ref(false);
const domainFilterFieldKeys = ["ownerDisplayName", "domainType.keyword"];
const viewModeStorageKey = computed(() => {
  const user = userStore.user;
  const userKey = user?.id || user?.name || user?.email || "anonymous";
  return `${VIEW_MODE_STORAGE_KEY_PREFIX}:${userKey}`;
});

watch(
  viewModeStorageKey,
  (storageKey) => {
    viewMode.value = readStoredViewMode(storageKey);
  },
  { immediate: true }
);

watch(viewMode, (mode) => {
  writeStoredViewMode(viewModeStorageKey.value, mode);
});

watchDebounced(
  searchKeyword,
  () => {
    if (viewMode.value === "tree-table") {
      void treeTableRef.value?.refresh(true);
    }
  },
  { debounce: 300, maxWait: 800 }
);

function readStoredViewMode(storageKey: string): DomainViewMode {
  if (typeof window === "undefined") {
    return "split";
  }
  try {
    const value = window.localStorage.getItem(storageKey);
    return isDomainViewMode(value) ? value : "split";
  } catch {
    return "split";
  }
}

function writeStoredViewMode(storageKey: string, mode: DomainViewMode) {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(storageKey, mode);
  } catch {
    // 忽略隐私模式或存储配额导致的本地偏好写入失败。
  }
}

function isDomainViewMode(value: unknown): value is DomainViewMode {
  return value === "tree-table" || value === "split";
}

function openCreateDomain() {
  formState.value = { mode: "create" };
  formOpen.value = true;
}

function handleFilterQueryChange(queryFilter: Record<string, unknown> | undefined) {
  filterQuery.value = queryFilter;
  void treeTableRef.value?.refresh(true);
}

function openEditDomain(domain: Domain) {
  formState.value = { domain, mode: "edit" };
  formOpen.value = true;
}

function openCreateSubDomain(domain: Domain) {
  formState.value = { mode: "subdomain", parentDomain: domain };
  formOpen.value = true;
}

function openAssetDialog(domain: Domain) {
  activeDomain.value = domain;
  assetDialogOpen.value = true;
}

function openDataProductDialog(domain: Domain) {
  activeDomain.value = domain;
  dataProductDialogOpen.value = true;
}

async function refreshCurrent(firstPage = false) {
  await nextTick();
  if (viewMode.value === "tree-table") {
    await treeTableRef.value?.refresh(firstPage);
    return;
  }
  await splitViewRef.value?.refresh();
}

async function handleDomainSaved(domain: Domain) {
  const savedMode = formState.value.mode;
  if (viewMode.value === "split") {
    if (savedMode === "edit") {
      splitViewRef.value?.applyDomainSaved(domain);
      return;
    }
    selectedFqn.value = domainFqn(domain) || selectedFqn.value;
  }
  await refreshCurrent(true);
}

async function handleAssetSaved() {
  await splitViewRef.value?.refreshAssets();
  await refreshCurrent(false);
}

async function handleDataProductSaved() {
  await splitViewRef.value?.refreshDataProducts();
  await refreshCurrent(false);
}

function confirmDeleteDomain(domain: Domain) {
  if (!domain.id || deleting.value) {
    toast.error("缺少域 ID，无法删除");
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void deleteDomain(domain).finally(done);
    },
    confirmText: "删除",
    content: `确定删除域「${domainDisplayName(domain)}」吗？删除后不可恢复。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteDomain(domain: Domain) {
  if (!domain.id) {
    return;
  }
  deleting.value = true;
  try {
    await metadataClient.api.domain.deleteDomain(domain.id, {
      hardDelete: true,
      recursive: false,
    });
    toast.success("域已删除");
    if (selectedFqn.value === domainFqn(domain)) {
      selectedFqn.value = domain.parent?.fullyQualifiedName || domain.parent?.name;
    }
    await refreshCurrent(true);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "域删除失败");
  } finally {
    deleting.value = false;
  }
}
</script>
