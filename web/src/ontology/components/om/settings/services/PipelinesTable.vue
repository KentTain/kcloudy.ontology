<template>
  <section class="flex min-h-0 flex-1 flex-col gap-4 overflow-hidden">
    <div class="flex shrink-0 items-center justify-between gap-3 bg-muted/10">
      <div class="flex w-full items-center gap-3 md:w-auto">
        <UniversalSelect
          class="w-full md:w-64"
          clearable
          placeholder="按数据源类型筛选"
          :model-value="selectedServiceTypeOption"
          :options="serviceTypeFilterOptions"
          @update:model-value="handleServiceTypeChange" />
        <UniversalSelect
          class="w-full md:w-72"
          clearable
          multiple
          placeholder="按采集任务类型筛选"
          :max-tag-count="2"
          :model-value="optionsFromValues(selectedPipelineTypes, pipelineTypeOptions)"
          :options="pipelineTypeOptions"
          @update:model-value="handlePipelineTypeChange" />
      </div>
      <div class="flex items-center gap-3">
        <p class="shrink-0 text-sm text-muted-foreground">已选择 {{ selectedPipelines.length }} 项</p>
        <Button type="button" :disabled="selectedPipelines.length === 0 || redeploying || !permissions.editPipelines" @click="bulkRedeploy">
          <Loader2Icon class="size-4 animate-spin" v-if="redeploying" />
          <RefreshCwIcon class="size-4" v-else />
          重新部署
        </Button>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 items-center justify-center rounded-md border" v-if="airflowLoading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-0 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="airflowError">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <h3 class="mt-3 text-sm font-medium">采集任务服务不可用</h3>
        <p class="mt-1 max-w-lg text-sm text-muted-foreground">{{ airflowError }}</p>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="!permissions.viewPipelines">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h3 class="mt-3 text-sm font-medium">无采集任务查看权限</h3>
        <p class="mt-1 text-sm text-muted-foreground">OpenMetadata 设置页仅管理员可查看采集任务。</p>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden" v-else>
      <DataTable class="min-h-0 flex-1" fixed-layout :data-table="pipelinesTable" />
    </div>
  </section>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import {
  AlertTriangleIcon,
  CalendarClockIcon,
  Loader2Icon,
  RefreshCwIcon,
  ShieldAlertIcon,
} from "lucide-vue-next";
import { computed, h, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, UniversalSelect, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  type IngestionPipelineEntity,
  metadataClient,
  type PipelineStatus,
  type PipelineType,
  type SuccessExtra,
} from "@/ontology/api/om";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import {
  ingestionPipelineDisplayName,
  pipelineTypeDisplayName,
  pipelineTypeOptions,
  type ServicePermissions,
  serviceCategoryOptions,
} from "./services-options";

const props = defineProps<{
  /** 预置的数据源类型筛选（跟随左侧类目联动）；空 = 全量 */
  defaultServiceType?: string;
  permissions: ServicePermissions;
}>();

interface SelectOption {
  label: string;
  value: PipelineType;
}

/** 数据源类型筛选选项：11 类卡片同源（无 securityService 实体面） */
const serviceTypeFilterOptions = serviceCategoryOptions
  .filter((option) => option.tab !== "security")
  .map((option) => ({ label: option.label, value: option.entityType }));

useMessageBox();
const selectedServiceType = ref<string | undefined>(props.defaultServiceType);
const selectedServiceTypeOption = computed(
  () =>
    serviceTypeFilterOptions.find((option) => option.value === selectedServiceType.value) ?? null
);
const selectedPipelineTypes = ref<PipelineType[]>([]);
const selectedPipelineMap = ref(new Map<string, IngestionPipelineEntity>());
const currentRows = ref<IngestionPipelineEntity[]>([]);
const pipelineRunHistories = ref(new Map<string, PipelineStatus[]>());
const retryingKeys = ref(new Set<string>());
const airflowLoading = ref(props.permissions.viewPipelines);
const airflowError = ref("");
const redeploying = ref(false);
let runHistoryBatchId = 0;

const selectedPipelines = computed(() => [...selectedPipelineMap.value.values()]);
const selectableRows = computed(() => currentRows.value.filter((row) => row.id));
const headerChecked = computed<boolean | "indeterminate">(() => {
  if (!selectableRows.value.length) {
    return false;
  }
  const selectedCount = selectableRows.value.filter((row) =>
    selectedPipelineMap.value.has(rowKey(row))
  ).length;
  if (!selectedCount) {
    return false;
  }
  return selectedCount === selectableRows.value.length ? true : "indeterminate";
});

const columns: ColumnDef<IngestionPipelineEntity>[] = [
  {
    cell: ({ row }) => renderRowCheckbox(row.original),
    enableSorting: false,
    header: () => renderHeaderCheckbox(),
    id: "select",
    size: 48,
  },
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
    cell: ({ row }) => renderServiceCell(row.original),
    header: "所属数据源服务",
    id: "service",
    size: 160,
  },
  {
    cell: ({ row }) => renderCountCell(row.original),
    header: "计数",
    id: "count",
    size: 180,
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
    size: 180,
  },
  {
    cell: ({ row }) => renderStatusCell(row.original),
    header: "状态",
    id: "status",
    size: 120,
  },
  {
    cell: ({ row }) => renderRetryCell(row.original),
    header: "失败重试",
    id: "retry",
    size: 100,
  },
];

const pipelinesTable = useDataTable<IngestionPipelineEntity>({
  columns,
  enabled: () => props.permissions.viewPipelines && !airflowLoading.value && !airflowError.value,
  remoteFetchFn: fetchRows,
});

watch(
  [selectedServiceType, selectedPipelineTypes],
  () => {
    selectedPipelineMap.value = new Map();
    void pipelinesTable.refresh(true);
  },
  { deep: true }
);

/** 类目切换重设预置筛选（跟随左侧类目；清除可看全量） */
watch(
  () => props.defaultServiceType,
  (value) => {
    selectedServiceType.value = value;
  }
);

onMounted(() => {
  void loadAirflowStatus();
});

defineExpose({
  refresh,
});

async function refresh(firstPage = false) {
  await loadAirflowStatus();
  await pipelinesTable.refresh(firstPage);
}

async function loadAirflowStatus() {
  if (!props.permissions.viewPipelines) {
    return;
  }

  airflowLoading.value = true;
  airflowError.value = "";
  try {
    const status = await metadataClient.api.settingsServices.getAirflowStatus();
    if (!isPipelineServiceAvailable(status)) {
      airflowError.value = status.message || "Airflow / 采集任务服务当前不可用。";
    }
  } catch (error) {
    airflowError.value =
      error instanceof Error ? error.message : "无法获取 Airflow / 采集任务服务状态。";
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
    const response = await metadataClient.api.settingsServices.listIngestionPipelines({
      limit: page_size,
      pipelineType: selectedPipelineTypes.value,
      serviceType: selectedServiceType.value,
      signal,
    });
    pipelineRunHistories.value = new Map();
    currentRows.value = response.data;
    void loadRunHistories(response.data);

    return {
      data: response.data,
      page,
      page_size,
      total: response.paging?.total ?? response.data.length,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "采集任务加载失败");
    }
    throw error;
  }
}

async function loadRunHistories(pipelines: IngestionPipelineEntity[]) {
  const batchId = ++runHistoryBatchId;
  const nextHistories = new Map<string, PipelineStatus[]>();
  const results = await Promise.allSettled(
    pipelines.map(async (pipeline) => {
      if (!pipeline.fullyQualifiedName) {
        return {
          pipeline,
          runs: fallbackRunHistory(pipeline),
        };
      }

      const response = await metadataClient.api.settingsServices.getPipelineRunHistory(
        pipeline.fullyQualifiedName,
        { limit: 5 }
      );
      const runs = response.data?.length
        ? normalizeRunHistory(response.data)
        : fallbackRunHistory(pipeline);

      return { pipeline, runs };
    })
  );

  for (const result of results) {
    if (result.status !== "fulfilled") {
      continue;
    }
    nextHistories.set(rowKey(result.value.pipeline), result.value.runs);
  }

  if (batchId !== runHistoryBatchId) {
    return;
  }

  pipelineRunHistories.value = nextHistories;
}

function isPipelineServiceAvailable(status: {
  message?: string;
  status?: string;
  successful?: boolean;
}) {
  if (status.successful === true) {
    return true;
  }

  const normalized = String(status.status ?? "").toLowerCase();
  if (!normalized) {
    return true;
  }

  return !["disabled", "failed", "unhealthy", "down", "error"].includes(normalized);
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

function optionsFromValues(values: PipelineType[], options: SelectOption[]) {
  return options.filter((option) => values.includes(option.value));
}

function handlePipelineTypeChange(value: SelectOption | SelectOption[] | null) {
  selectedPipelineTypes.value = Array.isArray(value) ? value.map((option) => option.value) : [];
}

function handleServiceTypeChange(
  value: { label: string; value: string } | { label: string; value: string }[] | null
) {
  selectedServiceType.value = value && !Array.isArray(value) ? value.value : undefined;
}

async function bulkRedeploy() {
  const selected = selectedPipelines.value.filter((pipeline) => pipeline.id);
  if (!selected.length || redeploying.value) {
    return;
  }

  redeploying.value = true;
  try {
    const results = await Promise.allSettled(
      selected.map((pipeline) =>
        metadataClient.api.settingsServices.deployIngestionPipeline(pipeline.id ?? "")
      )
    );
    const successCount = results.filter((result) => result.status === "fulfilled").length;
    const failedCount = results.length - successCount;

    if (failedCount === 0) {
      toast.success(`已重新部署 ${successCount} 条采集任务`);
    } else if (successCount > 0) {
      toast.warning(`重新部署部分完成：成功 ${successCount}，失败 ${failedCount}`);
    } else {
      toast.error("ingestion workflow 操作失败");
    }

    selectedPipelineMap.value = new Map();
    await pipelinesTable.refresh();
  } finally {
    redeploying.value = false;
  }
}

function rowKey(pipeline: IngestionPipelineEntity) {
  return pipeline.fullyQualifiedName || pipeline.id || pipeline.name;
}

function renderHeaderCheckbox() {
  return renderCheckboxCell(
    h(Checkbox, {
      "aria-label": "选择当前页采集任务",
      disabled:
        redeploying.value || !props.permissions.editPipelines || selectableRows.value.length === 0,
      modelValue: headerChecked.value,
      "onUpdate:modelValue": toggleCurrentPage,
    })
  );
}

function renderRowCheckbox(pipeline: IngestionPipelineEntity) {
  return renderCheckboxCell(
    h(Checkbox, {
      "aria-label": `选择采集任务 ${ingestionPipelineDisplayName(pipeline)}`,
      disabled: redeploying.value || !props.permissions.editPipelines || !pipeline.id,
      modelValue: selectedPipelineMap.value.has(rowKey(pipeline)),
      "onUpdate:modelValue": (checked: boolean | "indeterminate") =>
        togglePipeline(pipeline, checked),
    })
  );
}

function renderCheckboxCell(checkbox: ReturnType<typeof h>) {
  return h("div", { class: "flex w-full items-center justify-center" }, [checkbox]);
}

function togglePipeline(pipeline: IngestionPipelineEntity, checked: boolean | "indeterminate") {
  const next = new Map(selectedPipelineMap.value);
  if (checked === true) {
    next.set(rowKey(pipeline), pipeline);
  } else {
    next.delete(rowKey(pipeline));
  }
  selectedPipelineMap.value = next;
}

function toggleCurrentPage(checked: boolean | "indeterminate") {
  const next = new Map(selectedPipelineMap.value);
  for (const pipeline of selectableRows.value) {
    if (checked === true) {
      next.set(rowKey(pipeline), pipeline);
    } else {
      next.delete(rowKey(pipeline));
    }
  }
  selectedPipelineMap.value = next;
}

function renderNameCell(pipeline: IngestionPipelineEntity) {
  const name = ingestionPipelineDisplayName(pipeline);

  return h("div", { class: "min-w-0" }, [
    h("div", { class: "truncate font-medium", title: name }, name),
  ]);
}

function renderTypeCell(pipelineType?: string) {
  return pipelineType
    ? h(Badge, { class: "h-6 px-2 leading-5 rounded-lg", variant: "secondary" }, () =>
        pipelineTypeDisplayName(pipelineType)
      )
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

function renderScheduleCell(scheduleInterval?: string) {
  if (!scheduleInterval?.trim()) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }

  const { descriptionFirstPart, descriptionSecondPart } =
    getScheduleDescriptionTexts(scheduleInterval);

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

function renderCountCell(pipeline: IngestionPipelineEntity) {
  const summary = latestRun(pipeline)?.status?.[0];
  const records = [
    {
      class: "bg-emerald-50 text-emerald-700",
      label: "成功",
      value: summary?.records ?? 0,
    },
    {
      class: "bg-red-50 text-red-700",
      label: "失败",
      value: summary?.errors ?? 0,
    },
    {
      class: "bg-amber-50 text-amber-700",
      label: "警告",
      value: summary?.warnings ?? 0,
    },
  ];

  return h(
    "div",
    { class: "flex items-center gap-3" },
    records.map((record) =>
      h(
        "div",
        {
          class: [
            "flex h-11 min-w-12 flex-col items-center justify-center rounded-md px-3",
            record.class,
          ],
          key: record.label,
        },
        [
          h("span", { class: "text-sm font-semibold leading-5" }, [formatCount(record.value)]),
          h("span", { class: "text-[10px] leading-3" }, record.label),
        ]
      )
    )
  );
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

function runHistoryForPipeline(pipeline: IngestionPipelineEntity) {
  return pipelineRunHistories.value.get(rowKey(pipeline)) ?? fallbackRunHistory(pipeline);
}

function fallbackRunHistory(pipeline: IngestionPipelineEntity) {
  return pipeline.pipelineStatuses ? normalizeRunHistory([pipeline.pipelineStatuses]) : [];
}

function normalizeRunHistory(runs: PipelineStatus[]) {
  return [...runs].sort((a, b) => (a.timestamp ?? 0) - (b.timestamp ?? 0)).slice(-5);
}

function latestRun(pipeline: IngestionPipelineEntity) {
  return runHistoryForPipeline(pipeline).at(-1);
}

function renderRunTooltip(run: PipelineStatus) {
  return h("div", { class: "grid gap-1.5 text-left" }, [
    h("p", `执行日期: ${formatRunDate(run.timestamp)}`),
    h("p", `开始日期: ${formatRunDate(run.startDate)}`),
    h("p", `结束日期: ${formatRunDate(run.endDate)}`),
  ]);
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

function formatCount(value?: number) {
  return new Intl.NumberFormat("zh-CN", {
    maximumFractionDigits: 1,
    notation: Number(value ?? 0) >= 10000 ? "compact" : "standard",
  }).format(value ?? 0);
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

function renderStatusCell(pipeline: IngestionPipelineEntity) {
  const status = getPipelineStatusBadge(pipeline);
  return h(
    Badge,
    {
      class: ["h-6 px-2 leading-5 rounded-lg", status.class],
      variant: status.variant,
    },
    () => status.label
  );
}

function getPipelineStatusBadge(pipeline: IngestionPipelineEntity): {
  class?: string;
  label: string;
  variant?: "default" | "secondary" | "destructive" | "outline";
} {
  if (pipeline.deleted) {
    return {
      label: "已删除",
      variant: "destructive",
    };
  }

  if (!pipeline.deployed) {
    return {
      class: "border-transparent",
      label: "未部署",
      variant: "secondary",
    };
  }

  if (pipeline.enabled === false) {
    return {
      class: "border-transparent bg-amber-600 text-white",
      label: "暂停的",
      variant: "outline",
    };
  }

  return {
    class: "border-transparent bg-emerald-600 text-white",
    label: "活跃的",
    variant: "default",
  };
}

function renderServiceCell(pipeline: IngestionPipelineEntity) {
  const serviceName = pipeline.service?.displayName || pipeline.service?.name || "-";

  return h("div", { class: "min-w-0 text-sm" }, [
    h("span", { class: "truncate", title: serviceName }, serviceName),
  ]);
}

function renderRetryCell(pipeline: IngestionPipelineEntity) {
  const latestState = String(latestRun(pipeline)?.pipelineState ?? "").toLowerCase();
  if (latestState !== "failed" || !pipeline.id) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }

  const key = rowKey(pipeline);
  return h(
    Button,
    {
      disabled: retryingKeys.value.has(key) || !props.permissions.editPipelines,
      onClick: () => void retryPipeline(pipeline),
      size: "sm",
      type: "button",
      variant: "link",
    },
    () => (retryingKeys.value.has(key) ? "重试中…" : "重试")
  );
}

async function retryPipeline(pipeline: IngestionPipelineEntity) {
  if (!pipeline.id) {
    return;
  }

  const key = rowKey(pipeline);
  retryingKeys.value.add(key);
  try {
    await metadataClient.api.settingsServices.deployIngestionPipeline(pipeline.id);
    toast.success(`采集任务 ${ingestionPipelineDisplayName(pipeline)} 已重新部署`);
    await pipelinesTable.refresh();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "重试采集任务失败");
  } finally {
    retryingKeys.value.delete(key);
  }
}
</script>
