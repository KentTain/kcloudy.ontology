<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[85vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-3xl">
      <DialogHeader class="shrink-0 border-b px-6 py-5">
        <DialogTitle class="flex items-center gap-2">
          {{ question?.name }}
          <Badge v-if="isLegacy" variant="outline">legacy</Badge>
        </DialogTitle>
        <DialogDescription>问题定义与验证历史（左侧选择运行，右侧查看结果与证据）。</DialogDescription>
      </DialogHeader>
      <div class="flex min-h-0 flex-1 gap-4 overflow-hidden px-6 py-5" data-testid="cq-detail">
        <!-- 左：问题定义 + 运行历史列表 -->
        <div class="flex w-64 shrink-0 flex-col gap-4 overflow-y-auto">
          <section>
            <h3 class="mb-2 text-sm font-semibold">问题定义</h3>
            <dl class="space-y-1 text-xs" data-testid="cq-detail-definition">
              <div class="flex justify-between gap-2">
                <dt class="text-muted-foreground">模式</dt>
                <dd>{{ isLegacy ? "SPARQL（legacy）" : definitionLabel }}</dd>
              </div>
              <div class="flex justify-between gap-2">
                <dt class="text-muted-foreground">断言</dt>
                <dd>{{ assertionLabel }}</dd>
              </div>
              <div class="flex justify-between gap-2">
                <dt class="text-muted-foreground">必测</dt>
                <dd>{{ question?.required ? "是" : "否" }}</dd>
              </div>
              <div class="flex justify-between gap-2">
                <dt class="text-muted-foreground">版本</dt>
                <dd>v{{ question?.version }}</dd>
              </div>
            </dl>
            <pre v-if="isLegacy && question?.sparql" class="mt-2 max-h-32 overflow-y-auto whitespace-pre-wrap break-all rounded bg-muted/30 p-2 font-mono text-xs">{{ question.sparql }}</pre>
          </section>
          <section class="min-h-0 flex-1">
            <h3 class="mb-2 text-sm font-semibold">验证历史</h3>
            <p v-if="historyLoading" class="text-xs text-muted-foreground">加载中…</p>
            <p v-else-if="!history.length" class="text-xs text-muted-foreground">尚无运行记录。</p>
            <ul v-else class="space-y-1">
              <li v-for="run in history" :key="run.id">
                <button
                  type="button"
                  class="w-full rounded border px-2 py-1.5 text-left text-xs hover:bg-muted/40"
                  :class="selectedId === run.id ? 'border-primary bg-muted/40' : ''"
                  @click="selectedId = run.id"
                >
                  <div class="flex items-center justify-between gap-1">
                    <span>{{ formatTime(run.at) }}</span>
                    <Badge :variant="statusVariant(run)">{{ statusLabel(run) }}</Badge>
                  </div>
                  <div class="text-muted-foreground">v{{ run.questionVersion ?? "?" }} · {{ run.rowCount ?? 0 }} 行</div>
                </button>
              </li>
            </ul>
          </section>
        </div>
        <!-- 右：运行结果与证据 -->
        <div class="min-w-0 flex-1 overflow-y-auto" data-testid="cq-detail-run">
          <template v-if="selected">
            <div class="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <Badge :variant="statusVariant(selected)">{{ statusLabel(selected) }}</Badge>
              <span>运行于 {{ formatTime(selected.at) }}</span>
              <span v-if="selected.fingerprint" class="font-mono">指纹 {{ selected.fingerprint.slice(0, 12) }}…</span>
            </div>
            <p v-if="selected.explanation" class="mb-2 text-sm text-muted-foreground">{{ selected.explanation }}</p>
            <div v-if="selected.missing?.length || selected.unexpected?.length" class="mb-3 grid gap-2 sm:grid-cols-2">
              <div class="rounded border p-2" data-testid="cq-detail-missing">
                <p class="mb-1 text-xs font-medium">缺失（期望未命中）{{ selected.missing?.length ?? 0 }}</p>
                <ul class="space-y-0.5 font-mono text-xs text-muted-foreground">
                  <li v-for="item in selected.missing" :key="item" class="break-all">{{ item }}</li>
                </ul>
              </div>
              <div class="rounded border p-2" data-testid="cq-detail-unexpected">
                <p class="mb-1 text-xs font-medium">多余（实际多出）{{ selected.unexpected?.length ?? 0 }}</p>
                <ul class="space-y-0.5 font-mono text-xs text-muted-foreground">
                  <li v-for="item in selected.unexpected" :key="item" class="break-all">{{ item }}</li>
                </ul>
              </div>
            </div>
            <div v-if="selected.results?.length" class="mb-3">
              <p class="mb-1 text-xs font-medium">结果（{{ selected.results.length }} 行）</p>
              <ul class="space-y-1" data-testid="cq-detail-results">
                <li v-for="row in selected.results" :key="row.uri" class="rounded border px-2 py-1 text-xs">
                  <span class="font-medium">{{ row.label ?? row.uri }}</span>
                  <span v-if="row.businessKey" class="ml-1 text-muted-foreground">[{{ row.businessKey }}]</span>
                  <span v-if="row.value !== undefined" class="ml-1 text-muted-foreground">→ {{ row.value }}</span>
                </li>
              </ul>
            </div>
            <p v-if="selected.evidenceLimited" class="mb-2 text-xs text-amber-600">证据仅展示前 100 条。</p>
            <div v-if="selected.error" class="rounded border border-destructive/40 bg-destructive/5 p-2 text-xs text-destructive">
              {{ selected.error }}
            </div>
            <pre v-else-if="isLegacy && selected.actual?.length" class="overflow-x-auto rounded bg-muted/30 p-2 text-xs">{{ JSON.stringify(selected.actual, null, 2) }}</pre>
            <p v-else-if="!selected.results?.length && !selected.error" class="text-sm text-muted-foreground">无结果行。</p>
          </template>
          <p v-else class="text-sm text-muted-foreground">从左侧选择一次运行查看结果与证据。</p>
        </div>
      </div>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { computed, ref, watch } from "vue";

import {
  Badge,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components";
import {
  type CompetencyQuestion,
  type CompetencyRun,
  competencyRunHistory,
} from "@/ontology/api/governance/workspaceCompetency";

defineOptions({ name: "CompetencyQuestionDetailDialog" });

const props = defineProps<{ question: CompetencyQuestion | null; application: string }>();

const open = ref(false);
const history = ref<CompetencyRun[]>([]);
const historyLoading = ref(false);
const selectedId = ref("");

const isLegacy = computed(() => (props.question?.mode ?? "SPARQL") === "SPARQL");
const kindLabels: Record<string, string> = {
  list: "清单",
  filter: "过滤",
  relationship: "关系",
};
const definitionLabel = computed(() => {
  const q = props.question;
  if (!q?.kind) return "-";
  const kind = kindLabels[q.kind] ?? q.kind;
  return q.propertyUri ? `${kind} · ${q.operator ?? ""} ${q.value ?? ""}`.trim() : kind;
});
const assertionLabels: Record<string, string> = {
  nonempty: "非空",
  empty: "为空",
  count: "计数",
  exact: "精确匹配",
};
const assertionLabel = computed(() => {
  const q = props.question;
  if (!q?.assertion) return "-";
  if (q.assertion === "count") return `计数 = ${q.expectedCount ?? 0}`;
  return assertionLabels[q.assertion] ?? q.assertion;
});
const selected = computed(() => history.value.find((run) => run.id === selectedId.value) ?? null);

watch(
  () => props.question,
  async (question) => {
    if (!question) return;
    open.value = true;
    historyLoading.value = true;
    selectedId.value = "";
    try {
      history.value = await competencyRunHistory(props.application, question.id);
      if (history.value.length) selectedId.value = history.value[0].id;
    } finally {
      historyLoading.value = false;
    }
  }
);

function statusLabel(run: CompetencyRun): string {
  const status = run.status;
  if (status === "passed") return "通过";
  if (status === "failed") return "未通过";
  if (status === "blocked") return "受阻";
  if (status === "error") return "错误";
  return run.error ? "错误" : `${run.rowCount ?? 0} 行`;
}

function statusVariant(run: CompetencyRun): "default" | "destructive" | "secondary" | "outline" {
  if (run.status === "passed") return "default";
  if (run.status === "failed" || run.status === "error" || run.error) return "destructive";
  return "secondary";
}

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "-" : date.toLocaleString();
}

function handleOpenChange(value: boolean): void {
  if (!value) open.value = false;
}
</script>
