<template>
  <OntologyPage
    contained
    description="查看当前应用的推理、批量实例生成、SHACL 校验和发布任务的持久化状态；任务追踪由手动刷新读取，离开页面不中断已受理任务。"
    title="异步任务中心"
  >
    <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden">
      <div class="flex shrink-0 flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-2">
          <Select v-model="filterType" :options="typeOptions" class="w-56" placeholder="全部类型" clearable />
          <Select v-model="filterStatus" :options="statusOptions" class="w-48" placeholder="全部状态" clearable />
        </div>
        <div class="ml-auto flex items-center gap-2">
          <Button @click="inferenceOpen = true"><Sparkles class="size-4" />提交推理</Button>
          <Button variant="outline" :disabled="jobsLoading" @click="refresh"><RefreshCwIcon class="size-4" :class="{ 'animate-spin': jobsLoading }" />刷新任务</Button>
        </div>
      </div>
      <p class="shrink-0 text-sm text-destructive" role="alert" v-if="jobsError">{{ jobsError }}</p>
      <div class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border">
        <DataTable fixed-layout :data-table="jobTable" />
      </div>
      <div v-if="selectedJob" class="shrink-0 max-h-72 overflow-y-auto rounded-lg border bg-muted/10 p-3">
        <div class="mb-2 flex items-center justify-between gap-2">
          <h3 class="text-sm font-semibold">
            任务详情 <span class="font-mono text-xs text-muted-foreground">{{ selectedJob.jobId }}</span>
          </h3>
          <div class="flex items-center gap-2">
            <Button size="sm" variant="outline" :disabled="detailLoading" @click="refreshDetail">
              <RefreshCwIcon class="size-3.5" />刷新详情
            </Button>
            <Button size="sm" variant="ghost" @click="selectedJob = null">关闭</Button>
          </div>
        </div>
        <p class="text-sm" role="alert" v-if="detailError">{{ detailError }}</p>
        <template v-else-if="selectedJob.error">
          <p class="text-sm text-destructive">{{ selectedJob.error }}</p>
        </template>
        <pre class="overflow-x-auto text-xs leading-5" v-else-if="selectedJob.result">{{ JSON.stringify(selectedJob.result, null, 2) }}</pre>
        <p class="text-sm text-muted-foreground" v-else-if="!isTerminal(selectedJob.status)">
          任务执行中（{{ statusLabel(selectedJob.status) }}），点击「刷新详情」获取最新状态。
        </p>
        <p class="text-sm text-muted-foreground" v-else>任务已完成，服务未返回结果报告。</p>
      </div>
    </div>
    <InferenceDialog :open="inferenceOpen" :application-name="application" @update:open="inferenceOpen = $event" :on-submitted="onSubmitted" />
  </OntologyPage>
</template>
<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { RefreshCwIcon, Sparkles } from "lucide-vue-next";
import { h, ref, watch } from "vue";
import { toast } from "vue-sonner";

import { Badge, Button, DataTable, RowActions, Select, useDataTable } from "@/components";
import {
  cancelJob,
  getJob,
  listJobs,
  type OntologyJob,
  retryJob,
} from "@/ontology/api/governance/workspaceJobs";
import InferenceDialog from "@/ontology/components/ontology-console/jobs/InferenceDialog.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";
import {
  useOntologyConfirm,
  useOntologyWorkspace,
} from "@/ontology/components/ontology-console/use-ontology-workspace";

defineOptions({ name: "OntologyJobsPage" });
const { application } = useOntologyWorkspace();
const confirm = useOntologyConfirm();
const filterType = ref("");
const filterStatus = ref("");
const jobsRows = ref<OntologyJob[]>([]);
const jobsLoading = ref(false);
const jobsError = ref("");
const inferenceOpen = ref(false);
const selectedJob = ref<OntologyJob | null>(null);
const detailLoading = ref(false);
const detailError = ref("");

const typeOptions = [
  { label: "推理任务", value: "INFERENCE" },
  { label: "实例生成", value: "INDIVIDUAL_GENERATION" },
  { label: "SHACL 校验", value: "SHACL_VALIDATION" },
  { label: "版本发布", value: "RELEASE_PUBLISH" },
];
const statusOptions = [
  { label: "排队中", value: "QUEUED" },
  { label: "运行中", value: "RUNNING" },
  { label: "已成功", value: "SUCCEEDED" },
  { label: "已失败", value: "FAILED" },
  { label: "已取消", value: "CANCELLED" },
];
function isTerminal(status: string): boolean {
  return ["SUCCEEDED", "FAILED", "CANCELLED"].includes(status);
}
function statusLabel(status: string): string {
  return statusOptions.find((option) => option.value === status)?.label ?? status;
}
function typeLabel(type: string): string {
  return typeOptions.find((option) => option.value === type)?.label ?? type;
}
function formatTime(value: string | null): string {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "-" : date.toLocaleString();
}

async function refresh(): Promise<void> {
  jobsLoading.value = true;
  jobsError.value = "";
  try {
    jobsRows.value = await listJobs({
      type: filterType.value || undefined,
      status: filterStatus.value || undefined,
      limit: 100,
    });
  } catch (cause) {
    jobsError.value = cause instanceof Error ? cause.message : String(cause);
  } finally {
    jobsLoading.value = false;
  }
}

async function refreshDetail(): Promise<void> {
  if (!selectedJob.value) return;
  detailLoading.value = true;
  detailError.value = "";
  try {
    selectedJob.value = await getJob(selectedJob.value.jobId);
  } catch (cause) {
    detailError.value = cause instanceof Error ? cause.message : String(cause);
  } finally {
    detailLoading.value = false;
  }
}

async function onCancel(row: OntologyJob): Promise<void> {
  if (
    !(await confirm(
      "请求取消任务",
      `任务 ${row.jobId}（${typeLabel(row.jobType)}）将请求取消，最终状态以刷新为准。是否继续？`
    ))
  )
    return;
  try {
    await cancelJob(row.jobId);
    toast.success("取消请求已提交");
    await refresh();
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : String(cause));
  }
}

async function onRetry(row: OntologyJob): Promise<void> {
  try {
    const job = await retryJob(row.jobId);
    toast.success(`重试已受理：${job.jobId}`);
    await refresh();
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : String(cause));
  }
}

function onSubmitted(job: OntologyJob): void {
  toast.success(`推理任务已受理：${job.jobId}`);
  selectedJob.value = job;
  void refresh();
}

const columns: ColumnDef<OntologyJob>[] = [
  {
    cell: ({ row }) =>
      h("div", { class: "min-w-0" }, [
        h("span", { class: "block truncate font-medium" }, typeLabel(row.original.jobType)),
        h(
          "span",
          {
            class: "block truncate font-mono text-xs text-muted-foreground",
            title: row.original.jobId,
          },
          row.original.jobId
        ),
      ]),
    header: "任务",
    id: "job",
    size: 230,
  },
  {
    accessorKey: "status",
    cell: ({ row }) =>
      h(
        Badge,
        {
          variant: "outline",
          class: row.original.status === "SUCCEEDED" ? "bg-emerald-600 text-white" : "",
        },
        () => statusLabel(row.original.status)
      ),
    header: "状态",
    size: 100,
  },
  {
    id: "progress",
    cell: ({ row }) => {
      const job = row.original;
      if (job.total && job.total > 0) {
        const percent = Math.min(100, Math.round(((job.processed || 0) / job.total) * 100));
        return h("span", { class: "text-sm tabular-nums" }, `${percent}%`);
      }
      return h("span", { class: "text-sm text-muted-foreground" }, statusLabel(job.status));
    },
    header: "进度",
    size: 90,
  },
  {
    accessorKey: "submittedAt",
    cell: ({ row }) =>
      h("span", { class: "text-sm text-muted-foreground" }, formatTime(row.original.submittedAt)),
    header: "提交时间",
    size: 160,
  },
  {
    id: "actions",
    cell: ({ row }) => {
      const job = row.original;
      const actions: RowAction[] = [
        { key: "result", label: "结果查看", onClick: () => (selectedJob.value = job) },
      ];
      if (!isTerminal(job.status)) {
        actions.push({ key: "cancel", label: "取消", onClick: () => onCancel(job) });
      } else {
        actions.push({ key: "retry", label: "重试", onClick: () => onRetry(job) });
      }
      return h(RowActions, { actions });
    },
    header: "操作",
    size: 160,
  },
];
const jobTable = useDataTable<OntologyJob>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: async () => ({ data: jobsRows.value, total: jobsRows.value.length }),
});
watch([jobsRows], () => void jobTable.refresh(true), { immediate: true });
watch([filterType, filterStatus, () => application.value], () => void refresh(), {
  immediate: true,
});
watch(application, () => {
  selectedJob.value = null;
  filterType.value = "";
  filterStatus.value = "";
});
</script>
