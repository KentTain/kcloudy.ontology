<script lang="ts" setup>
import { CheckCircle2Icon, MessageSquareTextIcon, RefreshCwIcon, RssIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  type Domain,
  type FeedCountResponse,
  type FeedThreadSummary,
  metadataClient,
} from "@/ontology/api/om";
import ActivityFeedCard from "@/ontology/components/om/my-data/ActivityFeedCard.vue";
import { domainFqn as getDomainFqn } from "./domain-utils";

const props = defineProps<{
  domain?: Domain;
  domainFqn?: string;
  mode?: "split" | "standalone";
}>();

const PAGE_SIZE = 20;

type ActivityTab = "all" | "tasks";

interface FeedCounts {
  closedTaskCount: number;
  conversationCount: number;
  openTaskCount: number;
  totalTasksCount: number;
}

const activeTab = ref<ActivityTab>("all");
const loading = ref(false);
const loadingMore = ref(false);
const error = ref("");
const feeds = ref<FeedThreadSummary[]>([]);
const pagingAfter = ref<string | undefined>();
const counts = ref<FeedCounts>(emptyCounts());

const currentFqn = computed(
  () => props.domainFqn || (props.domain ? getDomainFqn(props.domain) : "")
);
const sectionClass = computed(() => [
  "flex h-full min-h-0 flex-1 flex-col overflow-hidden pb-4",
  props.mode === "standalone" ? "px-0" : "px-4",
]);
const currentThreadType = computed(() => (activeTab.value === "tasks" ? "Task" : "Conversation"));
const currentTaskStatus = computed(() => (activeTab.value === "tasks" ? "Open" : undefined));

watch(
  currentFqn,
  () => {
    activeTab.value = "all";
    void reloadFeeds();
  },
  { immediate: true }
);

watch(activeTab, () => {
  if (currentFqn.value) {
    void reloadFeeds();
  }
});

async function reloadFeeds() {
  await Promise.all([loadCounts(), loadFeeds(true)]);
}

async function loadCounts() {
  if (!currentFqn.value) {
    counts.value = emptyCounts();
    return;
  }

  try {
    const response = await metadataClient.api.glossary.getActivityCount({
      entityFqn: currentFqn.value,
      entityType: "domain",
    });
    counts.value = normalizeFeedCounts(response);
  } catch {
    counts.value = emptyCounts();
  }
}

async function loadFeeds(reset = true) {
  if (!currentFqn.value) {
    feeds.value = [];
    pagingAfter.value = undefined;
    error.value = "";
    return;
  }

  if (reset) {
    loading.value = true;
    feeds.value = [];
    pagingAfter.value = undefined;
  } else {
    loadingMore.value = true;
  }
  error.value = "";

  try {
    const response = await metadataClient.api.glossary.listActivities({
      after: reset ? undefined : pagingAfter.value,
      entityFqn: currentFqn.value,
      entityType: "domain",
      limit: PAGE_SIZE,
      taskStatus: currentTaskStatus.value,
      type: currentThreadType.value,
    });
    const nextFeeds = response.data ?? [];
    feeds.value = reset ? nextFeeds : [...feeds.value, ...nextFeeds];
    pagingAfter.value = response.paging?.after;
  } catch (err) {
    if (reset) {
      feeds.value = [];
    }
    error.value = err instanceof Error ? err.message : "活动信息流接口暂未接入";
    toast.error(error.value);
  } finally {
    loading.value = false;
    loadingMore.value = false;
  }
}

function emptyCounts(): FeedCounts {
  return {
    closedTaskCount: 0,
    conversationCount: 0,
    openTaskCount: 0,
    totalTasksCount: 0,
  };
}

function normalizeFeedCounts(response: FeedCountResponse): FeedCounts {
  const items = response.data?.length ? response.data : [response];
  return items.reduce(
    (acc, item) => ({
      closedTaskCount: acc.closedTaskCount + (item.closedTaskCount ?? 0),
      conversationCount: acc.conversationCount + (item.conversationCount ?? 0),
      openTaskCount: acc.openTaskCount + (item.openTaskCount ?? 0),
      totalTasksCount: acc.totalTasksCount + (item.totalTasksCount ?? item.totalTaskCount ?? 0),
    }),
    emptyCounts()
  );
}
</script>

<template>
  <section :class="sectionClass">
    <div class="mb-3 flex shrink-0 flex-wrap items-center justify-between gap-3 px-1">
      <div class="min-w-0">
        <h3 class="text-sm font-semibold">活动信息流</h3>
        <p class="truncate text-xs text-muted-foreground">评论、任务和域变更记录</p>
      </div>

      <div class="flex items-center gap-2">
        <Tabs v-model="activeTab">
          <TabsList>
            <TabsTrigger value="all">
              <MessageSquareTextIcon class="size-4" />
              全部
              <Badge class="ml-1 rounded-lg" variant="secondary">{{ counts.conversationCount }}</Badge>
            </TabsTrigger>
            <TabsTrigger value="tasks">
              <CheckCircle2Icon class="size-4" />
              任务
              <Badge class="ml-1 rounded-lg" variant="secondary">{{ counts.openTaskCount }}</Badge>
            </TabsTrigger>
          </TabsList>
        </Tabs>

        <Button size="sm" type="button" variant="outline" :disabled="loading || !currentFqn" @click="reloadFeeds">
          <RefreshCwIcon class="size-4" />
          刷新
        </Button>
      </div>
    </div>

    <div class="min-h-0 flex-1 overflow-hidden" v-if="loading">
      <div class="grid gap-4">
        <div class="flex gap-3" v-for="index in 4" :key="index">
          <Skeleton class="size-8 shrink-0 rounded-full" />
          <div class="min-w-0 flex-1 space-y-2">
            <Skeleton class="h-4 w-48 max-w-full" />
            <Skeleton class="h-16 w-full rounded-md" />
          </div>
        </div>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 items-center justify-center overflow-auto rounded-md border border-dashed p-8 text-center" v-else-if="error">
      <div class="grid max-w-md justify-items-center gap-3">
        <div class="flex size-11 items-center justify-center rounded-md bg-muted text-muted-foreground">
          <RssIcon class="size-5" />
        </div>
        <div class="grid gap-1">
          <h3 class="text-sm font-semibold">活动信息流接口暂未接入</h3>
          <p class="text-sm text-muted-foreground">{{ error }}</p>
        </div>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 items-center justify-center overflow-auto rounded-md border border-dashed p-8 text-center" v-else-if="feeds.length === 0">
      <div class="grid max-w-md justify-items-center gap-3">
        <div class="flex size-11 items-center justify-center rounded-md bg-muted text-muted-foreground">
          <RssIcon class="size-5" />
        </div>
        <div class="grid gap-1">
          <h3 class="text-sm font-semibold">暂无活动</h3>
          <p class="text-sm text-muted-foreground">当前域暂无评论、任务或变更活动。</p>
        </div>
      </div>
    </div>

    <div class="min-h-0 flex-1 overflow-y-auto pr-2 pb-4" v-else>
      <ActivityFeedCard v-for="feed in feeds" :key="feed.id" :feed="feed" :is-last="feed.id === feeds.at(-1)?.id" />
      <div class="mt-4 flex justify-center" v-if="pagingAfter">
        <Button type="button" variant="outline" :disabled="loadingMore" @click="loadFeeds(false)">
          <RefreshCwIcon class="size-4 animate-spin" v-if="loadingMore" />
          加载更多
        </Button>
      </div>
    </div>
  </section>
</template>
