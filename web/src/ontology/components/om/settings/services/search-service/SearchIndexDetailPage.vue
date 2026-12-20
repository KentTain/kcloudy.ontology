<template>
  <component
    :is="props.embedded ? 'div' : 'main'"
    :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : 'flex h-full min-h-0 flex-col overflow-hidden bg-background'">
    <div class="shrink-0 border-b px-4 pb-3 pt-4">
      <div class="flex min-w-0 items-start gap-3">
        <div class="flex size-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <SearchIcon class="size-5" />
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
        <h2 class="mt-3 text-base font-semibold">搜索索引详情加载失败</h2>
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
        <TabsTrigger value="fields">字段</TabsTrigger>
      </TabsList>
      <div class="min-h-0 flex-1 pt-4">
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="overview">
          <div class="flex flex-1 flex-col gap-4 overflow-y-auto pr-1">
            <DescriptionList :items="basicItems" bordered />
            <div class="grid gap-3 sm:grid-cols-2" v-if="hasTuning">
              <StatCard compact label="检索字段" :value="identity?.searchTerm || '-'" />
              <StatCard compact label="权重" :value="identity?.boost ?? '-'" />
            </div>
            <p class="text-sm text-muted-foreground" v-else>载荷未携带检索调优参数（searchTerm/boost）。</p>
          </div>
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="fields">
          <div class="overflow-hidden rounded-lg border" v-if="fieldRows.length" data-testid="search-index-field-table">
            <div class="grid grid-cols-[1.5fr_1fr_2fr] gap-3 border-b bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
              <span>字段名</span>
              <span>类型</span>
              <span>描述</span>
            </div>
            <div
              class="grid grid-cols-[1.5fr_1fr_2fr] gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
              :key="`${field.name}-${index}`"
              v-for="(field, index) in fieldRows">
              <span class="truncate font-medium" :title="field.name">{{ field.name || "-" }}</span>
              <span class="truncate text-muted-foreground">{{ field.dataType || "-" }}</span>
              <span class="truncate text-muted-foreground" :title="field.description ?? ''">{{ field.description || "-" }}</span>
            </div>
          </div>
          <div
            class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center"
            v-else>
            <div>
              <InboxIcon class="mx-auto size-8 text-muted-foreground" />
              <p class="mt-2 text-sm text-muted-foreground">载荷未携带字段结构：采集写入 fields 后在此展示。</p>
            </div>
          </div>
        </TabsContent>
      </div>
    </Tabs>
  </component>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, InboxIcon, Loader2Icon, SearchIcon } from "@lucide/vue";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { DescriptionList, StatCard, Tabs, TabsContent, TabsList, TabsTrigger, type DescriptionItem } from "@/components";
import { metadataClient } from "@/ontology/api/om";

interface SearchIndexView {
  boost?: number;
  description?: string;
  displayName?: string;
  fields?: Array<{ dataType?: string; description?: string; name?: string }>;
  fullyQualifiedName?: string;
  name?: string;
  searchTerm?: string;
  service?: { displayName?: string; name?: string };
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
const identity = ref<SearchIndexView>();
const identityLoadId = ref(0);
const embeddedTab = ref("overview");

const activeTab = computed<string>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    return requested === "fields" ? "fields" : "overview";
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

const fieldRows = computed(() =>
  (Array.isArray(identity.value?.fields) ? identity.value?.fields : []).filter(
    (field): field is { dataType?: string; description?: string; name?: string } =>
      Boolean(field) && typeof field === "object"
  )
);

const hasTuning = computed(
  () => Boolean(identity.value?.searchTerm) || identity.value?.boost !== undefined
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

watch(
  () => props.fqn,
  (fqn) => {
    void loadIdentity(fqn);
  },
  { immediate: true }
);

async function loadIdentity(fqn: string) {
  if (!fqn) {
    errorMessage.value = "搜索索引路径不合法";
    return;
  }
  const id = ++identityLoadId.value;
  loading.value = true;
  errorMessage.value = "";
  try {
    const response = await metadataClient.api.explore.getAssetDetail("searchIndex", fqn);
    if (id !== identityLoadId.value) {
      return;
    }
    identity.value = response as SearchIndexView;
  } catch (error) {
    if (id !== identityLoadId.value) {
      return;
    }
    identity.value = undefined;
    errorMessage.value = error instanceof Error ? error.message : "搜索索引详情加载失败";
  } finally {
    if (id === identityLoadId.value) {
      loading.value = false;
    }
  }
}
</script>
