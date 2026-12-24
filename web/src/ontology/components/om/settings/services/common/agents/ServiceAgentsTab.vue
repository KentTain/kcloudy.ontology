<template>
  <section class="grid grid-cols-[minmax(0,1fr)] gap-4 pb-4">
    <div class="flex min-h-80 items-center justify-center rounded-lg border" v-if="airflowLoading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="airflowError">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <h3 class="mt-3 text-sm font-medium">采集任务服务不可用</h3>
        <p class="mt-1 max-w-lg text-sm text-muted-foreground">{{ airflowError }}</p>
      </div>
    </div>

    <template v-else>
      <div class="flex shrink-0 flex-col gap-3 xl:flex-row xl:flex-wrap xl:items-center xl:justify-between xl:gap-x-4">
        <div class="flex min-w-0 flex-1 flex-col gap-3 md:flex-row md:items-center">
          <UniversalSelect
            class="w-full md:w-40"
            clearable
            placeholder="状态"
            :model-value="optionFromValue(statusFilter, statusOptions)"
            :options="statusOptions"
            @update:model-value="(option) => statusFilter = singleOptionValue(option)" />
          <UniversalSelect
            class="w-full md:w-40"
            clearable
            placeholder="类型"
            :model-value="optionFromValue(typeFilter, agentTypeFilterOptions)"
            :options="agentTypeFilterOptions"
            @update:model-value="(option) => typeFilter = singleOptionValue(option)" />
          <div class="relative w-full md:max-w-sm">
            <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input class="pl-9" placeholder="搜索代理名称或路径" v-model="searchTerm" />
          </div>
        </div>
        <div class="flex shrink-0 flex-wrap items-center gap-3">
          <DropdownMenu v-if="canCreateAgent">
            <DropdownMenuTrigger as-child>
              <Button type="button">
                <PlusIcon class="size-4" />
                添加代理
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" class="w-52">
              <DropdownMenuItem v-for="agentType in availableAgentTypes" :key="agentType.value" @click="openCreate(String(agentType.value))">
                {{ agentType.label }}
              </DropdownMenuItem>
              <DropdownMenuItem disabled v-if="availableAgentTypes.length === 0"> 暂无可添加代理 </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
          <Button type="button" variant="outline" :disabled="refreshing" @click="refreshTable(true)">
            <Loader2Icon class="size-4 animate-spin" v-if="refreshing" />
            <RefreshCwIcon class="size-4" v-else />
            刷新
          </Button>
        </div>
      </div>
      <div class="min-w-0 overflow-x-auto">
        <DataTable fixed-layout :data-table="agentsTable" />
      </div>
    </template>

    <AddAgentDialog
      v-model:open="agentDialogOpen"
      :pipeline="activePipeline"
      :pipeline-type="activePipelineType"
      :service="service"
      :service-category="resolvedServiceCategory"
      @success="handleAgentSaved" />

    <PipelineOpsDialog
      v-if="opsPipeline"
      v-model:open="opsDialogOpen"
      :pipeline="(opsPipeline as unknown as IngestionPipeline)"
      @changed="refreshTable(true)" />
  </section>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import {
  AlertTriangleIcon,
  CalendarClockIcon,
  EllipsisIcon,
  Loader2Icon,
  PlayIcon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  SquarePenIcon,
  Trash2Icon,
  XCircleIcon,
} from "lucide-vue-next";
import { computed, h, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, UniversalSelect, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { IngestionPipeline } from "@/ontology/api/catalog/pipeline";
import {
  type IngestionPipelineEntity,
  metadataClient,
  type PipelineServiceStatus,
  type PipelineStatus,
  type ServiceCategory,
  type ServiceEntity,
  type SuccessExtra,
} from "@/ontology/api/om";
import PipelineOpsDialog from "@/ontology/components/catalog/PipelineOpsDialog.vue";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { pipelineTypeDisplayName } from "../../services-options";
import {
  formatCount,
  getSupportedServiceAgentTypes,
  INGESTION_PIPELINE_FIELDS,
  isAbortError,
  normalizeRunHistory,
  rowKey,
  searchTotal,
  serviceDisplayName,
  serviceEntityTypeForCategory,
} from "../service-detail/service-detail-utils";
import type { ServiceDetailPermissions } from "../service-permissions";
import { canCreateIngestion } from "../service-permissions";
import AddAgentDialog from "./AddAgentDialog.vue";

interface SelectOption {
  label: string;
  value: string;
}

const props = defineProps<{
  permissions: ServiceDetailPermissions;
  service: ServiceEntity;
  serviceCategory?: ServiceCategory;
}>();

const emit = defineEmits<{
  countChange: [count: number];
  loaded: [pipelines: IngestionPipelineEntity[]];
}>();

const messageBox = useMessageBox();
const airflowLoading = ref(true);
const airflowError = ref("");
const airflowStatus = ref<PipelineServiceStatus>();
const refreshing = ref(false);
const searchTerm = ref("");
const debouncedSearchTerm = ref("");
const statusFilter = ref<string | undefined>();
const typeFilter = ref<string | undefined>();
const currentRows = ref<IngestionPipelineEntity[]>([]);
const runHistories = ref(new Map<string, PipelineStatus[]>());
const agentDialogOpen = ref(false);
const activePipeline = ref<IngestionPipelineEntity>();
const activePipelineType = ref<string>("metadata");
const opsDialogOpen = ref(false);
const opsPipeline = ref<IngestionPipelineEntity>();
let debounceTimer: ReturnType<typeof setTimeout> | undefined;
let runHistoryBatchId = 0;

const statusOptions: SelectOption[] = [
  { label: "运行中", value: "running" },
  { label: "排队中", value: "queued" },
  { label: "成功", value: "success" },
  { label: "失败", value: "failed" },
  { label: "已停止", value: "stopped" },
  { label: "待处理", value: "pending" },
];

const resolvedServiceCategory = computed(
  () => props.serviceCategory ?? ("databaseServices" as const)
);

const canCreateAgent = computed(() => canCreateIngestion(props.permissions, airflowStatus.value));
const availableAgentTypes = computed(() =>
  getSupportedServiceAgentTypes(resolvedServiceCategory.value, props.service, currentRows.value)
);
const agentTypeFilterOptions = computed<SelectOption[]>(() =>
  availableAgentTypes.value.map((agentType) => ({
    label: agentType.label,
    value: agentType.value,
  }))
);

const columns: ColumnDef<IngestionPipelineEntity>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 160,
  },
  {
    cell: ({ row }) => renderTypeCell(row.original.pipelineType),
    header: "类型",
    id: "pipelineType",
    size: 100,
  },
  {
    cell: ({ row }) => renderCountCell(row.original),
    header: "计数",
    id: "count",
    size: 100,
  },
  {
    cell: ({ row }) => renderScheduleCell(row.original.airflowConfig?.scheduleInterval),
    header: "任务调度",
    id: "schedule",
    size: 160,
  },
  {
    cell: ({ row }) => renderRecentRunsCell(row.original),
    header: "最近运行",
    id: "recentRuns",
    size: 160,
  },
  {
    cell: ({ row }) => renderStatusCell(row.original),
    header: "状态",
    id: "status",
    size: 80,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 100,
  },
];

const agentsTable = useDataTable<IngestionPipelineEntity>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  enabled: () => !airflowLoading.value && !airflowError.value,
  remoteFetchFn: fetchRows,
});

onMounted(() => {
  void loadAirflowStatus();
});

watch(searchTerm, (value) => {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
  debounceTimer = setTimeout(() => {
    debouncedSearchTerm.value = value;
  }, 500);
});

watch([debouncedSearchTerm, statusFilter, typeFilter], () => {
  void agentsTable.refresh(true);
});

async function loadAirflowStatus() {
  airflowLoading.value = true;
  airflowError.value = "";
  try {
    const status = await metadataClient.api.settingsServices.getAirflowStatus();
    airflowStatus.value = status;
    if (!isPipelineServiceAvailable(status)) {
      airflowError.value = status.message || "Airflow / 采集任务服务当前不可用。";
    }
  } catch (error) {
    airflowError.value = error instanceof Error ? error.message : "无法获取采集任务服务状态。";
  } finally {
    airflowLoading.value = false;
  }
}

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<IngestionPipelineEntity[]>> {
  try {
    const response = debouncedSearchTerm.value.trim()
      ? await searchPipelines(page, page_size, signal)
      : await metadataClient.api.settingsServices.listIngestionPipelines({
          fields: INGESTION_PIPELINE_FIELDS,
          limit: page_size,
          pipelineType: typeFilter.value ? [typeFilter.value] : undefined,
          service: props.service.fullyQualifiedName || props.service.name,
          serviceType: serviceEntityTypeForCategory(resolvedServiceCategory.value),
          signal,
        });

    const rows = filterRowsByStatus(response.data ?? []);
    const total = response.paging?.total ?? rows.length;
    currentRows.value = rows;
    emit("countChange", total);
    emit("loaded", rows);
    void loadRunHistories(rows);
    return {
      data: rows,
      page,
      page_size,
      total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "代理列表加载失败");
    }
    throw error;
  }
}

async function searchPipelines(page: number, pageSize: number, signal: AbortSignal) {
  const response =
    await metadataClient.api.settingsServices.searchSettingsEntities<IngestionPipelineEntity>({
      deleted: false,
      from: (page - 1) * pageSize,
      limit: pageSize,
      query: debouncedSearchTerm.value,
      queryFilter: {
        query: {
          bool: {
            must: [
              {
                term: {
                  "service.fullyQualifiedName.keyword":
                    props.service.fullyQualifiedName || props.service.name,
                },
              },
            ],
          },
        },
      },
      searchIndex: "ingestion_pipeline_search_index",
      signal,
      trackTotalHits: true,
    });
  return {
    data: response.hits.hits.map((hit) => hit._source),
    paging: { total: searchTotal(response.hits.total) },
  };
}

async function loadRunHistories(pipelines: IngestionPipelineEntity[]) {
  const batchId = ++runHistoryBatchId;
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
  if (batchId === runHistoryBatchId) {
    runHistories.value = next;
  }
}

async function refresh(firstPage = false) {
  await loadAirflowStatus();
  await refreshTable(firstPage);
}

async function refreshTable(firstPage = false) {
  refreshing.value = true;
  try {
    await agentsTable.refresh(firstPage);
  } finally {
    refreshing.value = false;
  }
}

function filterRowsByStatus(rows: IngestionPipelineEntity[]) {
  if (!statusFilter.value) {
    return rows;
  }
  return rows.filter((row) => pipelineState(row).toLowerCase() === statusFilter.value);
}

function isPipelineServiceAvailable(status: PipelineServiceStatus) {
  if (status.successful === true) {
    return true;
  }
  const normalized = String(status.status ?? "").toLowerCase();
  return !["disabled", "failed", "unhealthy", "down", "error"].includes(normalized);
}

function fallbackRunHistory(pipeline: IngestionPipelineEntity) {
  return pipeline.pipelineStatuses ? normalizeRunHistory([pipeline.pipelineStatuses]) : [];
}

function runHistoryForPipeline(pipeline: IngestionPipelineEntity) {
  return runHistories.value.get(rowKey(pipeline)) ?? fallbackRunHistory(pipeline);
}

function latestRun(pipeline: IngestionPipelineEntity) {
  return runHistoryForPipeline(pipeline).at(-1);
}

function pipelineState(pipeline: IngestionPipelineEntity) {
  if (!pipeline.deployed) {
    return "stopped";
  }
  if (!pipeline.enabled) {
    return "stopped";
  }
  return latestRun(pipeline)?.pipelineState || "pending";
}

function renderNameCell(pipeline: IngestionPipelineEntity) {
  const name = serviceDisplayName(pipeline);
  return h("div", { class: "min-w-0" }, [
    h("div", { class: "truncate font-medium", title: name }, name),
  ]);
}

function renderTypeCell(pipelineType?: string) {
  return h(Badge, { class: "h-6 rounded-lg px-2 leading-5", variant: "secondary" }, () =>
    pipelineTypeDisplayName(pipelineType)
  );
}

function renderCountCell(pipeline: IngestionPipelineEntity) {
  const summary = latestRun(pipeline)?.status?.[0];
  const items = [
    {
      class: "bg-emerald-50 text-emerald-700",
      label: "成功",
      value: summary?.records,
    },
    { class: "bg-red-50 text-red-700", label: "失败", value: summary?.errors },
  ];
  return h(
    "div",
    { class: "flex items-center gap-2" },
    items.map((item) =>
      h(
        "div",
        {
          class: ["rounded-md px-2.5 py-1.5 text-center", item.class],
          key: item.label,
        },
        [
          h("div", { class: "text-sm font-semibold leading-4" }, formatCount(item.value)),
          h("div", { class: "text-[10px] leading-3" }, item.label),
        ]
      )
    )
  );
}

function renderScheduleCell(schedule?: string) {
  if (!schedule?.trim()) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }

  const { descriptionFirstPart, descriptionSecondPart } = getScheduleDescriptionTexts(schedule);

  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(CalendarClockIcon, { class: "size-5 shrink-0 text-foreground" }),
    h("div", { class: "min-w-0 leading-tight" }, [
      h(
        "div",
        {
          class: "truncate text-sm font-medium text-foreground",
          title: descriptionFirstPart,
        },
        descriptionFirstPart
      ),
      descriptionSecondPart
        ? h(
            "div",
            {
              class: "mt-0.5 truncate text-xs text-muted-foreground",
              title: descriptionSecondPart,
            },
            descriptionSecondPart
          )
        : null,
    ]),
  ]);
}

function renderRecentRunsCell(pipeline: IngestionPipelineEntity) {
  const runs = runHistoryForPipeline(pipeline);
  if (!runs.length) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }
  return h(
    "div",
    { class: "flex items-center gap-1.5" },
    runs.map((run, index) => renderRunStatus(run, index === runs.length - 1))
  );
}

function renderRunStatus(run: PipelineStatus, latest: boolean) {
  const state = run.pipelineState || "unknown";
  const label = pipelineStateLabel(state);
  const className = latest
    ? [
        "inline-flex h-7 items-center rounded-full border px-3 text-sm font-medium",
        pipelineStateClass(state),
      ]
    : ["inline-flex h-7 w-2 rounded-full border", pipelineStateClass(state)];

  return h(Popover, { key: run.runId || `${state}-${run.timestamp ?? ""}` }, () => [
    h(PopoverTrigger, { asChild: true }, () =>
      h(
        "button",
        {
          "aria-label": `查看运行状态 ${label}`,
          class: ["cursor-pointer", ...className],
          type: "button",
        },
        latest ? label : ""
      )
    ),
    h(
      PopoverContent,
      {
        class: "w-auto max-w-sm px-4 py-3 text-sm text-popover-foreground shadow-md",
        side: "top",
      },
      () => renderRunTooltip(run)
    ),
  ]);
}

function renderRunTooltip(run: PipelineStatus) {
  return h("div", { class: "grid gap-1.5 text-left" }, [
    h("p", `执行日期: ${formatRunDate(run.timestamp)}`),
    h("p", `开始日期: ${formatRunDate(run.startDate)}`),
    h("p", `结束日期: ${formatRunDate(run.endDate)}`),
  ]);
}

function renderStatusCell(pipeline: IngestionPipelineEntity) {
  const state = pipelineState(pipeline);
  return h(Badge, { class: statusBadgeClass(state), variant: statusBadgeVariant(state) }, () =>
    statusLabel(state)
  );
}

function renderActionsCell(pipeline: IngestionPipelineEntity) {
  const children = [
    h(
      Button,
      {
        class: "p-0",
        disabled: !pipeline.deployed || !props.permissions.editIngestion || !pipeline.id,
        onClick: () => confirmTogglePipeline(pipeline),
        size: "sm",
        variant: "link",
      },
      () => (pipeline.enabled ? "暂停" : "恢复")
    ),
    h(DropdownMenu, null, () => [
      h(DropdownMenuTrigger, { asChild: true }, () =>
        h(
          Button,
          {
            class: "flex size-8 p-0 data-[state=open]:bg-muted",
            disabled: !props.permissions.editIngestion && !props.permissions.deleteIngestion,
            variant: "ghost",
          },
          () => h(EllipsisIcon, { class: "size-4" })
        )
      ),
      h(DropdownMenuContent, { align: "end" }, () => [
        pipeline.deployed && pipeline.enabled
          ? h(
              DropdownMenuItem,
              {
                disabled: !props.permissions.editIngestion,
                onClick: () => void triggerPipeline(pipeline),
              },
              () => [h(PlayIcon, { class: "mr-2 size-4" }), "运行"]
            )
          : null,
        h(
          DropdownMenuItem,
          {
            disabled: !props.permissions.editIngestion || !pipeline.enabled,
            onClick: () => void deployPipeline(pipeline),
          },
          () => [
            h(RefreshCwIcon, { class: "mr-2 size-4" }),
            pipeline.deployed ? "重新部署" : "部署",
          ]
        ),
        h(
          DropdownMenuItem,
          {
            onClick: () => {
              opsPipeline.value = pipeline;
              opsDialogOpen.value = true;
            },
          },
          () => [h(CalendarClockIcon, { class: "mr-2 size-4" }), "运行详情"]
        ),
        h(
          DropdownMenuItem,
          {
            disabled: !props.permissions.editIngestion,
            onClick: () => openEdit(pipeline),
          },
          () => [h(SquarePenIcon, { class: "mr-2 size-4" }), "编辑"]
        ),
        h(
          DropdownMenuItem,
          {
            disabled: !props.permissions.editIngestion,
            onClick: () => confirmKill(pipeline),
          },
          () => [h(XCircleIcon, { class: "mr-2 size-4" }), "终止"]
        ),
        h(DropdownMenuSeparator),
        h(
          DropdownMenuItem,
          {
            class: "text-destructive",
            disabled: !props.permissions.deleteIngestion,
            onClick: () => confirmDelete(pipeline),
          },
          () => [h(Trash2Icon, { class: "mr-2 size-4" }), "删除"]
        ),
      ]),
    ]),
  ];
  return h("div", { class: "flex items-center gap-2" }, children);
}

function getScheduleDescriptionTexts(scheduleInterval: string) {
  const value = scheduleInterval.trim();
  const parts = value.split(/\s+/);
  if (parts.length !== 5) {
    return {
      descriptionFirstPart: `Cron: ${value}`,
      descriptionSecondPart: "",
    };
  }

  const [minute = "", hour = "", dayOfMonth = "", month = "", dayOfWeek = ""] = parts;

  return {
    descriptionFirstPart: describeCronTime(value, minute, hour),
    descriptionSecondPart: describeCronFrequency(dayOfMonth, month, dayOfWeek),
  };
}

function describeCronTime(cron: string, minute: string, hour: string) {
  if (isCronNumber(minute) && isCronNumber(hour)) {
    return `At ${formatCronTime(Number(hour), Number(minute))}`;
  }
  if (minute === "0" && hour === "*") {
    return "Every hour";
  }
  if (minute.startsWith("*/") && hour === "*") {
    const interval = minute.slice(2);
    return isCronNumber(interval) ? `Every ${interval} minutes` : `Cron: ${cron}`;
  }
  return `Cron: ${cron}`;
}

function describeCronFrequency(dayOfMonth: string, month: string, dayOfWeek: string) {
  if (dayOfMonth === "*" && month === "*" && dayOfWeek === "*") {
    return "Every day";
  }
  if (dayOfMonth === "*" && month === "*" && dayOfWeek !== "*") {
    return `Only on ${describeDayOfWeek(dayOfWeek)}`;
  }
  if (dayOfMonth !== "*" && month === "*") {
    return `On day ${dayOfMonth} of every month`;
  }
  return "";
}

function describeDayOfWeek(value: string): string {
  if (value.includes(",")) {
    return value.split(",").map(describeDayOfWeek).join(", ");
  }
  if (value.includes("-")) {
    const [start, end] = value.split("-");
    return `${dayName(start)} through ${dayName(end)}`;
  }
  return dayName(value);
}

function dayName(value?: string) {
  const names: Record<string, string> = {
    "0": "sunday",
    "1": "monday",
    "2": "tuesday",
    "3": "wednesday",
    "4": "thursday",
    "5": "friday",
    "6": "saturday",
    "7": "sunday",
  };
  return names[String(value ?? "").toLowerCase()] ?? String(value ?? "");
}

function formatCronTime(hour: number, minute: number) {
  const normalizedHour = ((hour % 24) + 24) % 24;
  const period = normalizedHour >= 12 ? "PM" : "AM";
  const hour12 = normalizedHour % 12 || 12;
  return `${String(hour12).padStart(2, "0")}:${String(minute).padStart(2, "0")} ${period}`;
}

function isCronNumber(value: string) {
  return /^\d+$/.test(value);
}

function pipelineStateLabel(state?: string) {
  const normalized = String(state ?? "").trim();
  if (!normalized) {
    return "Unknown";
  }
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function pipelineStateClass(state?: string) {
  switch (String(state ?? "").toLowerCase()) {
    case "success":
      return "border-emerald-600 bg-emerald-50 text-emerald-700";
    case "failed":
      return "border-red-600 bg-red-50 text-red-700";
    case "partialsuccess":
      return "border-amber-600 bg-amber-50 text-amber-700";
    case "running":
      return "border-blue-600 bg-blue-50 text-blue-700";
    case "queued":
      return "border-muted-foreground bg-muted text-muted-foreground";
    case "stopped":
    case "paused":
      return "border-amber-600 bg-amber-50 text-amber-700";
    default:
      return "border-muted-foreground bg-background text-muted-foreground";
  }
}

function formatRunDate(value?: number) {
  if (!value) {
    return "-";
  }

  return `${new Intl.DateTimeFormat("zh-CN", {
    day: "numeric",
    hour: "2-digit",
    hour12: false,
    minute: "2-digit",
    month: "numeric",
    second: "2-digit",
    year: "numeric",
  }).format(value)} (${formatTimezoneOffset()})`;
}

function formatTimezoneOffset() {
  const offsetMinutes = -new Date().getTimezoneOffset();
  const sign = offsetMinutes >= 0 ? "+" : "-";
  const absolute = Math.abs(offsetMinutes);
  const hours = String(Math.floor(absolute / 60)).padStart(2, "0");
  const minutes = String(absolute % 60).padStart(2, "0");
  return `UTC${sign}${hours}:${minutes}`;
}

function statusBadgeVariant(state?: string) {
  return String(state ?? "").toLowerCase() === "failed"
    ? ("destructive" as const)
    : ("outline" as const);
}

function statusBadgeClass(state?: string) {
  const normalized = String(state ?? "").toLowerCase();
  if (normalized === "success") {
    return "h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white";
  }
  if (normalized === "running" || normalized === "queued") {
    return "h-6 rounded-lg border-transparent bg-blue-600 px-2 leading-5 text-white";
  }
  return "h-6 rounded-lg px-2 leading-5";
}

function statusLabel(state?: string) {
  const labels: Record<string, string> = {
    failed: "失败",
    pending: "待处理",
    queued: "排队中",
    running: "运行中",
    stopped: "已停止",
    success: "成功",
  };
  return labels[String(state ?? "").toLowerCase()] ?? String(state ?? "未知");
}

function confirmTogglePipeline(pipeline: IngestionPipelineEntity) {
  if (!pipeline.id) {
    toast.error("代理 ID 不存在，无法操作");
    return;
  }

  const actionText = pipeline.enabled ? "暂停" : "恢复";
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void togglePipeline(pipeline).finally(done);
    },
    confirmText: actionText,
    content: `确定${actionText}代理「${serviceDisplayName(pipeline)}」吗？`,
    title: `确认${actionText}`,
    type: "warning",
  });
}

async function togglePipeline(pipeline: IngestionPipelineEntity) {
  await runPipelineAction(
    () => metadataClient.api.settingsServices.toggleIngestionPipeline(pipeline.id ?? ""),
    pipeline.enabled ? "代理已暂停" : "代理已恢复"
  );
}

async function triggerPipeline(pipeline: IngestionPipelineEntity) {
  if (!pipeline.id) {
    return;
  }
  await runPipelineAction(
    () => metadataClient.api.settingsServices.triggerIngestionPipeline(pipeline.id ?? ""),
    "代理已触发运行"
  );
}

async function deployPipeline(pipeline: IngestionPipelineEntity) {
  if (!pipeline.id) {
    return;
  }
  await runPipelineAction(
    () => metadataClient.api.settingsServices.deployIngestionPipeline(pipeline.id ?? ""),
    pipeline.deployed ? "代理已重新部署" : "代理已部署"
  );
}

async function runPipelineAction(action: () => Promise<unknown>, successText: string) {
  try {
    await action();
    toast.success(successText);
    await agentsTable.refresh();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "代理操作失败");
  }
}

function openCreate(pipelineType: string) {
  activePipeline.value = undefined;
  activePipelineType.value = pipelineType;
  agentDialogOpen.value = true;
}

function openEdit(pipeline: IngestionPipelineEntity) {
  activePipeline.value = pipeline;
  activePipelineType.value = String(pipeline.pipelineType || "metadata");
  agentDialogOpen.value = true;
}

function confirmKill(pipeline: IngestionPipelineEntity) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !pipeline.id) {
        done();
        return;
      }
      metadataClient.api.settingsServices
        .killIngestionPipeline(pipeline.id)
        .then(async () => {
          toast.success("代理已终止");
          await agentsTable.refresh();
        })
        .catch((error) => toast.error(error instanceof Error ? error.message : "终止代理失败"))
        .finally(() => done());
    },
    content: `确定终止代理 ${serviceDisplayName(pipeline)} 吗？`,
    title: "终止代理",
    type: "warning",
  });
}

function confirmDelete(pipeline: IngestionPipelineEntity) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !pipeline.id) {
        done();
        return;
      }
      metadataClient.api.settingsServices
        .deleteIngestionPipeline(pipeline.id)
        .then(async () => {
          toast.success("代理已删除");
          await agentsTable.refresh();
        })
        .catch((error) => toast.error(error instanceof Error ? error.message : "删除代理失败"))
        .finally(() => done());
    },
    content: `确定删除代理 ${serviceDisplayName(pipeline)} 吗？删除后不可恢复。`,
    title: "删除代理",
    type: "warning",
  });
}

function handleAgentSaved() {
  void agentsTable.refresh();
}

function optionFromValue(value: string | undefined, options: SelectOption[]) {
  return options.find((option) => option.value === value) ?? null;
}

function singleOptionValue(option: SelectOption | SelectOption[] | null) {
  return Array.isArray(option) ? option[0]?.value : option?.value;
}

defineExpose({ refresh });

void [
  AlertTriangleIcon,
  DataTable,
  UniversalSelect,
  AddAgentDialog,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Input,
  Loader2Icon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  agentTypeFilterOptions,
  canCreateAgent,
  handleAgentSaved,
  openCreate,
  optionFromValue,
  singleOptionValue,
  statusOptions,
];
</script>
