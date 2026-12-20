<script setup lang="ts">
/**
 * 洞察 tab（服务详情系，D6 结论）：insights ≙ 管线运行状态/趋势聚合。
 * 数据源为既有查询面——关联管线（服务引用过滤，同 ingestion tab）逐条调
 * /pipelines/metrics + /pipelines/executionTrend + pipelineStatus，
 * 前端合并为成功率/执行趋势/最近运行三卡片；OM agent/高级面不建（C7）。
 */
import { computed, onMounted, ref } from "vue";

import { Badge, StatCard } from "@/components";
import {
  type ExecutionTrendPoint,
  getPipelineExecutionTrend,
  getPipelineMetrics,
  type IngestionPipeline,
  listIngestionPipelines,
  listPipelineStatus,
  type PipelineMetrics,
  type PipelineRunStatus,
} from "@/ontology/api/catalog/pipeline";

const props = defineProps<{
  entityType: string;
  fqn: string;
  entity: Record<string, unknown>;
}>();

const loading = ref(true);
const relatedPipelines = ref<IngestionPipeline[]>([]);
const metrics = ref<PipelineMetrics | null>(null);
const trendPoints = ref<ExecutionTrendPoint[]>([]);
const recentRuns = ref<{ runId: string; pipelineName: string; state: string; time: string }[]>([]);

/** 管线 payload 的服务引用名（service.name/fqn 优先，兼容 sourceConfig.serviceName） */
function serviceRefName(pipeline: IngestionPipeline): string | undefined {
  return (
    pipeline.service?.name ??
    pipeline.service?.fullyQualifiedName ??
    ((pipeline.sourceConfig?.config as Record<string, unknown> | undefined)?.serviceName as
      | string
      | undefined)
  );
}

const refCandidates = computed(() => [props.fqn, String(props.entity.name ?? "")].filter(Boolean));

function runState(run: PipelineRunStatus): string {
  return run.executionStatus?.[0]?.executionStatus ?? "-";
}

function formatTs(value: unknown): string {
  if (!value) return "-";
  return new Date(value as string | number).toLocaleString();
}

async function loadInsights() {
  try {
    const all = await listIngestionPipelines();
    relatedPipelines.value = all.filter((pipeline) => {
      const refName = serviceRefName(pipeline);
      return refName ? refCandidates.value.includes(refName) : false;
    });
    if (!relatedPipelines.value.length) return;

    const [metricResults, trendResults, runResults] = await Promise.all([
      Promise.allSettled(
        relatedPipelines.value.map((p) => getPipelineMetrics(p.fullyQualifiedName))
      ),
      Promise.allSettled(
        relatedPipelines.value.map((p) => getPipelineExecutionTrend(p.fullyQualifiedName))
      ),
      Promise.allSettled(
        relatedPipelines.value.map((p) => listPipelineStatus(p.fullyQualifiedName, 5))
      ),
    ]);

    const totals: PipelineMetrics = {
      totalRuns: 0,
      successful: 0,
      failed: 0,
      pending: 0,
      skipped: 0,
    };
    for (const result of metricResults) {
      if (result.status === "fulfilled") {
        totals.totalRuns += result.value.totalRuns ?? 0;
        totals.successful += result.value.successful ?? 0;
        totals.failed += result.value.failed ?? 0;
        totals.pending += result.value.pending ?? 0;
        totals.skipped += result.value.skipped ?? 0;
      }
    }
    metrics.value = totals;

    const byDate = new Map<string, ExecutionTrendPoint>();
    for (const result of trendResults) {
      if (result.status !== "fulfilled") continue;
      for (const point of result.value.data ?? []) {
        const merged = byDate.get(point.date) ?? {
          date: point.date,
          totalRuns: 0,
          successful: 0,
          failed: 0,
          pending: 0,
          skipped: 0,
        };
        merged.totalRuns += point.totalRuns ?? 0;
        merged.successful += point.successful ?? 0;
        merged.failed += point.failed ?? 0;
        merged.pending += point.pending ?? 0;
        merged.skipped += point.skipped ?? 0;
        byDate.set(point.date, merged);
      }
    }
    trendPoints.value = [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));

    const runs: { runId: string; pipelineName: string; state: string; time: string }[] = [];
    relatedPipelines.value.forEach((pipeline, index) => {
      const result = runResults[index];
      if (result?.status !== "fulfilled") return;
      for (const run of result.value) {
        runs.push({
          runId: run.runId,
          pipelineName: pipeline.displayName || pipeline.name,
          state: runState(run),
          time: formatTs(run.executionStatus?.[0]?.startTime),
        });
      }
    });
    recentRuns.value = runs.slice(0, 5);
  } finally {
    loading.value = false;
  }
}

onMounted(loadInsights);

const successRate = computed(() => {
  if (!metrics.value || metrics.value.totalRuns === 0) return null;
  return Math.round((metrics.value.successful / metrics.value.totalRuns) * 100);
});

const hasAnyRun = computed(
  () => (metrics.value?.totalRuns ?? 0) > 0 || trendPoints.value.length > 0
);
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="insights-tab">
    <div class="flex items-center justify-between border-b px-5 py-3 text-sm font-medium">
      <span>洞察</span>
      <span class="text-xs font-normal text-muted-foreground">关联采集任务运行状态与趋势聚合</span>
    </div>

    <div class="px-5 py-4">
      <p v-if="loading" class="text-sm text-muted-foreground">运行统计加载中…</p>

      <p v-else-if="!relatedPipelines.length" class="py-6 text-center text-sm text-muted-foreground" data-testid="insights-empty">
        该服务暂无关联采集任务；可在采集任务页新建并关联本服务
      </p>

      <p v-else-if="!hasAnyRun" class="py-6 text-center text-sm text-muted-foreground" data-testid="insights-no-runs">
        该服务下暂无采集任务运行记录；可在采集任务页触发执行
      </p>

      <template v-else>
        <div class="grid grid-cols-1 gap-3 lg:grid-cols-3">
          <!-- 成功率卡片 -->
          <StatCard
            label="成功率"
            :value="successRate !== null ? `${successRate}%` : '-'"
            accent="green"
            data-testid="insights-success-rate"
          >
            <template #footer>
              <div class="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                <span>总运行 {{ metrics?.totalRuns ?? 0 }}</span>
                <span class="text-emerald-600">成功 {{ metrics?.successful ?? 0 }}</span>
                <span class="text-destructive">失败 {{ metrics?.failed ?? 0 }}</span>
                <span>排队 {{ metrics?.pending ?? 0 }}</span>
              </div>
            </template>
          </StatCard>

          <!-- 执行趋势卡片 -->
          <StatCard label="执行趋势（按天）" accent="blue" data-testid="insights-trend">
            <template #footer>
              <div v-if="trendPoints.length" class="mt-3 space-y-1.5">
                <div
                  v-for="point in trendPoints"
                  :key="point.date"
                  class="flex items-center gap-2 text-xs"
                  :data-testid="`insights-trend-row-${point.date}`"
                >
                  <span class="w-20 shrink-0 tabular-nums text-muted-foreground">{{ point.date }}</span>
                  <div class="flex h-4 flex-1 items-end overflow-hidden rounded bg-muted">
                    <div
                      class="h-full bg-emerald-500/80"
                      :style="{ width: `${Math.round((point.successful / Math.max(point.totalRuns, 1)) * 100)}%` }"
                    />
                    <div
                      class="h-full bg-destructive/80"
                      :style="{ width: `${Math.round((point.failed / Math.max(point.totalRuns, 1)) * 100)}%` }"
                    />
                  </div>
                  <span class="w-8 shrink-0 text-right tabular-nums">{{ point.totalRuns }}</span>
                </div>
              </div>
              <p v-else class="mt-3 text-xs text-muted-foreground">暂无趋势数据</p>
            </template>
          </StatCard>

          <!-- 最近运行卡片 -->
          <StatCard label="最近运行" accent="purple" data-testid="insights-runs">
            <template #footer>
              <ul v-if="recentRuns.length" class="mt-3 space-y-2 text-xs">
                <li
                  v-for="run in recentRuns"
                  :key="run.runId"
                  class="flex items-center justify-between gap-2"
                  :data-testid="`insights-run-row-${run.runId}`"
                >
                  <div class="min-w-0">
                    <p class="truncate font-medium">{{ run.pipelineName }}</p>
                    <p class="truncate text-muted-foreground">{{ run.time }}</p>
                  </div>
                  <Badge
                    :variant="run.state === 'failed' ? 'destructive' : 'secondary'"
                    class="h-5 shrink-0 px-1.5 leading-4 rounded-md"
                  >
                    {{ run.state }}
                  </Badge>
                </li>
              </ul>
              <p v-else class="mt-3 text-xs text-muted-foreground">暂无运行记录</p>
            </template>
          </StatCard>
        </div>
      </template>
    </div>
  </div>
</template>
