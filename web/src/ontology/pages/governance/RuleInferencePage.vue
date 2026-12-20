<script setup lang="ts">
/**
 * 规则推理页（C13 add-ontology-rule-inference + T15 语义查询 + T16 存储规则
 * + T21 质量合规）：六工作台 Tab——读时推理（四条闭包规则，查询时计算）、
 * 语义查询、关系路径、证据链、存储规则（T16 工作区推理规则 CRUD +
 * 试运行/执行，SPARQL 可执行、JENARULE/SWRL 定义态）、质量合规（T21
 * RDF/SHACL 校验 + 质量报告 + 校验历史 + RDFS/OWL RL 推理）。
 */

import { Lightbulb, Play } from "@lucide/vue";
import { computed, onMounted, ref } from "vue";

import {
  Badge,
  Button,
  Input,
  Select,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components";
import { getErrorMessage, notifyError } from "@/framework/utils/feedback";
import {
  applyRule,
  type LineageClosureResult,
  listRules,
  type RuleApplyResponse,
  type RuleDefinition,
  type TagInheritanceResult,
  type TagSubtreeResult,
  type TermClosureResult,
} from "@/ontology/api/governance/rules";
import CompliancePanel from "@/ontology/components/governance/CompliancePanel.vue";
import EntityExplainPanel from "@/ontology/components/governance/EntityExplainPanel.vue";
import RelationshipPathPanel from "@/ontology/components/governance/RelationshipPathPanel.vue";
import SemanticQueryPanel from "@/ontology/components/governance/SemanticQueryPanel.vue";
import StorageRulesPanel from "@/ontology/components/governance/StorageRulesPanel.vue";
import { ENTITY_DETAIL_REGISTRY } from "@/ontology/config/entityDetailRegistry";

const rules = ref<RuleDefinition[]>([]);
const loading = ref(false);
const running = ref(false);
const selectedCode = ref("tag-subtree-expansion");
const formError = ref("");
const response = ref<RuleApplyResponse | null>(null);

// ========== 表单状态（四套固定表单，按选中规则切换） ==========
const tagFqn = ref("");
const entityType = ref("table");
const entityFqn = ref("");
const termFqn = ref("");
const termDirection = ref("both");
const lineageCollection = ref("tables");
const lineageRef = ref("");
const lineageDirection = ref("both");
const lineageDepth = ref("3");

const entityTypeOptions = Object.entries(ENTITY_DETAIL_REGISTRY).map(([type, config]) => ({
  value: type,
  label: config.label,
}));

const directionOptions = [
  { value: "both", label: "双向" },
  { value: "ancestors", label: "上位（祖先）" },
  { value: "descendants", label: "下位（后代）" },
];

const lineageDirectionOptions = [
  { value: "both", label: "双向" },
  { value: "upstream", label: "上游" },
  { value: "downstream", label: "下游" },
];

const lineageCollectionOptions = [
  { value: "tables", label: "表（tables）" },
  { value: "topics", label: "主题（topics）" },
  { value: "dashboards", label: "看板（dashboards）" },
  { value: "pipelines", label: "采集任务（pipelines）" },
  { value: "containers", label: "容器（containers）" },
  { value: "charts", label: "图表（charts）" },
];

const selectedRule = computed(
  () => rules.value.find((rule) => rule.code === selectedCode.value) ?? null
);

async function load() {
  loading.value = true;
  try {
    rules.value = await listRules();
  } catch (error) {
    notifyError(getErrorMessage(error, "规则清单加载失败"));
  } finally {
    loading.value = false;
  }
}

onMounted(load);

/** 按规则收集输入（缺项置 formError，不发起请求） */
function buildInput(): Record<string, unknown> | null {
  formError.value = "";
  response.value = null;
  if (selectedCode.value === "tag-subtree-expansion") {
    if (!tagFqn.value.trim()) return missing("标签路径");
    return { tagFqn: tagFqn.value.trim() };
  }
  if (selectedCode.value === "tag-inheritance") {
    if (!entityFqn.value.trim()) return missing("实体路径");
    return { entityType: entityType.value, fqn: entityFqn.value.trim() };
  }
  if (selectedCode.value === "term-hierarchy-closure") {
    if (!termFqn.value.trim()) return missing("术语路径");
    return { termFqn: termFqn.value.trim(), direction: termDirection.value };
  }
  if (!lineageRef.value.trim()) return missing("实体引用路径");
  const depth = Number.parseInt(lineageDepth.value, 10);
  return {
    collection: lineageCollection.value,
    ref: lineageRef.value.trim(),
    direction: lineageDirection.value,
    depth: Number.isFinite(depth) && depth > 0 ? depth : 3,
  };
}

function missing(label: string): null {
  formError.value = `请填写${label}`;
  return null;
}

async function run() {
  const input = buildInput();
  if (input === null) return;
  running.value = true;
  try {
    response.value = await applyRule(selectedCode.value, input);
  } catch (error) {
    notifyError(getErrorMessage(error, "规则执行失败"));
  } finally {
    running.value = false;
  }
}

// ========== 结果分形渲染 ==========
const subtreeResult = computed(() =>
  selectedCode.value === "tag-subtree-expansion"
    ? (response.value?.result as TagSubtreeResult | undefined)
    : undefined
);
const inheritanceResult = computed(() =>
  selectedCode.value === "tag-inheritance"
    ? (response.value?.result as TagInheritanceResult | undefined)
    : undefined
);
const termResult = computed(() =>
  selectedCode.value === "term-hierarchy-closure"
    ? (response.value?.result as TermClosureResult | undefined)
    : undefined
);
const lineageResult = computed(() =>
  selectedCode.value === "lineage-impact-closure"
    ? (response.value?.result as LineageClosureResult | undefined)
    : undefined
);
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-4 p-4">
    <div>
      <h2 class="flex items-center gap-2 text-xl font-semibold" data-testid="page-title">
        <Lightbulb class="h-5 w-5" /> 推理与合规
      </h2>
      <p class="mt-1 text-sm text-muted-foreground">
        读时推理与工作区推理：闭包规则推理 / 文本语义检索 / 实体关系路径 / 证据链解释 / 存储规则试运行与执行 / 质量合规校验与语义推理。
      </p>
    </div>

    <Tabs default-value="inference" class="flex min-h-0 flex-1 flex-col">
      <TabsList class="shrink-0" data-testid="inference-tabs">
        <TabsTrigger value="inference">读时推理</TabsTrigger>
        <TabsTrigger value="semantic" data-testid="tab-semantic">语义查询</TabsTrigger>
        <TabsTrigger value="relationship" data-testid="tab-relationship">关系路径</TabsTrigger>
        <TabsTrigger value="explain" data-testid="tab-explain">证据链</TabsTrigger>
        <TabsTrigger value="storage" data-testid="tab-storage">存储规则</TabsTrigger>
        <TabsTrigger value="compliance" data-testid="tab-compliance">质量合规</TabsTrigger>
      </TabsList>

      <!-- 读时推理：四条闭包规则工作台（C13 保形） -->
      <TabsContent value="inference" class="mt-4 min-h-0 flex-1">
    <div class="flex h-full min-h-0 gap-4">
      <!-- 左：规则卡片 -->
      <div class="w-72 shrink-0 space-y-2 overflow-y-auto" data-testid="rule-list">
        <p v-if="loading" class="text-sm text-muted-foreground">加载规则中...</p>
        <button
          v-for="rule in rules"
          :key="rule.code"
          type="button"
          class="w-full rounded-lg border p-3 text-left transition-colors"
          :class="selectedCode === rule.code ? 'border-primary bg-accent' : 'hover:bg-accent/50'"
          :data-testid="`rule-card-${rule.code}`"
          @click="selectedCode = rule.code; response = null; formError = ''"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="text-sm font-medium">{{ rule.name }}</span>
            <Badge :variant="rule.enabled ? 'default' : 'secondary'">
              {{ rule.enabled ? "启用" : "停用" }}
            </Badge>
          </div>
          <p class="mt-1 text-xs text-muted-foreground">{{ rule.category }}</p>
          <p class="mt-1 text-xs text-muted-foreground">{{ rule.description }}</p>
        </button>
      </div>

      <!-- 右：表单 + 结果 -->
      <div class="flex min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-1 pb-4">
        <div class="rounded-lg border p-4" data-testid="rule-form">
          <p v-if="selectedRule" class="mb-3 text-xs text-muted-foreground">
            输入形态：{{ selectedRule.inputHint }}
          </p>

          <div v-if="selectedCode === 'tag-subtree-expansion'" class="flex flex-wrap items-center gap-3">
            <div class="w-72">
              <Input
                :model-value="tagFqn"
                placeholder="标签路径（如 DataSensitivity.High）"
                data-testid="rule-input-tag-fqn"
                @update:model-value="(value) => (tagFqn = String(value))"
              />
            </div>
          </div>

          <div v-else-if="selectedCode === 'tag-inheritance'" class="flex flex-wrap items-center gap-3">
            <div class="w-48">
              <Select
                :options="entityTypeOptions"
                :model-value="entityType"
                data-testid="rule-input-entity-type"
                @update:model-value="(value) => (entityType = String(value))"
              />
            </div>
            <div class="w-96">
              <Input
                :model-value="entityFqn"
                placeholder="实体路径（如 hr_pg.hr_db.hr.salary）"
                data-testid="rule-input-entity-fqn"
                @update:model-value="(value) => (entityFqn = String(value))"
              />
            </div>
          </div>

          <div v-else-if="selectedCode === 'term-hierarchy-closure'" class="flex flex-wrap items-center gap-3">
            <div class="w-96">
              <Input
                :model-value="termFqn"
                placeholder="术语路径（如 HR业务术语.薪酬）"
                data-testid="rule-input-term-fqn"
                @update:model-value="(value) => (termFqn = String(value))"
              />
            </div>
            <div class="w-44">
              <Select
                :options="directionOptions"
                :model-value="termDirection"
                data-testid="rule-input-term-direction"
                @update:model-value="(value) => (termDirection = String(value))"
              />
            </div>
          </div>

          <div v-else class="flex flex-wrap items-center gap-3">
            <div class="w-52">
              <Select
                :options="lineageCollectionOptions"
                :model-value="lineageCollection"
                data-testid="rule-input-lineage-collection"
                @update:model-value="(value) => (lineageCollection = String(value))"
              />
            </div>
            <div class="w-72">
              <Input
                :model-value="lineageRef"
                placeholder="实体路径"
                data-testid="rule-input-lineage-ref"
                @update:model-value="(value) => (lineageRef = String(value))"
              />
            </div>
            <div class="w-32">
              <Select
                :options="lineageDirectionOptions"
                :model-value="lineageDirection"
                data-testid="rule-input-lineage-direction"
                @update:model-value="(value) => (lineageDirection = String(value))"
              />
            </div>
            <div class="w-24">
              <Input
                :model-value="lineageDepth"
                placeholder="深度"
                data-testid="rule-input-lineage-depth"
                @update:model-value="(value) => (lineageDepth = String(value))"
              />
            </div>
          </div>

          <div class="mt-4 flex items-center gap-3">
            <Button
              size="sm"
              :disabled="running || selectedRule?.enabled === false"
              data-testid="rule-run-button"
              @click="run"
            >
              <Play class="mr-1 h-4 w-4" /> {{ running ? "推理中..." : "运行推理" }}
            </Button>
            <p v-if="formError" class="text-sm text-destructive" data-testid="rule-form-error">
              {{ formError }}
            </p>
          </div>
        </div>

        <!-- 结果面板 -->
        <div
          v-if="response"
          class="rounded-lg border p-4"
          data-testid="rule-result"
        >
          <!-- 标签子树 -->
          <template v-if="subtreeResult">
            <p class="text-sm font-medium">
              {{ subtreeResult.rootTagFqn }} 子树共 {{ subtreeResult.total }} 个标签
            </p>
            <ul class="mt-2 space-y-1" data-testid="rule-result-subtree">
              <li
                v-for="tag in subtreeResult.tags"
                :key="tag.tagFqn"
                class="flex items-center gap-2 text-sm"
                :style="{ paddingLeft: `${tag.level * 16}px` }"
              >
                <Badge variant="outline">L{{ tag.level }}</Badge>
                {{ tag.tagFqn }}
                <span class="text-xs text-muted-foreground">{{ tag.displayName }}</span>
              </li>
            </ul>
          </template>

          <!-- 标签继承 -->
          <template v-else-if="inheritanceResult">
            <p class="text-sm font-medium">{{ inheritanceResult.entityFqn }} 有效标签</p>
            <div class="mt-2 space-y-3">
              <div data-testid="rule-result-direct">
                <p class="text-xs text-muted-foreground">直挂标签（{{ inheritanceResult.direct.length }}）</p>
                <div class="mt-1 flex flex-wrap gap-1">
                  <Badge v-for="tag in inheritanceResult.direct" :key="tag.tagFqn" variant="outline">
                    {{ tag.tagFqn }}
                  </Badge>
                  <p v-if="!inheritanceResult.direct.length" class="text-xs text-muted-foreground">无</p>
                </div>
              </div>
              <div data-testid="rule-result-inferred">
                <p class="text-xs text-muted-foreground">继承标签（{{ inheritanceResult.inferred.length }}）</p>
                <div class="mt-1 flex flex-wrap gap-1">
                  <Badge v-for="tag in inheritanceResult.inferred" :key="tag.tagFqn" variant="secondary">
                    {{ tag.tagFqn }}
                    <span class="ml-1 text-[10px] text-muted-foreground">{{ tag.via }}</span>
                  </Badge>
                  <p v-if="!inheritanceResult.inferred.length" class="text-xs text-muted-foreground">无</p>
                </div>
              </div>
              <div v-if="inheritanceResult.skipped.length" data-testid="rule-result-skipped">
                <p class="text-xs text-muted-foreground">
                  跳过（缺失/已删祖先）：{{ inheritanceResult.skipped.join("、") }}
                </p>
              </div>
            </div>
          </template>

          <!-- 术语闭包 -->
          <template v-else-if="termResult">
            <p class="text-sm font-medium">
              {{ termResult.termFqn }} 闭包
              <Badge v-if="termResult.truncated" variant="destructive" class="ml-2">深度截断</Badge>
            </p>
            <div class="mt-2 grid grid-cols-2 gap-4">
              <div data-testid="rule-result-ancestors">
                <p class="text-xs text-muted-foreground">上位（{{ termResult.ancestors.length }}）</p>
                <ul class="mt-1 space-y-1">
                  <li v-for="term in termResult.ancestors" :key="term.termFqn" class="text-sm">
                    {{ term.termFqn }}
                    <Badge variant="outline" class="ml-1">{{ term.via }}</Badge>
                  </li>
                </ul>
              </div>
              <div data-testid="rule-result-descendants">
                <p class="text-xs text-muted-foreground">下位（{{ termResult.descendants.length }}）</p>
                <ul class="mt-1 space-y-1">
                  <li v-for="term in termResult.descendants" :key="term.termFqn" class="text-sm">
                    {{ term.termFqn }}
                    <Badge variant="outline" class="ml-1">{{ term.via }}</Badge>
                  </li>
                </ul>
              </div>
            </div>
          </template>

          <!-- 血缘闭包 -->
          <template v-else-if="lineageResult">
            <p class="text-sm font-medium">
              {{ lineageResult.entityFqn }} 影响闭包（{{ lineageResult.nodes.length }} 节点 /
              {{ lineageResult.edgeCount }} 边）
              <Badge v-if="lineageResult.truncated" variant="destructive" class="ml-2">截断</Badge>
            </p>
            <ul class="mt-2 space-y-1" data-testid="rule-result-lineage">
              <li v-for="node in lineageResult.nodes" :key="`${node.entityType}/${node.fqn}`" class="text-sm">
                <Badge variant="outline">深度 {{ node.depth }}</Badge>
                {{ node.fqn }}
                <span class="text-xs text-muted-foreground">{{ node.entityType }}</span>
              </li>
            </ul>
          </template>
        </div>
      </div>
    </div>
      </TabsContent>

      <!-- 工作区语义查询三面板（T15：Fuseki 工作区图，全部只读） -->
      <TabsContent value="semantic" class="mt-4 min-h-0 flex-1 overflow-y-auto">
        <SemanticQueryPanel />
      </TabsContent>

      <TabsContent value="relationship" class="mt-4 min-h-0 flex-1 overflow-y-auto">
        <RelationshipPathPanel />
      </TabsContent>

      <TabsContent value="explain" class="mt-4 min-h-0 flex-1 overflow-y-auto">
        <EntityExplainPanel />
      </TabsContent>

      <!-- 存储规则工作台（T16：CRUD + dry-run/execute，执行写工作区图） -->
      <TabsContent value="storage" class="mt-4 min-h-0 flex-1 overflow-y-auto">
        <StorageRulesPanel />
      </TabsContent>

      <!-- 质量合规工作台（T21：RDF/SHACL 校验 + 质量报告 + 历史 + 推理） -->
      <TabsContent value="compliance" class="mt-4 min-h-0 flex-1 overflow-y-auto">
        <CompliancePanel />
      </TabsContent>
    </Tabs>
  </div>
</template>
