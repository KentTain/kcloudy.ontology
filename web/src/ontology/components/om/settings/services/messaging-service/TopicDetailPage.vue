<template>
  <component
    :is="props.embedded ? 'div' : 'main'"
    :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : 'flex h-full min-h-0 flex-col overflow-hidden bg-background'">
    <div class="shrink-0 border-b px-4 pb-3 pt-4">
      <div class="flex min-w-0 items-start gap-3">
        <div class="flex size-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <MessageSquareIcon class="size-5" />
        </div>
        <div class="min-w-0 space-y-1">
          <h1 class="truncate text-lg font-semibold" :title="displayName">{{ displayName }}</h1>
          <p class="truncate text-xs text-muted-foreground" :title="identity?.fullyQualifiedName || props.fqn">
            {{ identity?.fullyQualifiedName || props.fqn }}
          </p>
          <p class="truncate text-sm text-muted-foreground" v-if="identity?.description">{{ identity.description }}</p>
        </div>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <h2 class="mt-3 text-base font-semibold">主题详情加载失败</h2>
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
      </div>
    </div>

    <Tabs
      v-else
      class="flex min-h-0 flex-1 flex-col gap-0 px-4 pb-4"
      :model-value="activeTab"
      @update:model-value="(value) => (activeTab = String(value))">
      <TabsList class="w-fit max-w-full flex-wrap">
        <TabsTrigger value="overview">概览</TabsTrigger>
        <TabsTrigger value="schema">字段结构</TabsTrigger>
        <TabsTrigger value="config">配置</TabsTrigger>
        <TabsTrigger value="sampleData">样本数据</TabsTrigger>
      </TabsList>
      <div class="min-h-0 flex-1 pt-4">
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="overview">
          <div class="flex-1 overflow-y-auto pr-1">
            <div class="flex flex-col gap-4">
              <DescriptionList :items="basicItems" bordered />
              <DescriptionList v-if="configSummary.length" :items="configSummary" bordered />
            </div>
          </div>
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="schema">
          <TopicSchemaTab :fields="identity?.fields" />
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="config">
          <div class="overflow-hidden rounded-lg border" v-if="configEntries.length">
            <div class="grid grid-cols-[1fr_2fr] gap-3 border-b bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
              <span>配置项</span>
              <span>值</span>
            </div>
            <div
              class="grid grid-cols-[1fr_2fr] gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
              :key="entry.key"
              v-for="entry in configEntries">
              <span class="truncate font-medium">{{ entry.key }}</span>
              <span class="break-all text-muted-foreground">{{ entry.value }}</span>
            </div>
          </div>
          <div
            class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center"
            v-else>
            <div>
              <InboxIcon class="mx-auto size-8 text-muted-foreground" />
              <p class="mt-2 text-sm text-muted-foreground">摄取执行未写入主题配置（H2）：配置键值暂缺。</p>
            </div>
          </div>
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="sampleData">
          <TopicSampleDataTab :topic-id="identity?.id ?? ''" />
        </TabsContent>
      </div>
    </Tabs>
  </component>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, InboxIcon, Loader2Icon, MessageSquareIcon } from "@lucide/vue";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { DescriptionList, Tabs, TabsContent, TabsList, TabsTrigger, type DescriptionItem } from "@/components";
import { type TopicSchemaField, metadataClient } from "@/ontology/api/om";
import { tagLabel } from "../common/service-detail/service-detail-utils";
import TopicSampleDataTab from "./TopicSampleDataTab.vue";
import TopicSchemaTab from "./TopicSchemaTab.vue";

interface TopicEntityView {
  config?: Record<string, unknown>;
  description?: string;
  displayName?: string;
  fields?: TopicSchemaField[];
  fullyQualifiedName?: string;
  id?: string;
  maxMessageSize?: number;
  name?: string;
  partitions?: number;
  retentionSize?: number;
  retentionTime?: number;
  service?: { displayName?: string; fullyQualifiedName?: string; name?: string };
  tags?: Array<{ displayName?: string; name?: string; tagFQN?: string }>;
}

const props = withDefaults(
  defineProps<{
    /** 嵌入形态（连接库右内容区）：页签本地态，不写路由与面包屑 */
    embedded?: boolean;
    fqn: string;
  }>(),
  {
    embedded: false,
  }
);

const route = useRoute();
const router = useRouter();
const loading = ref(false);
const errorMessage = ref("");
const identity = ref<TopicEntityView>();
const embeddedTab = ref("overview");

const activeTab = computed<string>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    if (requested === "schema" || requested === "config" || requested === "sampleData") {
      return requested;
    }
    return "overview";
  },
  set(value) {
    if (props.embedded) {
      embeddedTab.value = value;
      return;
    }
    void router.replace({
      path: route.path,
      query: { ...route.query, detailTab: value },
    });
  },
});

const displayName = computed(
  () => identity.value?.displayName || identity.value?.name || props.fqn
);

const basicItems = computed<DescriptionItem[]>(() => [
  { label: "名称", value: identity.value?.name },
  { label: "显示名", value: identity.value?.displayName },
  {
    label: "服务归属",
    value: identity.value?.service
      ? identity.value.service.displayName || identity.value.service.name
      : "--",
  },
  {
    label: "标签",
    value: identity.value?.tags?.length
      ? identity.value.tags.map((tag) => tagLabel(tag as never)).join(", ")
      : "-",
  },
  { label: "描述", value: identity.value?.description || "--" },
]);

/** 概览关键配置摘要（保留期、分区数等，缺失省略） */
const configSummary = computed<DescriptionItem[]>(() => {
  const labels: Array<[key: string, label: string]> = [
    ["partitions", "分区数"],
    ["retentionTime", "保留期"],
    ["retentionSize", "保留容量"],
    ["maxMessageSize", "最大消息体积"],
  ];
  const items: DescriptionItem[] = [];
  for (const [key, label] of labels) {
    const value = configRawValue(key);
    if (value !== null && value !== undefined && value !== "") {
      items.push({ label, value: String(value) });
    }
  }
  return items;
});

const configEntries = computed(() => {
  const entries: Array<{ key: string; value: string }> = [];
  const seen = new Set<string>();
  const push = (key: string, value: unknown) => {
    if (!key || seen.has(key) || value === null || value === undefined || value === "") {
      return;
    }
    seen.add(key);
    entries.push({ key, value: typeof value === "object" ? JSON.stringify(value) : String(value) });
  };
  for (const [key, value] of Object.entries(identity.value?.config ?? {})) {
    push(key, value);
  }
  for (const key of ["partitions", "retentionTime", "retentionSize", "maxMessageSize"]) {
    push(key, (identity.value as unknown as Record<string, unknown>)?.[key]);
  }
  return entries;
});

function configRawValue(key: string): unknown {
  const fromConfig = identity.value?.config?.[key];
  if (fromConfig !== null && fromConfig !== undefined && fromConfig !== "") {
    return fromConfig;
  }
  return (identity.value as unknown as Record<string, unknown>)?.[key];
}

watch(
  () => props.fqn,
  async (fqn) => {
    if (!fqn) {
      errorMessage.value = "主题路径不合法";
      return;
    }
    loading.value = true;
    errorMessage.value = "";
    try {
      identity.value = (await metadataClient.api.topic.getTopicByFqn(fqn)) as TopicEntityView;
    } catch (error) {
      identity.value = undefined;
      errorMessage.value = error instanceof Error ? error.message : "主题详情加载失败";
    } finally {
      loading.value = false;
    }
  },
  { immediate: true }
);
</script>
