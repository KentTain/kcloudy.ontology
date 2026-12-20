<template>
  <section class="pb-0">
    <div class="mb-4 overflow-hidden rounded-lg border bg-background">
      <div class="border-b bg-muted/60 px-4 py-3">
        <h2 class="text-sm font-medium">基础信息</h2>
      </div>

      <div class="grid md:grid-cols-2">
        <div
          class="flex min-w-0 items-start justify-between gap-4 border-border/70 px-4 py-3"
          v-for="(row, index) in basicInfoRows"
          :key="row.key"
          :class="[
            isLastBasicInfoGridRow(index) ? '' : 'border-b',
            row.multiline ? 'md:col-span-2' : 'md:odd:border-r',
          ]">
          <p class="shrink-0 truncate text-[13px] font-medium text-muted-foreground">{{ row.label }}:</p>
          <div class="flex min-w-0 flex-1 flex-wrap justify-end gap-1.5" v-if="row.items">
            <Badge class="max-w-full h-6 px-2 leading-5 rounded-lg" v-for="item in row.items" :key="item.key" :title="item.label" :variant="item.variant">
              <span class="truncate">{{ item.label }}</span>
            </Badge>
            <span class="text-sm text-muted-foreground" v-if="row.items.length === 0">-</span>
          </div>
          <p
            class="min-w-0 flex-1 text-right text-sm leading-6"
            v-else
            :class="row.multiline ? 'whitespace-pre-wrap wrap-break-word text-left text-foreground' : 'truncate font-medium text-foreground'"
            :title="row.value">
            {{ row.value }}
          </p>
        </div>
      </div>
    </div>

    <div class="grid gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(260px,1fr)]">
      <div class="grid min-w-0 gap-4">
        <div class="rounded-lg border bg-background p-4">
          <div class="flex items-center justify-between gap-3">
            <div>
              <h2 class="text-sm font-semibold">代理状态</h2>
              <p class="mt-1 text-xs text-muted-foreground">仅展示已有运行记录的代理类型。</p>
            </div>
            <Loader2Icon class="size-4 animate-spin text-muted-foreground" v-if="agentLoading" />
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-else>{{ agentStatusItems.length }}</Badge>
          </div>
          <div class="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            <div
              class="rounded-md border border-dashed px-3 py-8 text-center text-sm text-muted-foreground md:col-span-2 xl:col-span-3"
              v-if="!agentLoading && agentStatusItems.length === 0">
              暂无代理运行记录
            </div>
            <template v-else>
              <div class="rounded-md bg-muted/80 p-3" v-for="item in agentStatusItems" :key="item.type">
                <div class="flex items-center justify-between gap-2">
                  <div class="flex min-w-0 items-center gap-2">
                    <component class="size-4 shrink-0 text-muted-foreground" :is="item.icon" />
                    <span class="truncate text-sm font-medium">{{ item.label }}</span>
                  </div>
                  <Badge :class="item.className" :variant="item.variant">{{ item.status }}</Badge>
                </div>
                <p class="mt-2 truncate text-xs text-muted-foreground">{{ item.subtitle }}</p>
              </div>
            </template>
          </div>
        </div>

        <div class="rounded-lg border bg-background p-4">
          <div class="flex items-center justify-between gap-3">
            <div>
              <h2 class="text-sm font-semibold">平台见解</h2>
              <p class="mt-1 text-xs text-muted-foreground">最近 7 天服务级覆盖率指标。</p>
            </div>
            <Loader2Icon class="size-4 animate-spin text-muted-foreground" v-if="loading" />
          </div>
          <div class="mt-4 rounded-md border border-dashed px-3 py-8 text-center text-sm text-muted-foreground" v-if="!loading && hasNoPlatformInsights">
            暂无平台见解数据
          </div>
          <div class="mt-4 grid gap-3 md:grid-cols-2" v-else :class="isApiService ? 'xl:grid-cols-4' : 'xl:grid-cols-5'">
            <StatCard
              v-for="metric in platformMetrics"
              :key="metric.name"
              compact
              :label="metric.label"
              :value="metric.value"
              :change="metric.change"
              :change-type="metric.changeType"
              :accent="metric.accent"
            />
          </div>
        </div>
      </div>

      <div class="rounded-lg border bg-background p-4">
        <div class="flex items-center justify-between gap-3">
          <div>
            <h2 class="text-sm font-semibold">所有数据资产</h2>
            <p class="mt-1 text-xs text-muted-foreground">服务下资产类型聚合。</p>
          </div>
          <component class="size-4 text-muted-foreground" :is="assetSummaryIcon" />
        </div>
        <div class="mt-4 grid gap-2">
          <div class="flex min-h-32 items-center justify-center" v-if="totalAssetsLoading">
            <Loader2Icon class="size-5 animate-spin text-muted-foreground" />
          </div>
          <div class="rounded-md border border-dashed px-3 py-8 text-center text-sm text-destructive" v-else-if="totalAssetsError">
            {{ totalAssetsError }}
          </div>
          <div class="rounded-md border border-dashed px-3 py-8 text-center text-sm text-muted-foreground" v-else-if="totalAssets.length === 0">
            暂无资产统计
          </div>
          <div class="flex items-center justify-between rounded-md border px-3 py-2" v-for="asset in totalAssets" v-else :key="asset.type">
            <span class="flex min-w-0 items-center gap-2 text-sm">
              <component class="size-4 shrink-0 text-muted-foreground" :is="asset.icon" />
              <span class="truncate">{{ asset.label }}</span>
            </span>
            <span class="text-sm font-semibold">{{ asset.count }}</span>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script lang="ts" setup>
import {
  BarChart3Icon,
  Columns3Icon,
  DatabaseIcon,
  FileTextIcon,
  GaugeIcon,
  GitBranchIcon,
  Loader2Icon,
  ScrollTextIcon,
  SearchCodeIcon,
  Table2Icon,
  TagsIcon,
  WorkflowIcon,
} from "lucide-vue-next";
import { type Component, computed, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { StatCard, type StatCardAccent } from "@/components";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import {
  type DataInsightCustomChartResult,
  type IngestionPipelineEntity,
  metadataClient,
  type PipelineStatus,
  type ServiceCategory,
  type ServiceEntity,
  type SettingsEntityReference,
  type SettingsTagLabel,
  type SystemChartType,
} from "@/ontology/api/om";
import {
  formatCount,
  getNonSystemTags,
  getTierTag,
  INGESTION_PIPELINE_FIELDS,
  latestRunFromPipeline,
  normalizeRunHistory,
  rowKey,
  serviceDisplayName,
  stripHtml,
  tagLabel,
} from "../service-detail/service-detail-utils";
import { PLATFORM_INSIGHT_CHARTS, summarizePlatformInsight } from "./service-insights-utils";

const props = withDefaults(
  defineProps<{
    pipelines: IngestionPipelineEntity[];
    service: ServiceEntity;
    serviceCategory?: ServiceCategory;
  }>(),
  {
    serviceCategory: "databaseServices",
  }
);

const CHART_NAMES = PLATFORM_INSIGHT_CHARTS.map((chart) => chart.type);
const DATABASE_ASSET_TYPES = [
  { icon: DatabaseIcon, label: "数据库", type: "database" },
  { icon: GitBranchIcon, label: "数据库结构", type: "databaseSchema" },
  { icon: ScrollTextIcon, label: "存储过程", type: "storedProcedure" },
  { icon: Table2Icon, label: "数据表", type: "table" },
  { icon: Columns3Icon, label: "列", type: "tableColumn" },
  { icon: SearchCodeIcon, label: "查询", type: "query" },
];
const API_ASSET_TYPES = [
  { icon: FileTextIcon, label: "API 集合", type: "apiCollection" },
  { icon: SearchCodeIcon, label: "API 端点", type: "apiEndpoint" },
];
const DATABASE_AGENT_TYPES = [
  { icon: FileTextIcon, label: "元数据", type: "metadata" },
  { icon: BarChart3Icon, label: "使用率", type: "usage" },
  { icon: GitBranchIcon, label: "血缘关系", type: "lineage" },
  { icon: GaugeIcon, label: "分析器", type: "profiler" },
  { icon: TagsIcon, label: "自动分类", type: "autoClassification" },
  { icon: WorkflowIcon, label: "dbt", type: "dbt" },
];
const API_AGENT_TYPES = [{ icon: FileTextIcon, label: "元数据", type: "metadata" }];

type BadgeVariant = NonNullable<BadgeVariants["variant"]>;

interface DisplayBadgeItem {
  key: string;
  label: string;
  variant: BadgeVariant;
}

interface BasicInfoRow {
  items?: DisplayBadgeItem[];
  key: string;
  label: string;
  multiline?: boolean;
  value?: string;
}

interface AgentStatusItem {
  className: string;
  icon: Component;
  label: string;
  status: string;
  subtitle: string;
  type: string;
  variant: BadgeVariant;
}

const loading = ref(false);
const agentLoading = ref(false);
const totalAssetsLoading = ref(false);
const totalAssetsError = ref("");
const chartData = ref<Partial<Record<SystemChartType, DataInsightCustomChartResult>>>({});
const overviewPipelines = ref<IngestionPipelineEntity[]>([]);
const agentRunHistories = ref(new Map<string, PipelineStatus[]>());
const totalAssets = ref<Array<{ count: string; icon: Component; label: string; type: string }>>([]);
let chartRequestId = 0;
let agentRunHistoryBatchId = 0;

const serviceDescription = computed(() => stripHtml(props.service.description));
const owners = computed(() => props.service.owners ?? []);
const domains = computed(() => props.service.domains ?? []);
const dataProducts = computed(() => props.service.dataProducts ?? []);
const tierTag = computed(() => getTierTag(props.service.tags));
const glossaryTerms = computed(() =>
  getNonSystemTags(props.service.tags).filter((tag) => tag.source === "Glossary")
);
const classificationTags = computed(() =>
  getNonSystemTags(props.service.tags).filter((tag) => tag.source !== "Glossary")
);
const isApiService = computed(() => props.serviceCategory === "apiServices");
const assetTypes = computed(() => (isApiService.value ? API_ASSET_TYPES : DATABASE_ASSET_TYPES));
const assetSummaryIcon = computed(() => assetTypes.value[0]?.icon ?? DatabaseIcon);
const agentTypes = computed(() => (isApiService.value ? API_AGENT_TYPES : DATABASE_AGENT_TYPES));
const basicInfoRows = computed<BasicInfoRow[]>(() => [
  {
    key: "serviceType",
    label: "服务类型",
    value: props.service.serviceType || "-",
  },
  {
    key: "fqn",
    label: "FQN",
    value: props.service.fullyQualifiedName || props.service.name || "-",
  },
  { items: referenceBadgeItems(owners.value), key: "owners", label: "所有者" },
  {
    items: tierTag.value ? tagBadgeItems([tierTag.value], "default") : [],
    key: "tier",
    label: "分级",
  },
  { items: referenceBadgeItems(domains.value), key: "domains", label: "域" },
  {
    items: referenceBadgeItems(dataProducts.value),
    key: "dataProducts",
    label: "数据产品",
  },
  {
    items: tagBadgeItems(classificationTags.value, "outline"),
    key: "tags",
    label: "标签",
  },
  {
    items: tagBadgeItems(glossaryTerms.value, "secondary"),
    key: "terms",
    label: "术语",
  },
  {
    key: "description",
    label: "描述",
    multiline: true,
    value: serviceDescription.value || "暂无描述",
  },
]);

const agentStatusItems = computed<AgentStatusItem[]>(() =>
  agentTypes.value.flatMap((agentType) => {
    const pipeline = latestPipelineByType(agentType.type);
    if (!pipeline) {
      return [];
    }
    const status = resolvePipelineStatus(pipeline);
    return [
      {
        ...agentType,
        ...status,
        subtitle: pipelineSubtitle(pipeline),
      },
    ];
  })
);

/** 平台见解指标卡色板（StatCard 统一色板循环） */
const INSIGHT_ACCENTS: StatCardAccent[] = ["purple", "orange", "teal", "pink", "blue"];

const platformMetrics = computed(() =>
  PLATFORM_INSIGHT_CHARTS.filter((chart) => !chart.databaseOnly || !isApiService.value).map(
    (chart, index) => {
      const summary = summarizePlatformInsight(chartData.value[chart.type]);
      return {
        accent: INSIGHT_ACCENTS[index % INSIGHT_ACCENTS.length],
        change: summary.noRecords
          ? "无趋势数据"
          : `${summary.percentageChange === 0 ? "" : summary.isIncreased ? "+" : "-"}${summary.percentageChange?.toFixed(1)}%`,
        changeType:
          !summary.noRecords && !summary.isIncreased ? ("negative" as const) : ("neutral" as const),
        label: chart.label,
        name: chart.type,
        value:
          summary.currentPercentage === undefined
            ? "-"
            : `${summary.currentPercentage.toFixed(1)}%`,
      };
    }
  )
);
const hasNoPlatformInsights = computed(() =>
  platformMetrics.value.every((metric) => metric.value === "-")
);

onMounted(() => {
  void refresh();
});

watch(
  () => [props.service.fullyQualifiedName, props.service.name, props.serviceCategory],
  () => {
    void refresh();
  }
);

watch(
  () => props.pipelines,
  () => {
    void loadAgentPipelines();
  }
);

async function refresh() {
  await Promise.all([loadCharts(), loadTotalAssets(), loadAgentPipelines()]);
}

async function loadCharts() {
  const requestId = ++chartRequestId;
  loading.value = true;
  chartData.value = {};
  try {
    const end = startOfTodayGmt();
    const start = end - 6 * 24 * 60 * 60 * 1000;
    const response = await metadataClient.api.dataInsights.getMultiChartsPreviewByName(
      CHART_NAMES,
      {
        end,
        filter: JSON.stringify({
          query: {
            match: {
              "service.name.keyword": props.service.name,
            },
          },
        }),
        start,
      }
    );
    if (requestId === chartRequestId) {
      chartData.value = response;
    }
  } catch (error) {
    if (requestId === chartRequestId) {
      chartData.value = {};
      toast.error(error instanceof Error ? error.message : "平台见解加载失败");
    }
  } finally {
    if (requestId === chartRequestId) {
      loading.value = false;
    }
  }
}

async function loadTotalAssets() {
  totalAssetsLoading.value = true;
  totalAssetsError.value = "";
  try {
    const response = await metadataClient.api.settingsServices.searchSettingsEntities<unknown>({
      query: "",
      queryFilter: buildTotalAssetsServiceQueryFilter(
        props.service.fullyQualifiedName || props.service.name,
        props.serviceCategory
      ),
      searchIndex: "all",
    });
    const buckets = entityTypeBuckets(response.aggregations);
    totalAssets.value = assetTypes.value.flatMap((assetType) => {
      const bucket = buckets.find((item) => item.key === assetType.type);
      return bucket
        ? [
            {
              count: formatCount(bucket.doc_count),
              icon: assetType.icon,
              label: assetType.label,
              type: assetType.type,
            },
          ]
        : [];
    });
  } catch (error) {
    totalAssets.value = [];
    totalAssetsError.value = error instanceof Error ? error.message : "资产统计加载失败";
  } finally {
    totalAssetsLoading.value = false;
  }
}

function entityTypeBuckets(
  aggregations: Record<string, { buckets?: Array<{ doc_count?: number; key: string }> }> = {}
) {
  return aggregations.entityType?.buckets ?? aggregations["sterms#entityType"]?.buckets ?? [];
}

function buildTotalAssetsServiceQueryFilter(
  serviceIdentifier: string,
  serviceCategory: ServiceCategory
) {
  const serviceField =
    serviceCategory === "apiServices"
      ? "service.fullyQualifiedName.keyword"
      : "service.name.keyword";
  return {
    query: {
      term: {
        [serviceField]: serviceIdentifier,
      },
    },
  };
}

async function loadAgentPipelines() {
  agentLoading.value = true;
  try {
    const response = await metadataClient.api.settingsServices.listIngestionPipelines({
      fields: INGESTION_PIPELINE_FIELDS,
      limit: 100,
      pipelineType: agentTypes.value.map((item) => item.type),
      service: props.service.fullyQualifiedName || props.service.name,
      serviceType: isApiService.value ? "apiService" : "databaseService",
    });
    const rows = response.data ?? [];
    overviewPipelines.value = rows;
    await loadAgentRunHistories(rows);
  } catch (error) {
    overviewPipelines.value = [];
    agentRunHistories.value = new Map();
    toast.error(error instanceof Error ? error.message : "代理状态加载失败");
  } finally {
    agentLoading.value = false;
  }
}

async function loadAgentRunHistories(pipelines: IngestionPipelineEntity[]) {
  const batchId = ++agentRunHistoryBatchId;
  const next = new Map<string, PipelineStatus[]>();
  const results = await Promise.allSettled(
    pipelines.map(async (pipeline) => {
      if (!pipeline.fullyQualifiedName) {
        return { pipeline, runs: fallbackRunHistory(pipeline) };
      }
      const response = await metadataClient.api.settingsServices.getPipelineRunHistory(
        pipeline.fullyQualifiedName,
        { limit: 5 }
      );
      return {
        pipeline,
        runs: response.data?.length
          ? normalizeRunHistory(response.data)
          : fallbackRunHistory(pipeline),
      };
    })
  );

  for (const result of results) {
    if (result.status === "fulfilled") {
      next.set(rowKey(result.value.pipeline), result.value.runs);
    }
  }
  if (batchId === agentRunHistoryBatchId) {
    agentRunHistories.value = next;
  }
}

function resolvePipelineStatus(pipeline: IngestionPipelineEntity) {
  if (!pipeline.deployed) {
    return {
      className: "h-6 rounded-lg px-2 leading-5",
      status: "未部署",
      variant: "secondary" as const,
    };
  }
  if (!pipeline.enabled) {
    return {
      className: "h-6 rounded-lg px-2 leading-5",
      status: "已暂停",
      variant: "secondary" as const,
    };
  }
  const latest = latestAgentRun(pipeline);
  const state = String(latest?.pipelineState ?? "").toLowerCase();
  if (state === "running" || state === "queued") {
    return {
      className: "h-6 rounded-lg border-transparent bg-blue-600 px-2 leading-5 text-white",
      status: state === "queued" ? "排队中" : "运行中",
      variant: "outline" as const,
    };
  }
  if (state === "success") {
    return {
      className: "h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white",
      status: "成功",
      variant: "outline" as const,
    };
  }
  if (state === "failed") {
    return {
      className: "h-6 rounded-lg px-2 leading-5",
      status: "失败",
      variant: "destructive" as const,
    };
  }
  return {
    className: "h-6 rounded-lg px-2 leading-5",
    status: "无运行记录",
    variant: "secondary" as const,
  };
}

function pipelineSubtitle(pipeline: IngestionPipelineEntity) {
  const serviceLabel = [pipeline.service?.displayName, pipeline.service?.type]
    .filter(Boolean)
    .join(" - ");
  return serviceLabel || pipeline.name || "最近运行记录";
}

function latestPipelineByType(type: string) {
  return overviewPipelines.value
    .filter(
      (pipeline) => normalizePipelineType(pipeline.pipelineType) === normalizePipelineType(type)
    )
    .sort((a, b) => latestRunTime(b) - latestRunTime(a))
    .at(0);
}

function agentRunHistory(pipeline: IngestionPipelineEntity) {
  return agentRunHistories.value.get(rowKey(pipeline)) ?? fallbackRunHistory(pipeline);
}

function latestAgentRun(pipeline: IngestionPipelineEntity) {
  return agentRunHistory(pipeline).at(-1);
}

function latestRunTime(pipeline: IngestionPipelineEntity) {
  const latest = latestAgentRun(pipeline);
  return latest?.timestamp ?? latest?.startDate ?? latest?.endDate ?? 0;
}

function fallbackRunHistory(pipeline: IngestionPipelineEntity) {
  const latest = latestRunFromPipeline(pipeline);
  return latest ? normalizeRunHistory([latest]) : [];
}

function normalizePipelineType(type?: string) {
  return String(type ?? "").toLowerCase();
}

function referenceBadgeItems(
  references: SettingsEntityReference[],
  variant: BadgeVariant = "outline"
): DisplayBadgeItem[] {
  return references.map((reference) => ({
    key: referenceKey(reference),
    label: referenceLabel(reference),
    variant,
  }));
}

function tagBadgeItems(tags: SettingsTagLabel[], variant: BadgeVariant): DisplayBadgeItem[] {
  return tags.map((tag) => ({
    key: tag.tagFQN || tag.name || tagLabel(tag),
    label: tagLabel(tag),
    variant,
  }));
}

function isLastBasicInfoGridRow(index: number) {
  const count = basicInfoRows.value.length;
  const firstIndexInLastRow = count % 2 === 0 ? count - 2 : count - 1;
  return index >= firstIndexInLastRow;
}

function referenceLabel(reference: SettingsEntityReference) {
  return serviceDisplayName(reference);
}

function referenceKey(reference: SettingsEntityReference) {
  return (
    reference.id || reference.fullyQualifiedName || reference.name || referenceLabel(reference)
  );
}

function startOfTodayGmt() {
  const now = new Date();
  return Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
}

defineExpose({ refresh });
</script>
