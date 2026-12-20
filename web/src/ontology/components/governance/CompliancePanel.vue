<script setup lang="ts">
/**
 * 质量合规工作台（T21）：RDF/OWL 结构校验（无副作用）、SHACL 语义校验
 * （落校验历史）、整体质量报告（工作区×共享形状）、校验历史列表/详情、
 * RDFS/OWL RL 推理（可物化写推断图）。内容留空 = 服务端取工作区主图。
 */

import { Play } from "@lucide/vue";
import { onMounted, ref } from "vue";

import { Badge, Button, Checkbox, Input, Select, Textarea } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  getWorkspaceQualityReport,
  getWorkspaceShaclHistory,
  type InferenceReport,
  listWorkspaceShaclHistory,
  type RdfValidationReport,
  runWorkspaceInference,
  type ShaclHistoryItem,
  type ShaclReport,
  validateWorkspaceRdf,
  validateWorkspaceShacl,
} from "@/ontology/api/governance/workspaceCompliance";

const formatOptions = [
  { value: "TURTLE", label: "Turtle" },
  { value: "RDFXML", label: "RDF/XML" },
  { value: "JSONLD", label: "JSON-LD" },
  { value: "NTRIPLES", label: "N-Triples" },
];

// ========== RDF 结构校验 ==========
const rdfContent = ref("");
const rdfFormat = ref("TURTLE");
const requireOntology = ref(false);
const rdfRunning = ref(false);
const rdfReport = ref<RdfValidationReport | null>(null);

async function runRdfValidate() {
  rdfRunning.value = true;
  try {
    const body = await validateWorkspaceRdf({
      content: rdfContent.value.trim() || undefined,
      format: rdfFormat.value,
      requireOntologyDeclaration: requireOntology.value,
    });
    rdfReport.value = body.validation;
  } catch (error) {
    notifyError(getErrorMessage(error, "RDF 校验失败"));
  } finally {
    rdfRunning.value = false;
  }
}

// ========== SHACL 语义校验 ==========
const shaclContent = ref("");
const shaclShapeContent = ref("");
const shaclRunning = ref(false);
const shaclReport = ref<ShaclReport | null>(null);

async function runShaclValidate() {
  shaclRunning.value = true;
  try {
    shaclReport.value = await validateWorkspaceShacl({
      content: shaclContent.value.trim() || undefined,
      shapeContent: shaclShapeContent.value.trim() || undefined,
    });
    notifySuccess("校验完成，历史已留存");
    await loadHistory();
  } catch (error) {
    notifyError(getErrorMessage(error, "SHACL 校验失败"));
  } finally {
    shaclRunning.value = false;
  }
}

// ========== 整体质量报告 ==========
const qualityRunning = ref(false);
const qualityReport = ref<ShaclReport | null>(null);

async function runQualityReport() {
  qualityRunning.value = true;
  try {
    qualityReport.value = await getWorkspaceQualityReport();
  } catch (error) {
    notifyError(getErrorMessage(error, "质量报告生成失败"));
  } finally {
    qualityRunning.value = false;
  }
}

// ========== 校验历史 ==========
const history = ref<ShaclHistoryItem[]>([]);
const historyLoading = ref(false);
const historyDetail = ref<ShaclReport | null>(null);
const historyDetailLoading = ref(false);

async function loadHistory() {
  historyLoading.value = true;
  try {
    history.value = await listWorkspaceShaclHistory(20);
  } catch (error) {
    notifyError(getErrorMessage(error, "校验历史加载失败"));
  } finally {
    historyLoading.value = false;
  }
}

async function openHistory(item: ShaclHistoryItem) {
  historyDetailLoading.value = true;
  try {
    historyDetail.value = await getWorkspaceShaclHistory(item.historyId);
  } catch (error) {
    notifyError(getErrorMessage(error, "校验详情加载失败"));
  } finally {
    historyDetailLoading.value = false;
  }
}

// ========== 推理 ==========
const inferenceLevel = ref("RDFS");
const materialize = ref(false);
const maxMaterialized = ref("");
const inferenceRunning = ref(false);
const inferenceReport = ref<InferenceReport | null>(null);

const levelOptions = [
  { value: "RDFS", label: "RDFS" },
  { value: "OWL_RL", label: "OWL RL" },
];

async function runInference() {
  inferenceRunning.value = true;
  try {
    const max = Number.parseInt(maxMaterialized.value, 10);
    inferenceReport.value = await runWorkspaceInference({
      inferenceLevel: inferenceLevel.value,
      materialize: materialize.value,
      maxMaterializedTriples: materialize.value && Number.isFinite(max) ? max : undefined,
    });
  } catch (error) {
    notifyError(getErrorMessage(error, "推理执行失败"));
  } finally {
    inferenceRunning.value = false;
  }
}

onMounted(loadHistory);
</script>

<template>
  <div class="flex flex-col gap-4" data-testid="compliance-panel">
    <!-- RDF/OWL 结构校验 -->
    <section class="rounded-lg border p-4" data-testid="rdf-section">
      <h3 class="text-sm font-medium">RDF/OWL 结构校验</h3>
      <p class="mt-1 text-xs text-muted-foreground">
        解析与结构检查（本体声明、类/属性词汇、资源宾语约束）；内容留空则校验工作区主图。
      </p>
      <div class="mt-3 flex flex-wrap items-center gap-3">
        <div class="w-44">
          <Select
            v-model="rdfFormat"
            :options="formatOptions"
            data-testid="rdf-format"
          />
        </div>
        <label class="flex items-center gap-2 text-sm">
          <Checkbox v-model="requireOntology" data-testid="rdf-require-ontology" />
          必须声明 owl:Ontology
        </label>
        <Button size="sm" :disabled="rdfRunning" data-testid="rdf-validate-button" @click="runRdfValidate">
          {{ rdfRunning ? "校验中..." : "校验" }}
        </Button>
      </div>
      <Textarea
        v-model="rdfContent"
        class="mt-3 font-mono text-xs"
        :rows="4"
        placeholder="留空使用工作区主图；或粘贴 Turtle/RDF-XML 等文本"
        data-testid="rdf-content"
      />
      <div v-if="rdfReport" class="mt-3 space-y-2" data-testid="rdf-report">
        <p class="flex items-center gap-2 text-sm">
          <Badge :variant="rdfReport.valid ? 'default' : 'destructive'">
            {{ rdfReport.valid ? "结构合法" : "结构非法" }}
          </Badge>
          {{ rdfReport.tripleCount }} 三元组 · 类 {{ rdfReport.counts.classes }} ·
          对象属性 {{ rdfReport.counts.objectProperties }} · 数据属性
          {{ rdfReport.counts.datatypeProperties }} · 实例 {{ rdfReport.counts.individuals }}
        </p>
        <ul v-if="rdfReport.errors.length" class="space-y-1">
          <li v-for="issue in rdfReport.errors" :key="issue.code + issue.message" class="text-sm text-destructive">
            {{ issue.code }}：{{ issue.message }}
          </li>
        </ul>
        <ul v-if="rdfReport.warnings.length" class="space-y-1">
          <li v-for="issue in rdfReport.warnings" :key="issue.code + issue.message" class="text-sm text-amber-600">
            {{ issue.code }}：{{ issue.message }}
          </li>
        </ul>
      </div>
    </section>

    <!-- SHACL 语义校验 -->
    <section class="rounded-lg border p-4" data-testid="shacl-section">
      <h3 class="text-sm font-medium">SHACL 语义校验</h3>
      <p class="mt-1 text-xs text-muted-foreground">
        形状留空则使用平台共享形状图；数据留空则校验工作区主图。结果写入校验历史。
      </p>
      <div class="mt-3">
        <Button size="sm" :disabled="shaclRunning" data-testid="shacl-validate-button" @click="runShaclValidate">
          {{ shaclRunning ? "校验中..." : "校验并留存历史" }}
        </Button>
      </div>
      <div class="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
        <Textarea
          v-model="shaclContent"
          class="font-mono text-xs"
          :rows="4"
          placeholder="数据（留空使用工作区主图）"
          data-testid="shacl-content"
        />
        <Textarea
          v-model="shaclShapeContent"
          class="font-mono text-xs"
          :rows="4"
          placeholder="SHACL 形状（留空使用共享形状图）"
          data-testid="shacl-shape-content"
        />
      </div>
      <div v-if="shaclReport" class="mt-3 space-y-2" data-testid="shacl-report">
        <p class="flex items-center gap-2 text-sm">
          <Badge :variant="shaclReport.conforms ? 'default' : 'destructive'">
            {{ shaclReport.conforms ? "通过" : "未通过" }}
          </Badge>
          违规 {{ shaclReport.violations }} · 警告 {{ shaclReport.warnings }} · 检查
          {{ shaclReport.checkedTriples }} 三元组 × {{ shaclReport.shapeCount }} 形状行
        </p>
        <ul v-if="shaclReport.results.length" class="space-y-1">
          <li v-for="(entry, index) in shaclReport.results" :key="index" class="text-sm">
            <Badge :variant="entry.severity === 'Violation' ? 'destructive' : 'secondary'">
              {{ entry.severity }}
            </Badge>
            {{ entry.focusNode ?? "-" }}
            <span v-if="entry.path" class="text-muted-foreground">{{ entry.path }}</span>
            <span v-if="entry.message" class="text-muted-foreground">：{{ entry.message }}</span>
          </li>
        </ul>
      </div>
    </section>

    <!-- 整体质量报告 -->
    <section class="rounded-lg border p-4" data-testid="quality-section">
      <h3 class="text-sm font-medium">整体质量报告</h3>
      <p class="mt-1 text-xs text-muted-foreground">工作区主图 × 平台共享形状，不写入校验历史。</p>
      <div class="mt-3">
        <Button size="sm" :disabled="qualityRunning" data-testid="quality-report-button" @click="runQualityReport">
          {{ qualityRunning ? "生成中..." : "生成报告" }}
        </Button>
      </div>
      <div v-if="qualityReport" class="mt-3 space-y-2" data-testid="quality-report">
        <p class="flex items-center gap-2 text-sm">
          <Badge :variant="qualityReport.conforms ? 'default' : 'destructive'">
            {{ qualityReport.conforms ? "通过" : "未通过" }}
          </Badge>
          违规 {{ qualityReport.violations }} · 警告 {{ qualityReport.warnings }}
        </p>
        <ul v-if="qualityReport.results.length" class="space-y-1">
          <li v-for="(entry, index) in qualityReport.results" :key="index" class="text-sm">
            <Badge :variant="entry.severity === 'Violation' ? 'destructive' : 'secondary'">
              {{ entry.severity }}
            </Badge>
            {{ entry.focusNode ?? "-" }}
            <span v-if="entry.path" class="text-muted-foreground">{{ entry.path }}</span>
          </li>
        </ul>
      </div>
    </section>

    <!-- 校验历史 -->
    <section class="rounded-lg border p-4" data-testid="history-section">
      <h3 class="text-sm font-medium">校验历史</h3>
      <p v-if="historyLoading" class="mt-2 text-sm text-muted-foreground">加载中...</p>
      <p v-else-if="!history.length" class="mt-2 text-sm text-muted-foreground">暂无校验记录</p>
      <ul v-else class="mt-3 space-y-1" data-testid="history-list">
        <li v-for="item in history" :key="item.historyId">
          <button
            type="button"
            class="flex w-full items-center gap-3 rounded-md px-2 py-1.5 text-left text-sm transition-colors hover:bg-accent/50"
            :data-testid="`history-item-${item.historyId}`"
            @click="openHistory(item)"
          >
            <Badge :variant="item.conforms ? 'default' : 'destructive'">
              {{ item.conforms ? "通过" : "未通过" }}
            </Badge>
            <span class="text-muted-foreground">{{ item.generatedAt }}</span>
            <span v-if="!item.conforms">违规 {{ item.violations }} / 警告 {{ item.warnings }}</span>
            <span class="text-xs text-muted-foreground">{{ item.shapeSource }} × {{ item.dataSource }}</span>
          </button>
        </li>
      </ul>
      <div v-if="historyDetailLoading" class="mt-2 text-sm text-muted-foreground">加载详情...</div>
      <div v-else-if="historyDetail" class="mt-3 rounded-md bg-muted/50 p-3" data-testid="history-detail">
        <p class="text-xs text-muted-foreground">
          历史详情 {{ historyDetail.historyId }} · 违规 {{ historyDetail.violations }} · 警告
          {{ historyDetail.warnings }}
        </p>
        <ul v-if="historyDetail.results.length" class="mt-2 space-y-1">
          <li v-for="(entry, index) in historyDetail.results" :key="index" class="text-sm">
            <Badge :variant="entry.severity === 'Violation' ? 'destructive' : 'secondary'">
              {{ entry.severity }}
            </Badge>
            {{ entry.focusNode ?? "-" }}
            <span v-if="entry.message" class="text-muted-foreground">：{{ entry.message }}</span>
          </li>
        </ul>
        <p v-else class="mt-2 text-sm text-muted-foreground">无违规明细</p>
      </div>
    </section>

    <!-- RDFS/OWL RL 推理 -->
    <section class="rounded-lg border p-4" data-testid="inference-section">
      <h3 class="text-sm font-medium">语义推理（RDFS / OWL RL）</h3>
      <p class="mt-1 text-xs text-muted-foreground">
        对工作区主图+本体图做闭包展开；物化写回「-inferred」推断图供查询面区分断言/推导。
      </p>
      <div class="mt-3 flex flex-wrap items-center gap-3">
        <div class="w-44">
          <Select v-model="inferenceLevel" :options="levelOptions" data-testid="inference-level" />
        </div>
        <label class="flex items-center gap-2 text-sm">
          <Checkbox v-model="materialize" data-testid="inference-materialize" />
          物化写回推断图
        </label>
        <div v-if="materialize" class="w-40">
          <Input
            v-model="maxMaterialized"
            placeholder="物化上限（默认 5000）"
            data-testid="inference-max-triples"
          />
        </div>
        <Button size="sm" :disabled="inferenceRunning" data-testid="inference-run-button" @click="runInference">
          <Play class="mr-1 h-4 w-4" /> {{ inferenceRunning ? "推理中..." : "运行推理" }}
        </Button>
      </div>
      <div v-if="inferenceReport" class="mt-3 space-y-2" data-testid="inference-report">
        <p class="text-sm">
          <Badge variant="secondary">{{ inferenceReport.inferenceLevel }}</Badge>
          基础 {{ inferenceReport.baseTripleCount }} → 推断新增
          {{ inferenceReport.inferredTripleCount }} 条
          <Badge v-if="inferenceReport.materialized" variant="outline" class="ml-1">已物化</Badge>
        </p>
        <div v-if="!inferenceReport.consistency.consistent" class="space-y-1" data-testid="inference-errors">
          <p class="text-sm text-destructive">一致性检查未通过：</p>
          <p v-for="message in inferenceReport.consistency.errors" :key="message" class="text-sm text-destructive">
            {{ message }}
          </p>
        </div>
        <div v-if="inferenceReport.sampleInferredTriples.length">
          <p class="text-xs text-muted-foreground">推断样例（前 {{ inferenceReport.sampleInferredTriples.length }} 条）</p>
          <ul class="mt-1 space-y-1 font-mono text-xs" data-testid="inference-samples">
            <li v-for="(triple, index) in inferenceReport.sampleInferredTriples" :key="index">
              {{ triple.subject }} {{ triple.predicate }} {{ triple.object }}
            </li>
          </ul>
        </div>
      </div>
    </section>
  </div>
</template>
