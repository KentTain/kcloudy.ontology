<template>
  <component
    :is="props.embedded ? 'div' : 'main'"
    :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : 'flex h-full min-h-0 flex-col overflow-hidden bg-background'">
    <div class="shrink-0 border-b px-4 pb-3 pt-4">
      <div class="flex min-w-0 items-start gap-3">
        <div class="flex size-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <LayoutDashboardIcon class="size-5" />
        </div>
        <div class="min-w-0 space-y-1">
          <h1 class="truncate text-lg font-semibold" :title="displayName">{{ displayName }}</h1>
          <p class="truncate text-xs text-muted-foreground" :title="identity?.fullyQualifiedName || props.fqn">
            {{ identity?.fullyQualifiedName || props.fqn }}
          </p>
          <p class="truncate text-sm text-muted-foreground" v-if="identity?.description">{{ stripHtml(identity.description) }}</p>
        </div>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <h2 class="mt-3 text-base font-semibold">仪表板详情加载失败</h2>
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
        <TabsTrigger value="charts">图表</TabsTrigger>
      </TabsList>
      <div class="min-h-0 flex-1 overflow-y-auto pt-4">
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="overview">
          <div class="flex-1 overflow-y-auto pr-1">
            <DescriptionList :items="basicItems" bordered />
          </div>
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="charts">
          <div class="overflow-hidden rounded-lg border" v-if="chartRows.length" data-testid="dashboard-chart-table">
            <div class="grid grid-cols-[1.5fr_1fr_2fr] gap-3 border-b bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
              <span>图表名</span>
              <span>类型</span>
              <span>来源页</span>
            </div>
            <div
              class="grid grid-cols-[1.5fr_1fr_2fr] gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
              :key="`${chart.name}-${index}`"
              v-for="(chart, index) in chartRows">
              <span class="truncate font-medium" :title="chart.name">{{ chart.name || "-" }}</span>
              <span class="truncate text-muted-foreground">{{ chart.chartType || "-" }}</span>
              <span class="truncate text-muted-foreground" :title="chart.sourceUrl ?? ''">{{ chart.sourceUrl || "-" }}</span>
            </div>
          </div>
          <div
            class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center"
            v-else>
            <div>
              <InboxIcon class="mx-auto size-8 text-muted-foreground" />
              <p class="mt-2 text-sm text-muted-foreground">仪表板载荷未内嵌图表（H1）：采集写入 charts 后在此展示。</p>
            </div>
          </div>
        </TabsContent>
      </div>
    </Tabs>
  </component>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, InboxIcon, LayoutDashboardIcon, Loader2Icon } from "@lucide/vue";
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { DescriptionList, Tabs, TabsContent, TabsList, TabsTrigger, type DescriptionItem } from "@/components";
import { metadataClient } from "@/ontology/api/om";
import { stripHtml } from "../common/service-detail/service-detail-utils";

interface DashboardView {
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  name?: string;
  service?: { displayName?: string; name?: string };
  tags?: Array<{ displayName?: string; name?: string; tagFQN?: string }>;
  charts?: Array<{ chartType?: string; name?: string; sourceUrl?: string }>;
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
const identity = ref<DashboardView>();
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
    return requested === "charts" ? "charts" : "overview";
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

const chartRows = computed(() =>
  (Array.isArray(identity.value?.charts) ? identity.value?.charts : []).filter(
    (chart): chart is { chartType?: string; name?: string; sourceUrl?: string } =>
      Boolean(chart) && typeof chart === "object"
  )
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
  { label: "描述", value: identity.value?.description ? stripHtml(identity.value.description) : "-" },
]);

watch(
  () => props.fqn,
  async (fqn) => {
    if (!fqn) {
      errorMessage.value = "仪表板路径不合法";
      return;
    }
    const id = ++identityLoadId.value;
    loading.value = true;
    errorMessage.value = "";
    try {
      const response = await metadataClient.api.explore.getAssetDetail("dashboard", fqn);
      if (id !== identityLoadId.value) {
        return;
      }
      identity.value = response as DashboardView;
    } catch (error) {
      if (id !== identityLoadId.value) {
        return;
      }
      identity.value = undefined;
      errorMessage.value = error instanceof Error ? error.message : "仪表板详情加载失败";
    } finally {
      if (id === identityLoadId.value) {
        loading.value = false;
      }
    }
  },
  { immediate: true }
);
</script>
