<script lang="ts" setup>
import {
  CheckCircle2Icon,
  Loader2Icon,
  MessageSquareTextIcon,
  RefreshCwIcon,
  RssIcon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { type FeedCountResponse, type FeedThreadSummary, metadataClient } from "@/ontology/api/om";
import ActivityFeedCard from "@/ontology/components/om/my-data/ActivityFeedCard.vue";

const props = defineProps<{
  deleted?: boolean;
  entityFqn: string;
  entityId?: string;
  entityLabel?: string;
  entityType: "database" | string;
  feedCount?: Partial<FeedCounts>;
}>();

const emit = defineEmits<{
  feedUpdate: [];
  updateEntityDetails: [];
  updateFeedCount: [counts: FeedCounts];
}>();

const PAGE_SIZE = 20;

type ActivityTab = "all" | "tasks";

export interface FeedCounts {
  closedTaskCount: number;
  conversationCount: number;
  mentionCount: number;
  openTaskCount: number;
  totalCount: number;
  totalTasksCount: number;
}

const activeTab = ref<ActivityTab>("all");
const loading = ref(false);
const loadingMore = ref(false);
const error = ref("");
const feeds = ref<FeedThreadSummary[]>([]);
const pagingAfter = ref<string | undefined>();
const counts = ref<FeedCounts>(emptyCounts());

const currentThreadType = computed(() => (activeTab.value === "tasks" ? "Task" : "Conversation"));
const currentTaskStatus = computed(() => (activeTab.value === "tasks" ? "Open" : undefined));
const visibleTotal = computed(() =>
  activeTab.value === "tasks" ? counts.value.openTaskCount : counts.value.conversationCount
);
const emptyTitle = computed(() => (activeTab.value === "tasks" ? "暂无打开的任务" : "暂无活动"));
const emptyDescription = computed(() =>
  activeTab.value === "tasks"
    ? `${resolvedEntityLabel.value}暂无待处理任务。`
    : `${resolvedEntityLabel.value}暂无评论或变更活动。`
);
const resolvedEntityLabel = computed(() => {
  if (props.entityLabel) {
    return props.entityLabel;
  }
  if (props.entityType === "database") {
    return "当前数据库";
  }
  if (props.entityType === "tag") {
    return "当前标签";
  }
  return "当前实体";
});

watch(
  () => props.feedCount,
  (value) => {
    counts.value = { ...emptyCounts(), ...(value ?? {}) };
  },
  { immediate: true }
);

watch(
  () => [props.entityFqn, props.entityType],
  () => {
    activeTab.value = "all";
    void reloadFeeds();
  },
  { immediate: true }
);

watch(activeTab, () => {
  if (props.entityFqn) {
    void reloadFeeds();
  }
});

async function reloadFeeds() {
  await Promise.all([loadCounts(), loadFeeds(true)]);
  emit("feedUpdate");
}

async function loadCounts() {
  if (!props.entityFqn) {
    counts.value = emptyCounts();
    emit("updateFeedCount", counts.value);
    return;
  }

  try {
    const response = await metadataClient.api.feed.getActivityCount({
      entityFqn: props.entityFqn,
      entityType: props.entityType,
    });
    counts.value = normalizeFeedCounts(response);
    emit("updateFeedCount", counts.value);
  } catch {
    counts.value = emptyCounts();
    emit("updateFeedCount", counts.value);
  }
}

async function loadFeeds(reset = true) {
  if (!props.entityFqn) {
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
    const response = await metadataClient.api.feed.listActivities({
      after: reset ? undefined : pagingAfter.value,
      entityFqn: props.entityFqn,
      entityType: props.entityType,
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
    mentionCount: 0,
    openTaskCount: 0,
    totalCount: 0,
    totalTasksCount: 0,
  };
}

function normalizeFeedCounts(response: FeedCountResponse): FeedCounts {
  const items = response.data?.length ? response.data : [response];
  return items.reduce((acc, item) => {
    const conversationCount = acc.conversationCount + (item.conversationCount ?? 0);
    const totalTasksCount =
      acc.totalTasksCount + (item.totalTasksCount ?? item.totalTaskCount ?? 0);
    const openTaskCount = acc.openTaskCount + (item.openTaskCount ?? 0);
    const closedTaskCount = acc.closedTaskCount + (item.closedTaskCount ?? 0);
    const mentionCount = acc.mentionCount + (item.mentionCount ?? 0);

    return {
      closedTaskCount,
      conversationCount,
      mentionCount,
      openTaskCount,
      totalCount:
        item.totalCount ?? item.total ?? item.count ?? conversationCount + totalTasksCount,
      totalTasksCount,
    };
  }, emptyCounts());
}

defineExpose({
  reloadFeeds,
});

void [
  ActivityFeedCard,
  Badge,
  Button,
  CheckCircle2Icon,
  Loader2Icon,
  MessageSquareTextIcon,
  RefreshCwIcon,
  RssIcon,
  Skeleton,
  Tabs,
  TabsList,
  TabsTrigger,
  activeTab,
  counts,
  emptyDescription,
  emptyTitle,
  error,
  feeds,
  loadFeeds,
  loading,
  loadingMore,
  pagingAfter,
  reloadFeeds,
  visibleTotal,
];
</script>

<template>
  <section class="flex h-full min-h-0 flex-1 flex-col overflow-hidden">
    <div class="mb-3 flex shrink-0 flex-wrap items-center justify-between gap-3 px-1">
      <div class="min-w-0">
        <h3 class="text-sm font-semibold">活动信息流</h3>
        <p class="truncate text-xs text-muted-foreground">评论、任务和实体变更记录</p>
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

        <Button size="sm" type="button" variant="outline" :disabled="loading || !entityFqn" @click="reloadFeeds">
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
          <h3 class="text-sm font-semibold">{{ emptyTitle }}</h3>
          <p class="text-sm text-muted-foreground">{{ emptyDescription }}</p>
        </div>
      </div>
    </div>

    <div class="min-h-0 flex-1 overflow-y-auto pr-2" v-else>
      <ActivityFeedCard class="mb-4" v-for="feed in feeds" :key="feed.id" :feed="feed" :is-last="feed.id === feeds.at(-1)?.id" />

      <div class="flex justify-center pb-2">
        <Button size="sm" type="button" variant="outline" v-if="pagingAfter" :disabled="loadingMore" @click="loadFeeds(false)">
          <Loader2Icon class="size-4 animate-spin" v-if="loadingMore" />
          加载更多
        </Button>
        <p class="text-center text-xs text-muted-foreground" v-else>已展示 {{ feeds.length }} / {{ visibleTotal || feeds.length }} 条</p>
      </div>
    </div>
  </section>
</template>
