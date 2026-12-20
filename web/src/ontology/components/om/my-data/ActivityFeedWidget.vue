<script lang="ts" setup>
import { MessageSquareTextIcon, SearchIcon } from "lucide-vue-next";
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { type FeedThreadSummary, metadataClient } from "@/ontology/api/om";
import { getUserDetailPath } from "@/ontology/components/om/common/user-detail-utils";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import ActivityFeedCard from "./ActivityFeedCard.vue";
import MyDataEmptyState from "./MyDataEmptyState.vue";
import MyDataWidgetFooter from "./MyDataWidgetFooter.vue";
import MyDataWidgetHeader from "./MyDataWidgetHeader.vue";
import MyDataWidgetShell from "./MyDataWidgetShell.vue";
import {
  type FeedFilterKey,
  feedFilterOptions,
  getEntityPath,
  getFeedEntityInfo,
  PAGE_SIZE_BASE,
  PAGE_SIZE_MEDIUM,
} from "./my-data-utils";

const router = useRouter();
const userStore = useMetadataUserStore();
const loading = ref(false);
const feeds = ref<FeedThreadSummary[]>([]);
const selectedFilter = ref<FeedFilterKey>("ALL");
const total = ref(0);

const visibleFeeds = computed(() => feeds.value.slice(0, PAGE_SIZE_BASE));
const showMore = computed(
  () => !loading.value && (total.value || feeds.value.length) > PAGE_SIZE_BASE
);
const userActivityFeedLink = computed(() => {
  const name = userStore.user?.name || userStore.user?.id;

  return name ? getUserDetailPath(name, { tab: "activity_feed" }) : "/ontology/explore";
});

async function loadFeeds() {
  loading.value = true;
  try {
    const response = await metadataClient.api.myData.listFeeds({
      filterType: selectedFilter.value,
      limit: PAGE_SIZE_MEDIUM,
      type: "Conversation",
    });
    feeds.value = response.data ?? [];
    total.value = response.paging?.total ?? feeds.value.length;
  } catch (error) {
    feeds.value = [];
    total.value = 0;
    toast.error(error instanceof Error ? error.message : "活动信息流加载失败");
  } finally {
    loading.value = false;
  }
}

function openFeed(feed: FeedThreadSummary) {
  const entityInfo = getFeedEntityInfo(feed);
  const link =
    getEntityPath({
      entityType: entityInfo.entityType,
      fullyQualifiedName: entityInfo.fullyQualifiedName,
      href: feed.entityUrlLink,
    }) ||
    feed.entityLink ||
    feed.about;
  if (!link) {
    router.push("/ontology/explore");
    return;
  }

  if (link.startsWith("/")) {
    router.push(link);
    return;
  }

  router.push(`/ontology/explore?feed=${encodeURIComponent(link)}`);
}

function handleFilterChange(value: string) {
  if (value === "ALL" || value === "OWNER" || value === "FOLLOWS") {
    selectedFilter.value = value;
  }
}

watch(selectedFilter, loadFeeds);
onMounted(loadFeeds);
</script>

<template>
  <MyDataWidgetShell :loading="loading">
    <template #header>
      <MyDataWidgetHeader
        title="活动信息流"
        :icon="MessageSquareTextIcon"
        :options="feedFilterOptions"
        :selected="selectedFilter"
        @sort-change="handleFilterChange"
        @title-click="router.push(userActivityFeedLink)" />
    </template>

    <div class="entity-list-body min-h-0 flex-1 overflow-auto px-4 pb-1 pt-4" v-if="visibleFeeds.length">
      <ActivityFeedCard
        class="mb-4"
        v-for="feed in visibleFeeds"
        :key="feed.id"
        :feed="feed"
        :is-last="feed.id === visibleFeeds.at(-1)?.id"
        @click="openFeed(feed)" />
    </div>

    <MyDataEmptyState
      action-label="探索资产"
      description="暂无最近活动，开始探索数据资产后会出现相关动态。"
      title="暂无活动"
      v-else
      :icon="SearchIcon"
      @action="router.push('/ontology/explore')" />

    <template #footer>
      <MyDataWidgetFooter :show="showMore" @click="router.push(userActivityFeedLink)" />
    </template>
  </MyDataWidgetShell>
</template>
