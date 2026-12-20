<template>
  <OntologyPage
    contained
    description="以结构化问题（清单/过滤/关系）核验本体内容：运行判定、证据链与必测导出；存量自由 SPARQL 问题保留为 legacy。"
    title="能力问题 · CQ"
  >
    <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden">
      <!-- 工具条 -->
      <div class="flex shrink-0 flex-wrap items-center justify-between gap-3">
        <p class="text-xs text-muted-foreground" v-if="context">
          工作区指纹 {{ context.fingerprint.slice(0, 12) }}… ·
          类 {{ context.counts["CLASS"] ?? 0 }} / 属性 {{ context.counts["PROPERTY"] ?? 0 }} / 实例 {{ context.counts["INDIVIDUAL"] ?? 0 }}
        </p>
        <span v-else class="text-xs text-muted-foreground">工作区上下文加载中…</span>
        <div class="flex items-center gap-2">
          <div class="w-56">
            <Input
              :model-value="search"
              placeholder="搜索问题名称/说明"
              data-testid="cq-search"
              @update:model-value="(v) => (search = String(v))"
            />
          </div>
          <Button size="sm" @click="openCreate" data-testid="cq-create"><PlusIcon class="size-4" />新建问题</Button>
          <Button size="sm" variant="outline" :disabled="runAllBusy || !structuredQuestions.length" @click="runAll" data-testid="cq-run-all">
            {{ runAllBusy ? `运行中 ${runAllProgress}/${structuredQuestions.length}` : "运行全部" }}
          </Button>
          <Button size="sm" variant="outline" :disabled="exportDisabled" @click="exportReport" data-testid="cq-export">
            <DownloadIcon class="size-4" />导出报告
          </Button>
          <Button size="sm" variant="outline" :disabled="loading" @click="refresh">
            <RefreshCwIcon class="size-4" :class="{ 'animate-spin': loading }" />刷新
          </Button>
        </div>
      </div>
      <p v-if="exportBlockedReason" class="shrink-0 text-xs text-amber-600" role="alert" data-testid="cq-export-blocked">
        {{ exportBlockedReason }}
      </p>
      <!-- 统计卡 -->
      <div aria-label="能力问题统计" class="grid shrink-0 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        <StatCard v-for="card in statCards" :key="card.label" :label="card.label" :value="card.value" :accent="card.accent" />
      </div>
      <p class="shrink-0 text-sm text-destructive" role="alert" v-if="error">{{ error }}</p>
      <p class="shrink-0 text-sm text-muted-foreground" role="status" v-else-if="loading && !questions.length">正在加载能力问题…</p>
      <div v-else-if="!filteredQuestions.length" class="flex flex-1 items-center justify-center rounded-lg border border-dashed">
        <div class="text-center">
          <p class="text-sm font-medium">{{ questions.length ? "无匹配问题" : "还没有能力问题" }}</p>
          <p class="mt-1 text-xs text-muted-foreground">定义结构化验证问题，核验本体内容满足业务提问。</p>
        </div>
      </div>
      <div v-else class="min-h-0 flex-1 overflow-y-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead class="w-52">问题</TableHead>
              <TableHead class="w-64">断言</TableHead>
              <TableHead class="w-20">必测</TableHead>
              <TableHead class="w-36">最近运行</TableHead>
              <TableHead class="w-24 text-right">版本</TableHead>
              <TableHead class="w-52 text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-for="question in filteredQuestions" :key="question.id">
              <TableCell>
                <div class="flex items-center gap-1.5 font-medium">
                  {{ question.name }}
                  <Badge v-if="isLegacy(question)" variant="outline">legacy</Badge>
                </div>
                <div class="text-xs text-muted-foreground" v-if="question.description">{{ question.description }}</div>
              </TableCell>
              <TableCell class="text-xs text-muted-foreground">{{ assertionSummary(question) }}</TableCell>
              <TableCell>
                <Badge v-if="question.required" variant="default">必测</Badge>
                <span v-else class="text-xs text-muted-foreground">否</span>
              </TableCell>
              <TableCell>
                <template v-if="question.latestRun">
                  <div class="flex items-center gap-1.5">
                    <Badge :variant="statusVariant(question)">{{ statusLabel(question) }}</Badge>
                    <Badge v-if="isStale(question)" variant="outline" class="text-amber-600" data-testid="cq-stale">stale</Badge>
                  </div>
                  <div class="mt-0.5 text-xs text-muted-foreground">{{ formatTime(question.latestRun.at) }}</div>
                </template>
                <span v-else class="text-xs text-muted-foreground">未运行</span>
              </TableCell>
              <TableCell class="text-right text-muted-foreground">v{{ question.version }}</TableCell>
              <TableCell class="text-right">
                <Button size="sm" variant="ghost" :disabled="runningId === question.id" @click="runQuestion(question)">
                  {{ runningId === question.id ? "运行中…" : "运行" }}
                </Button>
                <Button size="sm" variant="ghost" @click="openDetail(question)">详情</Button>
                <Button v-if="!isLegacy(question)" size="sm" variant="ghost" @click="openEdit(question)">编辑</Button>
                <Button size="sm" variant="ghost" class="text-destructive" @click="removeQuestion(question)">删除</Button>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </div>
    <!-- 新建/编辑（结构化）弹窗 -->
    <CreateCompetencyQuestionDialog ref="createDialog" :application="application" @saved="onSaved" />
    <!-- 详情（定义 + 验证历史左右结构）弹窗 -->
    <CompetencyQuestionDetailDialog :question="detailQuestion" :application="application" />
  </OntologyPage>
</template>

<script lang="ts" setup>
import { DownloadIcon, PlusIcon, RefreshCwIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";

import { Badge, Button, Input, StatCard, type StatCardAccent } from "@/components";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  type CompetencyContext,
  type CompetencyQuestion,
  type CompetencyRun,
  competencyContext,
  deleteCompetencyQuestion,
  listCompetencyQuestions,
  runCompetencyQuestion,
} from "@/ontology/api/governance/workspaceCompetency";
import CompetencyQuestionDetailDialog from "@/ontology/components/ontology-console/competency-questions/CompetencyQuestionDetailDialog.vue";
import CreateCompetencyQuestionDialog from "@/ontology/components/ontology-console/competency-questions/CreateCompetencyQuestionDialog.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";
import {
  useOntologyConfirm,
  useOntologyWorkspace,
} from "@/ontology/components/ontology-console/use-ontology-workspace";

defineOptions({ name: "OntologyCompetencyQuestionsPage" });
const { application } = useOntologyWorkspace();
const confirm = useOntologyConfirm();

const questions = ref<CompetencyQuestion[]>([]);
const context = ref<CompetencyContext | null>(null);
const loading = ref(false);
const error = ref("");
const search = ref("");
const runningId = ref("");
const runAllBusy = ref(false);
const runAllProgress = ref(0);
const createDialog = ref<InstanceType<typeof CreateCompetencyQuestionDialog> | null>(null);
const detailQuestion = ref<CompetencyQuestion | null>(null);

function isLegacy(question: CompetencyQuestion): boolean {
  return (question.mode ?? "SPARQL") === "SPARQL";
}

function isStale(question: CompetencyQuestion): boolean {
  const run = question.latestRun;
  if (!run || !context.value || isLegacy(question)) return false;
  return (
    run.fingerprint !== context.value.fingerprint ||
    (run.questionVersion ?? null) !== question.version
  );
}

const structuredQuestions = computed(() => questions.value.filter((q) => !isLegacy(q)));

const filteredQuestions = computed(() => {
  const keyword = search.value.trim().toLowerCase();
  if (!keyword) return questions.value;
  return questions.value.filter((question) =>
    `${question.name}${question.description ?? ""}`.toLowerCase().includes(keyword)
  );
});

const statCards = computed<{ accent: StatCardAccent; label: string; value: number }[]>(() => {
  const structured = structuredQuestions.value;
  const count = (predicate: (q: CompetencyQuestion) => boolean) =>
    structured.filter(predicate).length;
  return [
    { accent: "purple", label: "总数", value: structured.length },
    { accent: "green", label: "通过", value: count((q) => q.latestRun?.status === "passed") },
    {
      accent: "pink",
      label: "未通过",
      value: count((q) => q.latestRun?.status === "failed" || Boolean(q.latestRun?.error)),
    },
    { accent: "orange", label: "受阻", value: count((q) => q.latestRun?.status === "blocked") },
    { accent: "blue", label: "过期", value: count((q) => isStale(q)) },
  ];
});

const exportBlockedReason = computed(() => {
  const requiredNotPassed = structuredQuestions.value.filter(
    (q) => q.required && (q.latestRun?.status !== "passed" || isStale(q))
  );
  if (!requiredNotPassed.length) return "";
  return `导出被禁用：${requiredNotPassed.length} 个必测问题未通过 / 未运行 / 已过期（${requiredNotPassed
    .map((q) => q.name)
    .join("、")}）。`;
});
const exportDisabled = computed(() => Boolean(exportBlockedReason.value) || loading.value);

function assertionSummary(question: CompetencyQuestion): string {
  if (isLegacy(question)) return "自由 SPARQL";
  const kindLabels: Record<string, string> = { list: "清单", filter: "过滤", relationship: "关系" };
  const parts = [kindLabels[question.kind ?? ""] ?? question.kind ?? "-"];
  if (question.kind !== "list") parts.push(question.operator ?? "");
  const assertionLabels: Record<string, string> = {
    nonempty: "非空",
    empty: "为空",
    count: `计数=${question.expectedCount ?? 0}`,
    exact: "精确匹配",
  };
  parts.push(assertionLabels[question.assertion ?? "nonempty"] ?? "-");
  return parts.filter(Boolean).join(" · ");
}

function statusLabel(question: CompetencyQuestion): string {
  const run = question.latestRun;
  if (!run) return "未运行";
  if (run.status === "passed") return "通过";
  if (run.status === "failed") return "未通过";
  if (run.status === "blocked") return "受阻";
  if (run.status === "error" || run.error) return "错误";
  return `${run.rowCount ?? 0} 行`;
}

function statusVariant(
  question: CompetencyQuestion
): "default" | "destructive" | "secondary" | "outline" {
  const status = question.latestRun?.status;
  if (status === "passed") return "default";
  if (status === "failed" || status === "error" || question.latestRun?.error) return "destructive";
  if (status === "blocked") return "outline";
  return "secondary";
}

function formatTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "-" : date.toLocaleString();
}

async function refresh(): Promise<void> {
  if (!application.value) return;
  loading.value = true;
  error.value = "";
  try {
    const [rows, ctx] = await Promise.all([
      listCompetencyQuestions(application.value),
      competencyContext(application.value),
    ]);
    questions.value = rows;
    context.value = ctx;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause);
  } finally {
    loading.value = false;
  }
}

function openCreate(): void {
  void createDialog.value?.openCreateDialog(application.value);
}

function openEdit(question: CompetencyQuestion): void {
  void createDialog.value?.openEditDialog(application.value, question);
}

function openDetail(question: CompetencyQuestion): void {
  detailQuestion.value = question;
}

async function onSaved(runToo: boolean): Promise<void> {
  await refresh();
  if (!runToo) return;
  // 保存并验证的运行已在弹窗内完成，仅提示
  toast.success("验证结果已更新，可在详情中查看证据链");
}

async function runQuestion(question: CompetencyQuestion): Promise<CompetencyRun | null> {
  runningId.value = question.id;
  try {
    const run = await runCompetencyQuestion(application.value, question.id);
    if (run.status === "passed") toast.success(`「${question.name}」验证通过`);
    else if (run.status === "failed") toast.error(`「${question.name}」验证未通过`);
    else if (run.error) toast.error(`运行失败：${run.error}`);
    await refresh();
    return run;
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : String(cause));
    return null;
  } finally {
    runningId.value = "";
  }
}

async function runAll(): Promise<void> {
  if (runAllBusy.value) return;
  runAllBusy.value = true;
  runAllProgress.value = 0;
  try {
    for (const question of structuredQuestions.value) {
      await runCompetencyQuestion(application.value, question.id);
      runAllProgress.value += 1;
    }
    toast.success(`已串行运行 ${runAllProgress.value} 个结构化问题`);
    await refresh();
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : String(cause));
    await refresh();
  } finally {
    runAllBusy.value = false;
  }
}

function exportReport(): void {
  const report = {
    application: application.value,
    generatedAt: new Date().toISOString(),
    contextFingerprint: context.value?.fingerprint ?? null,
    summary: Object.fromEntries(statCards.value.map((card) => [card.label, card.value])),
    questions: structuredQuestions.value.map((question) => ({
      name: question.name,
      kind: question.kind,
      classUri: question.classUri,
      propertyUri: question.propertyUri,
      operator: question.operator,
      value: question.value,
      assertion: question.assertion,
      expectedCount: question.expectedCount,
      expected: question.expected,
      purpose: question.purpose,
      required: question.required,
      version: question.version,
      latestRun: question.latestRun,
      stale: isStale(question),
    })),
  };
  const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `competency-questions-${new Date().toISOString().slice(0, 10)}.json`;
  anchor.click();
  URL.revokeObjectURL(url);
}

async function removeQuestion(question: CompetencyQuestion): Promise<void> {
  if (!(await confirm("确认删除", `删除能力问题「${question.name}」？该操作不可恢复。`))) return;
  try {
    await deleteCompetencyQuestion(application.value, question.id);
    toast.success("已删除能力问题");
    await refresh();
  } catch (cause) {
    toast.error(cause instanceof Error ? cause.message : String(cause));
  }
}

watch(
  application,
  () => {
    questions.value = [];
    context.value = null;
    detailQuestion.value = null;
    void refresh();
  },
  { immediate: true }
);
</script>
