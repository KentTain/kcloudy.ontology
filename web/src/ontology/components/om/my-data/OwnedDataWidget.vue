<script lang="ts" setup>
import { SearchIcon, UserRoundCheckIcon } from "lucide-vue-next";
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { type MetadataAsset, metadataClient } from "@/ontology/api/om";
import { getUserDetailPath } from "@/ontology/components/om/common/user-detail-utils";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import MyDataEmptyState from "./MyDataEmptyState.vue";
import MyDataEntityListItem from "./MyDataEntityListItem.vue";
import MyDataWidgetFooter from "./MyDataWidgetFooter.vue";
import MyDataWidgetHeader from "./MyDataWidgetHeader.vue";
import MyDataWidgetShell from "./MyDataWidgetShell.vue";
import {
  buildDomainFilter,
  buildOwnerFilter,
  combineFilters,
  getEntityPath,
  getSortField,
  getSortOrder,
  PAGE_SIZE_BASE,
  PAGE_SIZE_MEDIUM,
  type SortKey,
  sortAssets,
  sortOptions,
  toRecentlyViewedItem,
} from "./my-data-utils";
import { addRecentlyViewedItem } from "./recently-viewed";

const props = defineProps<{
  domainFqn?: string;
}>();

const router = useRouter();
const userStore = useMetadataUserStore();
const loading = ref(false);
const assets = ref<MetadataAsset[]>([]);
const total = ref(0);
const selectedSort = ref<SortKey>("latest");

const visibleAssets = computed(() =>
  sortAssets(assets.value, selectedSort.value).slice(0, PAGE_SIZE_BASE)
);
const showMore = computed(
  () => !loading.value && (total.value || assets.value.length) > PAGE_SIZE_BASE
);
const myDataLink = computed(() => {
  const userName = userStore.user?.name || userStore.user?.id;

  return userName ? getUserDetailPath(userName, { tab: "mydata" }) : "/ontology/explore";
});

async function ensureUser() {
  if (!userStore.user) {
    await userStore.fetchCurrentUser();
  }
  return userStore.user;
}

async function loadAssets() {
  loading.value = true;
  try {
    const user = await ensureUser();
    const ownerIds = [
      ...(user?.teams ?? []).map((team) => team.id).filter(Boolean),
      user?.id,
    ].filter(Boolean) as string[];

    const response = await metadataClient.api.myData.searchAssets({
      index: "all",
      query: "",
      queryFilter: combineFilters(buildOwnerFilter(ownerIds), buildDomainFilter(props.domainFqn)),
      size: PAGE_SIZE_MEDIUM,
      sortField: getSortField(selectedSort.value),
      sortOrder: getSortOrder(selectedSort.value),
      trackTotalHits: true,
    });
    assets.value = response.hits.hits.map((hit) => hit._source);
    total.value = response.hits.total.value;
  } catch (error) {
    assets.value = [];
    total.value = 0;
    toast.error(error instanceof Error ? error.message : "我的数据加载失败");
  } finally {
    loading.value = false;
  }
}

async function openAsset(asset: MetadataAsset) {
  const path = getEntityPath(asset);
  if (!path) {
    toast.warning("该资产缺少可跳转路径");
    return;
  }
  addRecentlyViewedItem(toRecentlyViewedItem(asset));
  await router.push(path);
}

function handleSortChange(value: string) {
  if (value === "latest" || value === "a-to-z" || value === "z-to-a") {
    selectedSort.value = value;
  }
}

watch(() => props.domainFqn, loadAssets);
watch(selectedSort, loadAssets);
onMounted(loadAssets);
</script>

<template>
  <MyDataWidgetShell :loading="loading">
    <template #header>
      <MyDataWidgetHeader
        title="我的数据"
        :icon="UserRoundCheckIcon"
        :options="sortOptions"
        :selected="selectedSort"
        @sort-change="handleSortChange"
        @title-click="router.push(myDataLink)" />
    </template>

    <div class="max-h-auto overflow-auto p-2" v-if="visibleAssets.length">
      <MyDataEntityListItem v-for="asset in visibleAssets" :key="asset.id ?? asset.fullyQualifiedName" :asset="asset" @click="openAsset(asset)" />
    </div>

    <MyDataEmptyState
      action-label="探索资产"
      description="暂无归属于你或你所在团队的数据资产。"
      title="暂无我的数据"
      v-else
      :icon="SearchIcon"
      @action="router.push('/ontology/explore')" />

    <template #footer>
      <MyDataWidgetFooter :show="showMore" @click="router.push(myDataLink)" />
    </template>
  </MyDataWidgetShell>
</template>
