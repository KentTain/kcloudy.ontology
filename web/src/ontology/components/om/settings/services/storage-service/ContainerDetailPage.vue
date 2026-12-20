<template>
  <component
    :is="props.embedded ? 'div' : 'main'"
    :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : 'flex h-full min-h-0 flex-col overflow-hidden bg-background'">
    <div class="shrink-0 border-b px-4 pb-3 pt-4">
      <div class="flex min-w-0 items-start gap-3">
        <div class="flex size-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <ArchiveIcon class="size-5" />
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
        <h2 class="mt-3 text-base font-semibold">容器详情加载失败</h2>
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
        <TabsTrigger value="dataModel">数据模型</TabsTrigger>
      </TabsList>
      <div class="min-h-0 flex-1 pt-4">
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="overview">
          <div class="flex flex-1 flex-col gap-4 overflow-y-auto pr-1">
            <DescriptionList :items="basicItems" bordered />
            <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" v-if="hasProfile">
              <StatCard compact label="对象数量" :value="identity?.numberOfObjects ?? '-'" />
              <StatCard compact label="存储大小" :value="formatSize(identity?.size)" />
              <StatCard compact label="分区" :value="identity?.partitioned ? '是' : '否'" />
              <StatCard compact label="文件格式" :value="formatList(identity?.fileFormats)" />
            </div>
            <p class="text-sm text-muted-foreground" v-else>
              载荷未携带存储画像（H1）：对象数量、大小与格式随采集写入后在此展示。
            </p>
          </div>
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="dataModel">
          <Collapsible v-model:open="modelOpen" v-if="hasDataModel">
            <CollapsibleTrigger class="flex items-center gap-1 text-sm font-semibold">
              <ChevronRightIcon class="size-4 transition-transform" :class="{ 'rotate-90': modelOpen }" />
              数据模型 JSON
            </CollapsibleTrigger>
            <CollapsibleContent>
              <pre class="mt-2 max-h-96 overflow-auto rounded-md border bg-muted/10 px-3 py-2 text-xs" data-testid="container-data-model">{{ formatJson(identity?.dataModel) }}</pre>
            </CollapsibleContent>
          </Collapsible>
          <div
            class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center"
            v-else>
            <div>
              <InboxIcon class="mx-auto size-8 text-muted-foreground" />
              <p class="mt-2 text-sm text-muted-foreground">载荷未携带数据模型。</p>
            </div>
          </div>
        </TabsContent>
      </div>
    </Tabs>
  </component>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, ArchiveIcon, ChevronRightIcon, InboxIcon, Loader2Icon } from "@lucide/vue";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { DescriptionList, StatCard, Tabs, TabsContent, TabsList, TabsTrigger, type DescriptionItem } from "@/components";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { metadataClient } from "@/ontology/api/om";

interface ContainerView {
  dataModel?: Record<string, unknown>;
  description?: string;
  displayName?: string;
  fileFormats?: string[];
  fullyQualifiedName?: string;
  name?: string;
  numberOfObjects?: number;
  partitioned?: boolean;
  service?: { displayName?: string; name?: string };
  size?: number;
  tags?: Array<{ displayName?: string; name?: string; tagFQN?: string }>;
  [key: string]: unknown;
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
const identity = ref<ContainerView>();
const identityLoadId = ref(0);
const embeddedTab = ref("overview");
const modelOpen = ref(false);

const activeTab = computed<string>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    return requested === "dataModel" ? "dataModel" : "overview";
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

const hasProfile = computed(() => {
  const item = identity.value;
  return (
    item?.numberOfObjects !== undefined ||
    item?.size !== undefined ||
    (Array.isArray(item?.fileFormats) && item.fileFormats.length > 0) ||
    item?.partitioned !== undefined
  );
});

const hasDataModel = computed(
  () => Boolean(identity.value?.dataModel) && typeof identity.value?.dataModel === "object"
);

const basicItems = computed<DescriptionItem[]>(() => [
  { label: "名称", value: identity.value?.name },
  { label: "显示名", value: identity.value?.displayName },
  {
    label: "服务归属",
    value: identity.value?.service
      ? identity.value.service.displayName || identity.value.service.name
      : "-",
  },
  {
    label: "标签",
    value: identity.value?.tags?.length
      ? identity.value.tags.map((tag) => tag.displayName || tag.name || tag.tagFQN).join(", ")
      : "-",
  },
  { label: "描述", value: identity.value?.description || "-" },
]);

function formatSize(bytes?: number): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes) || bytes < 0) {
    return "-";
  }
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 }).format(value)} ${units[unit]}`;
}

function formatList(values?: string[]): string {
  return values?.length ? values.join("、") : "-";
}

function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

watch(
  () => props.fqn,
  (fqn) => {
    void loadIdentity(fqn);
  },
  { immediate: true }
);

async function loadIdentity(fqn: string) {
  if (!fqn) {
    errorMessage.value = "容器路径不合法";
    return;
  }
  const id = ++identityLoadId.value;
  loading.value = true;
  errorMessage.value = "";
  try {
    const response = await metadataClient.api.explore.getAssetDetail("container", fqn);
    if (id !== identityLoadId.value) {
      return;
    }
    identity.value = response as ContainerView;
  } catch (error) {
    if (id !== identityLoadId.value) {
      return;
    }
    identity.value = undefined;
    errorMessage.value = error instanceof Error ? error.message : "容器详情加载失败";
  } finally {
    if (id === identityLoadId.value) {
      loading.value = false;
    }
  }
}
</script>
