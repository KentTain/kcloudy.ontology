<template>
  <component
    :is="props.embedded ? 'div' : 'main'"
    :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : 'flex h-full min-h-0 flex-col overflow-hidden bg-background'">
    <div class="shrink-0 border-b px-4 pb-3 pt-4">
      <div class="flex min-w-0 flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div class="flex min-w-0 items-start gap-3">
          <div class="flex size-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <BrainCircuitIcon class="size-5" />
          </div>
          <div class="min-w-0 space-y-1">
            <h1 class="truncate text-lg font-semibold" :title="displayName">{{ displayName }}</h1>
            <p class="truncate text-xs text-muted-foreground" :title="identity?.fullyQualifiedName || props.fqn">
              {{ identity?.fullyQualifiedName || props.fqn }}
            </p>
            <p class="truncate text-sm text-muted-foreground" v-if="identity?.description">{{ identity.description }}</p>
          </div>
          <Badge v-if="identity?.algorithm" class="h-6 px-2 leading-5" variant="secondary">{{ identity.algorithm }}</Badge>
        </div>
        <div class="flex shrink-0 items-center gap-2">
          <Button size="sm" type="button" variant="outline" @click="viewService">
            <ServerIcon class="size-4" />
            查看服务
          </Button>
          <Button v-if="writable" size="sm" type="button" variant="outline" data-testid="mlmodel-edit" @click="editOpen = true">
            <PencilIcon class="size-4" />
            编辑
          </Button>
        </div>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <h2 class="mt-3 text-base font-semibold">模型详情加载失败</h2>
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
        <TabsTrigger value="features">特征</TabsTrigger>
        <TabsTrigger value="detail">详情</TabsTrigger>
        <TabsTrigger value="activity">活动流</TabsTrigger>
      </TabsList>
      <div class="min-h-0 flex-1 pt-4">
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="overview">
          <div class="flex-1 overflow-y-auto pr-1">
            <DescriptionList :items="basicItems" bordered />
          </div>
        </TabsContent>

        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="features">
          <div class="overflow-hidden rounded-lg border" v-if="featureRows.length" data-testid="mlmodel-feature-table">
            <div class="grid grid-cols-[1.5fr_1fr_2fr] gap-3 border-b bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
              <span>特征名</span>
              <span>类型</span>
              <span>描述</span>
            </div>
            <div
              class="grid grid-cols-[1.5fr_1fr_2fr] gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
              :key="`${feature.name}-${index}`"
              v-for="(feature, index) in featureRows">
              <span class="truncate font-medium" :title="feature.name">{{ feature.name || "-" }}</span>
              <span class="truncate text-muted-foreground">{{ feature.dataType || "-" }}</span>
              <span class="truncate text-muted-foreground" :title="feature.description ?? ''">{{ feature.description || "-" }}</span>
            </div>
          </div>
          <div
            class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center"
            v-else>
            <div>
              <InboxIcon class="mx-auto size-8 text-muted-foreground" />
              <p class="mt-2 text-sm text-muted-foreground">模型载荷未携带特征列表：采集写入 mlFeatures 后在此展示。</p>
            </div>
          </div>
        </TabsContent>

        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="detail">
          <div class="flex flex-1 flex-col gap-4 overflow-y-auto pr-1">
            <div class="overflow-hidden rounded-lg border" v-if="hyperParameterEntries.length">
              <div class="grid grid-cols-[1fr_2fr] gap-3 border-b bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
                <span>超参数</span>
                <span>值</span>
              </div>
              <div
                class="grid grid-cols-[1fr_2fr] gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
                :key="entry.key"
                v-for="entry in hyperParameterEntries">
                <span class="truncate font-medium">{{ entry.key }}</span>
                <span class="break-all text-muted-foreground">{{ entry.value }}</span>
              </div>
            </div>
            <div
              class="flex min-h-32 items-center justify-center rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground"
              v-else>
              模型载荷未携带超参数。
            </div>
            <Collapsible v-model:open="rawOpen">
              <CollapsibleTrigger class="flex items-center gap-1 text-sm font-semibold">
                <ChevronRightIcon class="size-4 transition-transform" :class="{ 'rotate-90': rawOpen }" />
                完整载荷
              </CollapsibleTrigger>
              <CollapsibleContent>
                <pre class="mt-2 max-h-64 overflow-auto rounded-md border bg-muted/10 px-3 py-2 text-xs">{{ formatJson(identity) }}</pre>
              </CollapsibleContent>
            </Collapsible>
          </div>
        </TabsContent>

        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="activity">
          <div class="flex min-h-40 flex-1 items-center justify-center" v-if="activityLoading">
            <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
          </div>
          <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="activityError">
            <div>
              <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
              <p class="mt-2 text-sm text-muted-foreground">{{ activityError }}</p>
              <Button class="mt-3" size="sm" type="button" variant="outline" @click="loadActivity">重试</Button>
            </div>
          </div>
          <p class="text-sm text-muted-foreground" v-else-if="!activities.length">暂无活动记录；编辑模型后变更将在此留痕。</p>
          <div class="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto pr-1" v-else data-testid="mlmodel-activity-list">
            <div class="rounded-lg border px-4 py-3" :key="activity.id" v-for="activity in activities">
              <div class="flex items-center justify-between gap-3">
                <p class="min-w-0 flex-1 truncate text-sm" :title="activity.message">{{ activity.message || activity.about || "-" }}</p>
                <span class="shrink-0 text-xs text-muted-foreground">{{ formatTime(activity.threadTs ?? activity.updatedAt) }}</span>
              </div>
              <p class="mt-1 text-xs text-muted-foreground">{{ activity.createdByName || activity.createdBy || "-" }}</p>
            </div>
          </div>
        </TabsContent>
      </div>
    </Tabs>

    <MLModelEditDialog
      ref="editDialogRef"
      v-model:open="editOpen"
      :identity="identity"
      @saved="reloadIdentity" />
  </component>
</template>

<script lang="ts" setup>
import {
  AlertTriangleIcon,
  BrainCircuitIcon,
  ChevronRightIcon,
  InboxIcon,
  Loader2Icon,
  PencilIcon,
  ServerIcon,
} from "@lucide/vue";
import { computed, inject, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import { Badge, Button, DescriptionList, Tabs, TabsContent, TabsList, TabsTrigger, type DescriptionItem } from "@/components";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { metadataClient } from "@/ontology/api/om";
import { CONNECTION_SELECT_NODE_KEY } from "@/ontology/components/om/connections/connection-select-node";
import { resolveServicePermissions } from "../services-options";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import MLModelEditDialog from "./MLModelEditDialog.vue";

interface MlModelView {
  algorithm?: string;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  mlFeatures?: Array<{ dataType?: string; description?: string; name?: string }>;
  mlHyperParameters?: Record<string, unknown>;
  name?: string;
  service?: { displayName?: string; name?: string };
  tags?: Array<{ displayName?: string; name?: string; tagFQN?: string }>;
  target?: string;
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
const userStore = useMetadataUserStore();
const loading = ref(false);
const errorMessage = ref("");
const identity = ref<MlModelView>();
const identityLoadId = ref(0);
const embeddedTab = ref("overview");
const editOpen = ref(false);
const editDialogRef = ref<InstanceType<typeof MLModelEditDialog>>();
/** 连接库右内容区行选中回调（嵌入形态由骨架层 provide；整页形态为 undefined） */
const selectNode = inject(CONNECTION_SELECT_NODE_KEY, undefined);

const writable = computed(() => resolveServicePermissions(userStore.user).edit);
const activeTab = computed<string>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    if (
      requested === "features" ||
      requested === "detail" ||
      requested === "activity"
    ) {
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

const featureRows = computed(() =>
  (Array.isArray(identity.value?.mlFeatures) ? identity.value?.mlFeatures : []).filter(
    (feature): feature is { dataType?: string; description?: string; name?: string } =>
      Boolean(feature) && typeof feature === "object"
  )
);

const hyperParameterEntries = computed(() =>
  Object.entries(identity.value?.mlHyperParameters ?? {}).map(([key, value]) => ({
    key,
    value: typeof value === "object" ? JSON.stringify(value) : String(value),
  }))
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
  { label: "算法", value: identity.value?.algorithm || "-" },
  { label: "预测目标", value: identity.value?.target || "-" },
  { label: "描述", value: identity.value?.description || "-" },
]);

function formatTime(value?: number | null): string {
  if (!value) {
    return "-";
  }
  return new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(value)
  );
}

function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

/** 查看服务：嵌入态树内选中服务节点，整页态跳服务详情页 */
function viewService() {
  const serviceFqn = identity.value?.service?.fullyQualifiedName || identity.value?.service?.name;
  if (!serviceFqn) {
    return;
  }
  if (selectNode) {
    selectNode("service", serviceFqn, "ml-models");
    return;
  }
  void router.push(`/ontology/settings/service/ml-models/${encodeURIComponent(serviceFqn)}`);
}

function reloadIdentity() {
  void loadIdentity(props.fqn);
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
    errorMessage.value = "模型路径不合法";
    return;
  }
  const id = ++identityLoadId.value;
  loading.value = true;
  errorMessage.value = "";
  try {
    const response = await metadataClient.api.explore.getAssetDetail("mlmodel", fqn);
    if (id !== identityLoadId.value) {
      return;
    }
    identity.value = response as MlModelView;
  } catch (error) {
    if (id !== identityLoadId.value) {
      return;
    }
    identity.value = undefined;
    errorMessage.value = error instanceof Error ? error.message : "模型详情加载失败";
  } finally {
    if (id === identityLoadId.value) {
      loading.value = false;
    }
  }
  void loadActivity(fqn);
}

// ---------- 活动流（只读，复用实体活动流读面） ----------
const activityLoading = ref(false);
const activityError = ref("");
const activities = ref<
  Array<{
    about?: string;
    createdBy?: string;
    createdByName?: string | null;
    id: string;
    message?: string;
    threadTs?: number;
    updatedAt?: number;
  }>
>();
let activityLoadId = 0;

async function loadActivity(fqn: string) {
  if (!fqn) {
    return;
  }
  const id = ++activityLoadId;
  activityLoading.value = true;
  activityError.value = "";
  try {
    const response = await metadataClient.api.feed.listActivities({
      entityFqn: fqn,
      entityType: "mlmodel",
      limit: 20,
    });
    if (id !== activityLoadId) {
      return;
    }
    activities.value = response.data ?? [];
  } catch (error) {
    if (id !== activityLoadId) {
      return;
    }
    activityError.value = error instanceof Error ? error.message : "活动流加载失败";
  } finally {
    if (id === activityLoadId) {
      activityLoading.value = false;
    }
  }
}
</script>
