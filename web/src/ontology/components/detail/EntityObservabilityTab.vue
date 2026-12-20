<script setup lang="ts">
/**
 * 可观测性 tab（横切）：画像概要/质量概要/运行状态三卡片，前端聚合既有
 * 查询面（tableProfile latest / testCases+testCaseResult / pipelineObservability），
 * 不建后端聚合端点（D2 裁决）。启用 table/databaseSchema；未覆盖数据空态。
 */
import { Activity, Gauge, ShieldCheck } from "@lucide/vue";
import { computed, onMounted, ref } from "vue";

import { Badge } from "@/components";
import {
  getLatestTestCaseResult,
  listTestCases,
  type TestCase,
} from "@/ontology/api/quality/quality";
import {
  getLatestTableProfile,
  getPipelineObservability,
  type PipelineObservabilityEntry,
  type ProfileEntry,
} from "@/ontology/api/shared/entityDataPlane";

const props = defineProps<{
  entityType: string;
  fqn: string;
  entity: Record<string, unknown>;
}>();

const loading = ref(true);

// 画像概要（仅 table 有画像查询面）
const profile = ref<ProfileEntry | null>(null);
const hasProfileSurface = computed(() => props.entityType === "table");

// 质量概要（testCase entityLink 前端过滤 + 最新结果抽样）
const linkedCases = ref<TestCase[]>([]);
const resultSummary = ref<{ passed: number; failed: number; other: number; sampled: number }>({
  passed: 0,
  failed: 0,
  other: 0,
  sampled: 0,
});
const RESULT_SAMPLE_LIMIT = 5;

// 运行状态（payload pipelineObservability section，仅 table）
const pipelineEntries = ref<PipelineObservabilityEntry[]>([]);

const QUALITY_PASS_STATES = new Set(["Success", "Passed", "success", "passed"]);

function profileMetrics(entry: ProfileEntry): { label: string; value: string }[] {
  const known = new Set(["profiledAt", "columnName"]);
  const rows: { label: string; value: string }[] = [];
  for (const [key, value] of Object.entries(entry)) {
    if (known.has(key)) continue;
    if (typeof value === "number" || typeof value === "string" || typeof value === "boolean") {
      rows.push({ label: key, value: String(value) });
    }
  }
  return rows.slice(0, 6);
}

function pipelineState(entry: PipelineObservabilityEntry): string {
  const status = entry.pipelineStatuses;
  if (Array.isArray(status) && status.length) {
    return String((status[status.length - 1] as Record<string, unknown>)?.state ?? "-");
  }
  return String(entry.state ?? entry.status ?? "-");
}

onMounted(async () => {
  const tasks: Promise<void>[] = [];

  if (hasProfileSurface.value) {
    tasks.push(
      getLatestTableProfile(props.fqn)
        .then((data) => {
          profile.value = data;
        })
        .catch(() => {
          profile.value = null;
        })
    );
    tasks.push(
      getPipelineObservability(String(props.entity.id ?? ""))
        .then((rows) => {
          pipelineEntries.value = rows;
        })
        .catch(() => {
          pipelineEntries.value = [];
        })
    );
  }

  tasks.push(
    listTestCases()
      .then(async (cases) => {
        linkedCases.value = cases.filter((testCase) => testCase.entityLink?.includes(props.fqn));
        const sampled = linkedCases.value.slice(0, RESULT_SAMPLE_LIMIT);
        const results = await Promise.allSettled(
          sampled.map((testCase) => getLatestTestCaseResult(testCase.fullyQualifiedName))
        );
        const summary = { passed: 0, failed: 0, other: 0, sampled: 0 };
        for (const result of results) {
          const status = result.status === "fulfilled" ? result.value?.result?.status : undefined;
          if (!status) continue;
          summary.sampled += 1;
          if (QUALITY_PASS_STATES.has(String(status))) summary.passed += 1;
          else if (String(status).toLowerCase() === "failed") summary.failed += 1;
          else summary.other += 1;
        }
        resultSummary.value = summary;
      })
      .catch(() => {
        linkedCases.value = [];
      })
  );

  await Promise.allSettled(tasks);
  loading.value = false;
});

const hasAnyData = computed(
  () => !!profile.value || linkedCases.value.length > 0 || pipelineEntries.value.length > 0
);
</script>

<template>
  <div class="space-y-4" data-testid="observability-tab">
    <p v-if="loading" class="text-sm text-muted-foreground">可观测数据加载中…</p>

    <template v-else>
      <p
        v-if="!hasAnyData"
        class="rounded-xl bg-card px-5 py-10 text-center text-sm text-muted-foreground ring-1 ring-foreground/10 shadow-sm"
        data-testid="observability-empty"
      >
        暂无画像、质量或采集任务运行数据；可在质量测试与采集任务页建立关联
      </p>

      <div v-else class="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <!-- 画像概要 -->
        <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="observability-profile-card">
          <div class="flex items-center gap-2 border-b px-4 py-2.5 text-sm font-medium">
            <Gauge class="h-4 w-4 text-muted-foreground" /> 画像概要
          </div>
          <div class="px-4 py-3 text-sm">
            <template v-if="profile">
              <p class="text-xs text-muted-foreground">最近画像时间</p>
              <p class="mb-2">{{ profile.profiledAt ?? "-" }}</p>
              <dl class="space-y-1">
                <div v-for="metric in profileMetrics(profile)" :key="metric.label" class="flex justify-between gap-2">
                  <dt class="text-muted-foreground">{{ metric.label }}</dt>
                  <dd>{{ metric.value }}</dd>
                </div>
              </dl>
            </template>
            <p v-else class="text-muted-foreground" data-testid="profile-empty">暂无画像数据</p>
          </div>
        </div>

        <!-- 质量概要 -->
        <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="observability-quality-card">
          <div class="flex items-center gap-2 border-b px-4 py-2.5 text-sm font-medium">
            <ShieldCheck class="h-4 w-4 text-muted-foreground" /> 质量概要
          </div>
          <div class="px-4 py-3 text-sm">
            <template v-if="linkedCases.length">
              <p class="mb-2">
                关联检查项 <span class="font-semibold">{{ linkedCases.length }}</span> 个
                <span v-if="resultSummary.sampled" class="ml-1 text-xs text-muted-foreground">
                  （抽样 {{ resultSummary.sampled }}：成功 {{ resultSummary.passed }} / 失败 {{ resultSummary.failed }}）
                </span>
              </p>
              <ul class="space-y-1">
                <li
                  v-for="testCase in linkedCases.slice(0, 5)"
                  :key="testCase.id"
                  class="flex items-center justify-between gap-2"
                >
                  <span class="truncate" :title="testCase.fullyQualifiedName">{{ testCase.displayName || testCase.name }}</span>
                </li>
              </ul>
              <p v-if="linkedCases.length > 5" class="mt-1 text-xs text-muted-foreground">
                其余 {{ linkedCases.length - 5 }} 个见质量测试页
              </p>
            </template>
            <p v-else class="text-muted-foreground" data-testid="quality-empty">暂无关联检查项</p>
          </div>
        </div>

        <!-- 运行状态 -->
        <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="observability-pipeline-card">
          <div class="flex items-center gap-2 border-b px-4 py-2.5 text-sm font-medium">
            <Activity class="h-4 w-4 text-muted-foreground" /> 运行状态
          </div>
          <div class="px-4 py-3 text-sm">
            <template v-if="pipelineEntries.length">
              <ul class="space-y-1">
                <li
                  v-for="(entry, index) in pipelineEntries.slice(0, 5)"
                  :key="entry.pipelineFqn ?? index"
                  class="flex items-center justify-between gap-2"
                >
                  <span class="truncate" :title="entry.pipelineFqn">{{ entry.pipelineFqn ?? "-" }}</span>
                  <Badge variant="outline" class="h-5 shrink-0 px-1.5 leading-4 rounded-md">
                    {{ pipelineState(entry) }}
                  </Badge>
                </li>
              </ul>
            </template>
            <p v-else class="text-muted-foreground" data-testid="pipeline-empty">暂无采集任务运行数据</p>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
