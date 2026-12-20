<template>
  <component
    :is="props.embedded ? 'div' : 'main'"
    :class="props.embedded ? 'flex h-full min-h-0 flex-col overflow-hidden' : 'flex h-full min-h-0 flex-col overflow-hidden bg-background'">
    <!-- 整页态面包屑由骨架层统一处理，此处仅页头 -->
    <div class="shrink-0 border-b px-4 pb-3 pt-4">
      <div class="flex min-w-0 flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div class="flex min-w-0 items-start gap-3">
          <div class="flex size-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <WorkflowIcon class="size-5" />
          </div>
          <div class="min-w-0 space-y-1">
            <h1 class="truncate text-lg font-semibold" :title="displayName">{{ displayName }}</h1>
            <p class="truncate text-xs text-muted-foreground" :title="identity?.fullyQualifiedName || props.fqn">
              {{ identity?.fullyQualifiedName || props.fqn }}
            </p>
          </div>
          <Badge v-if="pipelineTypeLabel" class="h-6 px-2 leading-5" variant="secondary">{{ pipelineTypeLabel }}</Badge>
        </div>
        <div class="flex shrink-0 items-center gap-2">
          <Button size="sm" type="button" variant="outline" @click="viewService">
            <ServerIcon class="size-4" />
            查看服务
          </Button>
          <Button v-if="writable" size="sm" type="button" variant="outline" @click="triggerCollection">
            <PlayIcon class="size-4" />
            触发采集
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
        <h2 class="mt-3 text-base font-semibold">工作流详情加载失败</h2>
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
        <TabsTrigger value="executions">执行记录</TabsTrigger>
        <TabsTrigger value="tasks">任务编排</TabsTrigger>
        <TabsTrigger value="observability">可观测</TabsTrigger>
      </TabsList>
      <div class="min-h-0 flex-1 pt-4">
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="overview">
          <div class="flex-1 overflow-y-auto pr-1">
            <div class="flex flex-col gap-4">
              <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <StatCard :loading="statsLoading" compact label="执行总数" :value="metrics?.totalRuns ?? 0" />
                <StatCard :loading="statsLoading" compact label="成功" :value="metrics?.successful ?? 0" />
                <StatCard :loading="statsLoading" compact label="失败" :value="metrics?.failed ?? 0" />
                <StatCard
                  :loading="statsLoading"
                  compact
                  label="其他状态"
                  :value="(metrics?.pending ?? 0) + (metrics?.skipped ?? 0)" />
              </div>

              <DescriptionList :items="basicItems" bordered />

              <div class="grid gap-4 lg:grid-cols-2">
                <div class="rounded-lg border p-4">
                  <h3 class="mb-3 text-sm font-medium">执行趋势（成功 / 失败）</h3>
                  <InsightLineChart :series="executionSeries" />
                </div>
                <div class="rounded-lg border p-4">
                  <h3 class="mb-3 text-sm font-medium">运行时长趋势（ms）</h3>
                  <InsightLineChart :series="runtimeSeries" />
                </div>
              </div>
            </div>
          </div>
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="executions">
          <PipelineExecutionsTab :fqn="props.fqn" />
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="tasks">
          <PipelineTasksDag :fqn="props.fqn" />
        </TabsContent>
        <TabsContent class="mt-0 flex h-full min-h-0 flex-col" value="observability">
          <PipelineObservabilityTab :fqn="props.fqn" />
        </TabsContent>
      </div>
    </Tabs>
  </component>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, PlayIcon, ServerIcon, WorkflowIcon } from "@lucide/vue";
import { computed, inject, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import {
  Badge,
  Button,
  DescriptionList,
  StatCard,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  type DescriptionItem,
} from "@/components";
import {
  type IngestionPipelineEntity,
  type PipelineExecutionTrendResponse,
  type PipelineMetricsSummary,
  type PipelineRuntimeTrendResponse,
  metadataClient,
} from "@/ontology/api/om";
import { CONNECTION_SELECT_NODE_KEY } from "@/ontology/components/om/connections/connection-select-node";
import InsightLineChart from "@/ontology/components/om/data-insights/InsightLineChart.vue";
import { INGESTION_PIPELINE_FIELDS, entityReferencesText } from "../common/service-detail/service-detail-utils";
import { pipelineTypeDisplayName, resolveServicePermissions } from "../services-options";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import PipelineExecutionsTab from "./PipelineExecutionsTab.vue";
import PipelineObservabilityTab from "./PipelineObservabilityTab.vue";
import PipelineTasksDag from "./PipelineTasksDag.vue";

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
const identity = ref<IngestionPipelineEntity>();
const metrics = ref<PipelineMetricsSummary>();
const statsLoading = ref(false);
const executionTrend = ref<PipelineExecutionTrendResponse>();
const runtimeTrend = ref<PipelineRuntimeTrendResponse>();
const embeddedTab = ref("overview");
/** 连接库右内容区行选中回调（嵌入形态由骨架层 provide；整页形态为 undefined） */
const selectNode = inject(CONNECTION_SELECT_NODE_KEY, undefined);

const writable = computed(() => resolveServicePermissions(userStore.user).editPipelines);
const activeTab = computed<string>({
  get() {
    if (props.embedded) {
      return embeddedTab.value;
    }
    const requested = Array.isArray(route.query.detailTab)
      ? route.query.detailTab[0]
      : route.query.detailTab;
    if (requested === "executions" || requested === "tasks" || requested === "observability") {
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
const pipelineTypeLabel = computed(() => pipelineTypeDisplayName(identity.value?.pipelineType));

const basicItems = computed<DescriptionItem[]>(() => [
  { label: "名称", value: identity.value?.name },
  { label: "显示名", value: identity.value?.displayName },
  { label: "服务归属", value: serviceDisplayNameText.value },
  { label: "负责人", value: entityReferencesText(identity.value?.owners) },
  { label: "任务调度", value: identity.value?.airflowConfig?.scheduleInterval || "未配置" },
  { label: "描述", value: identity.value?.description || "--" },
]);

const serviceDisplayNameText = computed(() => {
  const service = identity.value?.service;
  return service ? service.displayName || service.name || "--" : "--";
});

const executionSeries = computed(() => buildStatusSeries(executionTrend.value));
const runtimeSeries = computed(() => {
  const points = (runtimeTrend.value?.data ?? []).map((item) => ({
    label: item.date,
    ts: new Date(`${item.date}T00:00:00Z`).getTime(),
    value: item.avgRuntime,
  }));
  return [{ color: "#2563eb", name: "平均时长 (ms)", points }];
});

function buildStatusSeries(response?: PipelineExecutionTrendResponse) {
  const data = response?.data ?? [];
  return [
    {
      color: "#059669",
      name: "成功",
      points: data.map((item) => ({
        label: item.date,
        ts: new Date(`${item.date}T00:00:00Z`).getTime(),
        value: item.successful,
      })),
    },
    {
      color: "#dc2626",
      name: "失败",
      points: data.map((item) => ({
        label: item.date,
        ts: new Date(`${item.date}T00:00:00Z`).getTime(),
        value: item.failed,
      })),
    },
  ];
}

let identityLoadId = 0;
let statsLoadId = 0;

watch(
  () => props.fqn,
  async (fqn) => {
    if (!fqn) {
      errorMessage.value = "工作流路径不合法";
      return;
    }
    const id = ++identityLoadId;
    loading.value = true;
    errorMessage.value = "";
    try {
      const response = await metadataClient.api.settingsServices.getIngestionPipelineByFqn(fqn, {
        fields: INGESTION_PIPELINE_FIELDS,
      });
      if (id !== identityLoadId) {
        return;
      }
      identity.value = response;
    } catch (error) {
      if (id !== identityLoadId) {
        return;
      }
      identity.value = undefined;
      errorMessage.value = error instanceof Error ? error.message : "工作流详情加载失败";
    } finally {
      if (id === identityLoadId) {
        loading.value = false;
      }
    }
    void loadStats(fqn);
  },
  { immediate: true }
);

async function loadStats(fqn: string) {
  const id = ++statsLoadId;
  statsLoading.value = true;
  const [metricsResult, executionResult, runtimeResult] = await Promise.allSettled([
    metadataClient.api.pipeline.getPipelineMetrics({ pipelineFqn: fqn }),
    metadataClient.api.pipeline.getPipelineExecutionTrend({ pipelineFqn: fqn }),
    metadataClient.api.pipeline.getPipelineRuntimeTrend({ pipelineFqn: fqn }),
  ]);
  if (id !== statsLoadId) {
    return;
  }
  if (metricsResult.status === "fulfilled") {
    metrics.value = metricsResult.value;
  }
  if (executionResult.status === "fulfilled") {
    executionTrend.value = executionResult.value;
  }
  if (runtimeResult.status === "fulfilled") {
    runtimeTrend.value = runtimeResult.value;
  }
  statsLoading.value = false;
}

/** 查看服务：嵌入态树内选中服务节点，整页态跳服务详情页 */
function viewService() {
  const serviceFqn = identity.value?.service?.fullyQualifiedName || identity.value?.service?.name;
  if (!serviceFqn) {
    return;
  }
  if (selectNode) {
    selectNode("service", serviceFqn, "pipelines");
    return;
  }
  void router.push(
    `/ontology/settings/service/pipelines/${encodeURIComponent(serviceFqn)}`
  );
}

/** 触发采集（H3）：跳既有采集任务入口，不新建触发流程 */
function triggerCollection() {
  void router.push("/ontology/ingestion-tasks");
}
</script>
