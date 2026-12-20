<template>
  <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden">
    <div class="flex min-h-80 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
        <Button class="mt-3" size="sm" type="button" variant="outline" @click="loadRuns">重试</Button>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!runs.length">
      <div>
        <InboxIcon class="mx-auto size-8 text-muted-foreground" />
        <p class="mt-2 text-sm text-muted-foreground">暂无执行记录；触发采集后批次状态将在此展示。</p>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto pr-1" v-else>
      <div class="overflow-hidden rounded-lg border" :key="run.runId" v-for="run in runs">
        <button
          class="grid w-full grid-cols-[auto_1fr_1fr_1fr_1fr] items-center gap-3 px-4 py-3 text-left text-sm hover:bg-muted/40"
          type="button"
          @click="toggleExpand(run)">
          <ChevronRightIcon
            class="size-4 shrink-0 text-muted-foreground transition-transform"
            :class="{ 'rotate-90': expandedRunId === run.runId }" />
          <span class="truncate">{{ formatDateTime(run.timestamp) }}</span>
          <span>
            <Badge :class="['h-6 px-2 leading-5 rounded-lg', statusClass(run.executionStatus)]" variant="default">
              {{ stateLabel(run.executionStatus) }}
            </Badge>
          </span>
          <span class="truncate text-muted-foreground">{{ formatEndedAt(run) }}</span>
          <span class="truncate text-muted-foreground">{{ formatDuration(run) }}</span>
        </button>

        <div class="border-t bg-muted/20 px-4 py-3" v-if="expandedRunId === run.runId">
          <div class="flex min-h-20 items-center justify-center text-sm text-muted-foreground" v-if="tasksLoading">
            <Loader2Icon class="size-4 animate-spin" />
          </div>
          <div class="py-2 text-center text-sm text-muted-foreground" v-else-if="tasksErrorMessage">
            {{ tasksErrorMessage }}
          </div>
          <div class="py-2 text-center text-sm text-muted-foreground" v-else-if="!tasks.length">
            摄取执行未写入任务清单（H1）：该工作流 payload 无 tasks 数据，任务明细暂缺。
          </div>
          <div class="flex flex-col gap-1.5" v-else>
            <div class="grid grid-cols-[1fr_1fr_2fr] gap-3 text-xs font-medium text-muted-foreground">
              <span>任务名</span>
              <span>显示名</span>
              <span>描述</span>
            </div>
            <div
              class="grid grid-cols-[1fr_1fr_2fr] gap-3 rounded-md border px-3 py-2 text-sm"
              :key="task.name"
              v-for="task in tasks">
              <span class="truncate font-medium" :title="task.name">{{ task.name }}</span>
              <span class="truncate text-muted-foreground" :title="task.displayName ?? ''">{{ task.displayName || "-" }}</span>
              <span class="truncate text-muted-foreground" :title="task.description ?? ''">{{ task.description || "-" }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, ChevronRightIcon, InboxIcon, Loader2Icon } from "@lucide/vue";
import { ref, watch } from "vue";

import { Badge, Button } from "@/components";
import {
  type PipelineStatusRow,
  type PipelineTaskItem,
  metadataClient,
} from "@/ontology/api/om";
import { formatDateTime } from "../common/service-detail/service-detail-utils";

const props = defineProps<{
  fqn: string;
}>();

const loading = ref(false);
const errorMessage = ref("");
const runs = ref<PipelineStatusRow[]>([]);
const expandedRunId = ref<string>();
const tasks = ref<PipelineTaskItem[]>([]);
const tasksLoading = ref(false);
const tasksErrorMessage = ref("");
let tasksLoaded = false;
let loadId = 0;

watch(
  () => props.fqn,
  () => {
    void loadRuns();
  },
  { immediate: true }
);

async function loadRuns() {
  if (!props.fqn) {
    return;
  }
  const id = ++loadId;
  // 工作流切换重置展开态与任务缓存，防上一条管线任务明细串显
  expandedRunId.value = undefined;
  tasks.value = [];
  tasksErrorMessage.value = "";
  tasksLoaded = false;
  loading.value = true;
  errorMessage.value = "";
  try {
    const response = await metadataClient.api.pipeline.listPipelineStatus(props.fqn, { limit: 100 });
    if (id !== loadId) {
      return;
    }
    runs.value = (response.data ?? []).slice().sort((a, b) => (a.timestamp ?? 0) - (b.timestamp ?? 0)).reverse();
  } catch (error) {
    if (id !== loadId) {
      return;
    }
    errorMessage.value = error instanceof Error ? error.message : "执行记录加载失败";
  } finally {
    if (id === loadId) {
      loading.value = false;
    }
  }
}

function toggleExpand(run: PipelineStatusRow) {
  if (expandedRunId.value === run.runId) {
    expandedRunId.value = undefined;
    return;
  }
  expandedRunId.value = run.runId;
  void loadTasks();
}

async function loadTasks() {
  if (tasksLoaded) {
    return;
  }
  tasksLoading.value = true;
  tasksErrorMessage.value = "";
  try {
    const response = await metadataClient.api.pipeline.getPipelineTasks(props.fqn);
    tasks.value = response.data ?? [];
    tasksLoaded = true;
  } catch (error) {
    tasksErrorMessage.value = error instanceof Error ? error.message : "任务清单加载失败";
  } finally {
    tasksLoading.value = false;
  }
}

function stateLabel(state?: string | null) {
  const normalized = String(state ?? "").trim();
  if (!normalized) {
    return "未知";
  }
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function statusClass(state?: string | null) {
  switch (String(state ?? "").toLowerCase()) {
    case "success":
      return "border-transparent bg-emerald-600 text-white";
    case "failed":
      return "border-transparent bg-red-600 text-white";
    case "running":
      return "border-transparent bg-blue-600 text-white";
    case "pending":
      return "border-transparent bg-muted text-muted-foreground";
    default:
      return "border-transparent bg-muted text-muted-foreground";
  }
}

function formatEndedAt(run: PipelineStatusRow) {
  if (!run.endedAt) {
    return "-";
  }
  return formatDateTime(new Date(run.endedAt).getTime());
}

function formatDuration(run: PipelineStatusRow) {
  if (!run.timestamp || !run.endedAt) {
    return "-";
  }
  const durationMs = new Date(run.endedAt).getTime() - run.timestamp;
  if (!Number.isFinite(durationMs) || durationMs < 0) {
    return "-";
  }
  if (durationMs < 1000) {
    return `${durationMs}ms`;
  }
  const seconds = Math.round(durationMs / 1000);
  if (seconds < 60) {
    return `${seconds}s`;
  }
  const minutes = Math.floor(seconds / 60);
  return `${minutes}m${seconds % 60}s`;
}
</script>
