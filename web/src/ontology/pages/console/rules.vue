<template>
  <OntologyPage
    contained
    description="维护工作区推理规则（SPARQL 可执行、JENARULE/SWRL 定义态），试运行核验推导结果后激活执行；读时推理闭包规则在此一并执行。"
    title="规则与推理"
  >
    <Tabs v-model="tab" class="flex min-h-0 flex-1 flex-col overflow-hidden">
      <TabsList class="shrink-0" aria-label="规则与推理分区">
        <TabsTrigger value="stored">工作区规则</TabsTrigger>
        <TabsTrigger value="inference">读时推理</TabsTrigger>
      </TabsList>
      <TabsContent class="flex min-h-0 flex-1 flex-col overflow-hidden" value="stored">
        <StorageRulesPanel class="min-h-0 flex-1" />
      </TabsContent>
      <TabsContent class="min-h-0 flex-1 overflow-y-auto" value="inference">
        <div class="space-y-4 p-1">
          <div class="flex flex-wrap items-center gap-3">
            <Select
              v-model="selectedCode"
              :options="ruleOptions"
              class="w-72"
              placeholder="选择闭包规则"
            />
            <Input v-model="inputFqn" class="w-72" placeholder="FQN（按规则语义输入）" />
            <Button size="sm" :disabled="running || !selectedRule" @click="runRule">
              {{ running ? "计算中…" : "执行推理" }}
            </Button>
          </div>
          <p v-if="selectedRule" class="text-xs text-muted-foreground">
            {{ selectedRule.description }}
          </p>
          <p class="text-sm text-destructive" role="alert" v-if="formError">{{ formError }}</p>
          <div v-if="response" class="space-y-3">
            <Badge variant="secondary">执行完成</Badge>
            <pre class="overflow-x-auto rounded-lg border bg-muted/20 p-3 text-xs leading-5">{{ JSON.stringify(response, null, 2) }}</pre>
          </div>
        </div>
      </TabsContent>
    </Tabs>
  </OntologyPage>
</template>
<script lang="ts" setup>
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
  listRules,
  type RuleApplyResponse,
  type RuleDefinition,
} from "@/ontology/api/governance/rules";
import StorageRulesPanel from "@/ontology/components/governance/StorageRulesPanel.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";

defineOptions({ name: "OntologyRulesPage" });
const tab = ref("stored");
const rules = ref<RuleDefinition[]>([]);
const running = ref(false);
const selectedCode = ref("tag-subtree-expansion");
const inputFqn = ref("");
const formError = ref("");
const response = ref<RuleApplyResponse | null>(null);

const ruleOptions = computed(() =>
  rules.value.map((rule) => ({ label: rule.name, value: rule.code }))
);
const selectedRule = computed(() => rules.value.find((rule) => rule.code === selectedCode.value));

async function loadRules(): Promise<void> {
  try {
    rules.value = await listRules();
  } catch (cause) {
    notifyError(getErrorMessage(cause));
  }
}

async function runRule(): Promise<void> {
  if (!selectedRule.value || running.value) return;
  running.value = true;
  formError.value = "";
  try {
    response.value = await applyRule(selectedRule.value.code, buildRulePayload(selectedRule.value.code, inputFqn.value));
  } catch (cause) {
    formError.value = getErrorMessage(cause);
    notifyError(formError.value);
  } finally {
    running.value = false;
  }
}

/**
 * 按规则参数签名发参（后端各规则必填名不同：tagFqn/termFqn+direction/collection+ref…），
 * 旧实现固定发 {fqn} 致除 tag-inheritance 外三条规则全部「缺少必填项」。
 * 单输入框映射各规则主参数；方向按手册 4.6.2 演示口径固定。
 */
function buildRulePayload(code: string, value: string): Record<string, unknown> {
  const trimmed = value.trim();
  switch (code) {
    case "tag-subtree-expansion":
      return { tagFqn: trimmed };
    case "tag-inheritance":
      return { entityType: "table", fqn: trimmed };
    case "term-hierarchy-closure":
      return { termFqn: trimmed, direction: "descendants" };
    case "lineage-impact-closure":
      return { collection: "tables", ref: trimmed, direction: "downstream", depth: 3 };
    default:
      return { fqn: trimmed };
  }
}

onMounted(() => {
  void loadRules();
});
</script>
