<script setup lang="ts">
/**
 * 管线运维面板（Dialog）：部署/启用暂停/终止 + run 状态列表 +
 * 日志抽屉（MinIO 正文）+ SSE 进度流（Last-Event-ID 续读）。
 */

import { CopyIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { Badge, Button, Loading, Modal, Switch } from "@/components";
import { Progress } from "@/components/ui/progress";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { consumeSse, type SseMessage } from "@/framework/api/sse";
import {
  confirmAction,
  getErrorMessage,
  notifyError,
  notifySuccess,
} from "@/framework/utils/feedback";
import type { IngestionPipeline, PipelineRunStatus } from "@/ontology/api/catalog/pipeline";
import {
  deletePipelineRun,
  deployPipeline,
  getPipelineLog,
  killPipelineRuns,
  listPipelineStatus,
  pipelineProgressStreamPath,
  togglePipelineIngestion,
} from "@/ontology/api/catalog/pipeline";

const props = defineProps<{
  pipeline: IngestionPipeline;
  open: boolean;
}>();

const emit = defineEmits<{ "update:open": [value: boolean]; changed: [] }>();

const runs = ref<PipelineRunStatus[]>([]);
const loading = ref(false);
const toggling = ref(false);

const logSheetOpen = ref(false);
const logRunId = ref("");
const logText = ref("");
const logLoading = ref(false);

// SSE 进度（Latest-Event-ID 游标断线续读）
const progressPercent = ref<number | null>(null);
const progressText = ref("");
const streamingRunId = ref("");
let progressAbort: AbortController | null = null;

const latestRun = computed(() => runs.value[0] ?? null);
const runningRun = computed(
  () =>
    runs.value.find((run) =>
      (run.executionStatus ?? []).some((entry) => entry.executionStatus === "running")
    ) ?? null
);

async function loadRuns() {
  loading.value = true;
  try {
    runs.value = await listPipelineStatus(props.pipeline.fullyQualifiedName, 10);
  } catch (error) {
    notifyError(getErrorMessage(error, "运行状态加载失败"));
  } finally {
    loading.value = false;
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      progressPercent.value = null;
      progressText.value = "";
      loadRuns();
    } else {
      stopProgressStream();
    }
  },
  { immediate: true }
);

async function handleDeploy() {
  try {
    await deployPipeline(props.pipeline.id);
    notifySuccess(`已部署: ${props.pipeline.name}`);
    emit("changed");
  } catch (error) {
    notifyError(getErrorMessage(error, "部署失败"));
  }
}

async function handleToggle(enabled: boolean) {
  toggling.value = true;
  try {
    await togglePipelineIngestion(props.pipeline.id);
    notifySuccess(enabled ? "已启用摄取" : "已暂停摄取");
    emit("changed");
  } catch (error) {
    notifyError(getErrorMessage(error, "切换失败"));
  } finally {
    toggling.value = false;
  }
}

async function handleKill() {
  if (
    !(await confirmAction({
      title: "终止运行",
      description: `终止「${props.pipeline.name}」运行中的 run？`,
    }))
  ) {
    return;
  }
  try {
    await killPipelineRuns(props.pipeline.id);
    notifySuccess("已终止运行中的 run");
    await loadRuns();
    emit("changed");
  } catch (error) {
    notifyError(getErrorMessage(error, "终止失败"));
  }
}

async function handleDeleteRun(run: PipelineRunStatus) {
  if (!(await confirmAction({ title: "删除运行记录", description: `删除 run ${run.runId}？` }))) {
    return;
  }
  try {
    await deletePipelineRun(props.pipeline.fullyQualifiedName, run.runId);
    notifySuccess(`已删除运行记录: ${run.runId}`);
    await loadRuns();
  } catch (error) {
    notifyError(getErrorMessage(error, "删除失败"));
  }
}

async function openLog(runId: string) {
  logRunId.value = runId;
  logSheetOpen.value = true;
  logLoading.value = true;
  logText.value = "";
  try {
    logText.value = await getPipelineLog(props.pipeline.fullyQualifiedName, runId);
  } catch {
    logText.value = "日志已过期或不存在";
  } finally {
    logLoading.value = false;
  }
}

async function copyLog() {
  if (!logText.value) {
    return;
  }
  try {
    await navigator.clipboard.writeText(logText.value);
    notifySuccess("日志已复制");
  } catch {
    notifyError("复制日志失败");
  }
}

function runState(run: PipelineRunStatus): string {
  return run.executionStatus?.[0]?.executionStatus ?? "-";
}

function formatTs(value: number | undefined): string {
  if (!value) return "-";
  return new Date(value).toLocaleString();
}

// ------------------------------------------------------------------
// SSE 进度流订阅（running run 存在时启动；断线 3s 后带 Last-Event-ID 重连）
// ------------------------------------------------------------------

function stopProgressStream() {
  progressAbort?.abort();
  progressAbort = null;
  streamingRunId.value = "";
}

async function startProgressStream(runId: string) {
  stopProgressStream();
  streamingRunId.value = runId;
  let lastEventId = "0";
  const abort = new AbortController();
  progressAbort = abort;
  while (!abort.signal.aborted && streamingRunId.value === runId) {
    try {
      await consumeSse(pipelineProgressStreamPath(props.pipeline.fullyQualifiedName, runId), {
        signal: abort.signal,
        headers: { "Last-Event-ID": lastEventId },
        onEvent: (message: SseMessage) => {
          if (message.id) lastEventId = message.id;
          applyProgress(message);
        },
      });
      break; // 服务端正常关流（run 结束）
    } catch {
      if (abort.signal.aborted) break;
      await new Promise((resolve) => setTimeout(resolve, 3000));
    }
  }
}

function applyProgress(message: SseMessage) {
  const body = (message.data ?? {}) as {
    progress?: Record<string, unknown> | null;
    [key: string]: unknown;
  };
  const inner = body.progress ?? body;
  progressText.value = JSON.stringify(inner);
  const percent = (inner as { progress?: unknown }).progress;
  if (typeof percent === "number") {
    progressPercent.value = Math.min(100, Math.max(0, Math.round(percent * 100)));
  }
}

watch(runningRun, (run) => {
  if (props.open && run) {
    startProgressStream(run.runId);
  } else {
    stopProgressStream();
  }
});
</script>

<template>
  <Modal
    :model-value="open"
    :title="`运维面板：${pipeline.displayName || pipeline.name}`"
    size="xl"
    @update:model-value="(value) => emit('update:open', value)"
  >
    <div class="space-y-4" data-testid="pipeline-ops-dialog">
      <!-- 运维操作 -->
      <div class="flex flex-wrap items-center gap-2 rounded-lg bg-muted/30 px-4 py-3">
        <Button variant="outline" size="sm" data-testid="ops-deploy" @click="handleDeploy">
          部署
        </Button>
        <div class="flex items-center gap-2 text-sm">
          <Switch
            :model-value="pipeline.enabled !== false"
            :disabled="toggling"
            data-testid="ops-toggle"
            @update:model-value="handleToggle"
          />
          <span>{{ pipeline.enabled !== false ? "摄取中" : "已暂停" }}</span>
        </div>
        <Button variant="outline" size="sm" class="text-destructive" data-testid="ops-kill" @click="handleKill">
          终止运行
        </Button>
        <Button variant="ghost" size="sm" data-testid="ops-refresh" @click="loadRuns">刷新</Button>
        <Badge v-if="props.pipeline.deployed" variant="secondary" class="h-6 px-2 leading-5 rounded-lg">
          已部署
        </Badge>
      </div>

      <!-- SSE 进度条 -->
      <div v-if="runningRun" class="rounded-lg bg-muted/30 px-4 py-3" data-testid="ops-progress">
        <div class="mb-2 flex items-center justify-between text-xs text-muted-foreground">
          <span>实时进度（run {{ runningRun.runId }}）</span>
          <span v-if="progressPercent !== null">{{ progressPercent }}%</span>
        </div>
        <Progress :model-value="progressPercent ?? 0" />
        <p v-if="progressText" class="mt-1 truncate text-xs text-muted-foreground">{{ progressText }}</p>
      </div>

      <!-- run 状态列表 -->
      <div class="rounded-lg ring-1 ring-foreground/10">
        <div class="border-b px-4 py-2 text-sm font-medium">运行记录（近 {{ runs.length }} 条）</div>
        <div v-if="loading" class="px-4 py-3"><Loading /></div>
        <ul v-else-if="runs.length" class="divide-y text-sm" data-testid="ops-run-list">
          <li v-for="run in runs" :key="run.runId" class="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5">
            <div class="min-w-0">
              <p class="truncate font-mono text-xs">{{ run.runId }}</p>
              <p class="mt-0.5 text-xs text-muted-foreground">
                {{ runState(run) }} · {{ formatTs(run.executionStatus?.[0]?.startTime) }} ~
                {{ formatTs(run.executionStatus?.[0]?.endTime) }}
              </p>
            </div>
            <div class="flex items-center gap-1">
              <Button variant="ghost" size="sm" :data-testid="`run-log-${run.runId}`" @click="openLog(run.runId)">
                日志
              </Button>
              <Button
                variant="ghost"
                size="sm"
                class="text-destructive"
                :data-testid="`run-delete-${run.runId}`"
                @click="handleDeleteRun(run)"
              >
                删除
              </Button>
            </div>
          </li>
        </ul>
        <p v-else class="px-4 py-3 text-sm text-muted-foreground" data-testid="ops-run-empty">
          暂无运行记录
        </p>
      </div>
      <p v-if="latestRun" class="text-xs text-muted-foreground">
        最近 run：{{ latestRun.runId }}（{{ runState(latestRun) }}）
      </p>
    </div>
  </Modal>

  <!-- 日志抽屉 -->
  <Sheet :open="logSheetOpen" @update:open="(value) => (logSheetOpen = value)">
    <SheetContent side="right" class="w-full overflow-hidden data-[side=right]:sm:max-w-4xl">
      <SheetHeader class="shrink-0">
        <div class="flex items-center justify-between gap-2 pr-8">
          <SheetTitle>运行日志（{{ logRunId }}）</SheetTitle>
          <Button
            variant="ghost"
            size="icon"
            class="size-7 shrink-0"
            :disabled="logLoading || !logText"
            data-testid="ops-log-copy"
            @click="copyLog"
          >
            <CopyIcon class="size-4" />
            <span class="sr-only">复制日志</span>
          </Button>
        </div>
      </SheetHeader>
      <div class="flex min-h-0 flex-1 flex-col px-4 pb-4" data-testid="ops-log-drawer">
        <div v-if="logLoading"><Loading /></div>
        <pre v-else class="min-h-0 flex-1 overflow-auto whitespace-pre-wrap rounded-lg bg-muted/40 p-3 text-xs leading-5" data-testid="ops-log-text">{{ logText }}</pre>
      </div>
    </SheetContent>
  </Sheet>
</template>
