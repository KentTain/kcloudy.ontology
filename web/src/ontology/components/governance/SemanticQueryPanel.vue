<script setup lang="ts">
/**
 * 语义查询面板（T15）：工作区图受控文本检索（查询时计算，只读不写图）。
 * 单跳按 name/label/comment CONTAINS 命中实体；多跳模式展开关系路径行
 * （start 按边链到达 end）。entityType 可按类型短名（如 Class）过滤。
 */

import { Search } from "@lucide/vue";
import { computed, ref } from "vue";

import { Badge, Button, Checkbox, Input, Select } from "@/components";
import { getErrorMessage, notifyError } from "@/framework/utils/feedback";
import { querySemantic, type SemanticQueryResult } from "@/ontology/api/governance/workspaceQuery";

const text = ref("");
const entityType = ref("");
const hopMode = ref("single");
const includeShared = ref(true);
const maxHops = ref("2");
const running = ref(false);
const formError = ref("");
const result = ref<SemanticQueryResult | null>(null);

const hopModeOptions = [
  { value: "single", label: "单跳命中" },
  { value: "multi", label: "多跳路径行" },
];

const maxHopsOptions = [
  { value: "1", label: "1 跳" },
  { value: "2", label: "2 跳" },
  { value: "3", label: "3 跳" },
];

const singleHopRows = computed(() =>
  result.value && !result.value.multiHop ? result.value.results : []
);
const multiHopRows = computed(() => (result.value?.multiHop ? result.value.results : []));

async function run() {
  formError.value = "";
  result.value = null;
  if (!text.value.trim()) {
    formError.value = "请输入查询关键词";
    return;
  }
  running.value = true;
  try {
    const multi = hopMode.value === "multi";
    result.value = await querySemantic({
      query: text.value.trim(),
      entityType: entityType.value.trim() || null,
      multiHop: multi,
      maxHops: multi ? Number.parseInt(maxHops.value, 10) || 2 : undefined,
      includeShared: includeShared.value,
    });
  } catch (error) {
    notifyError(getErrorMessage(error, "语义查询失败"));
  } finally {
    running.value = false;
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-lg border p-4" data-testid="semantic-query-form">
      <div class="flex flex-wrap items-center gap-3">
        <div class="w-80">
          <Input
            :model-value="text"
            placeholder="关键词（匹配名称/显示名/注释）"
            data-testid="semantic-query-input"
            @update:model-value="(value) => (text = String(value))"
            @keydown.enter="run"
          />
        </div>
        <div class="w-44">
          <Input
            :model-value="entityType"
            placeholder="类型过滤（如 Class，可空）"
            data-testid="semantic-query-type"
            @update:model-value="(value) => (entityType = String(value))"
          />
        </div>
        <div class="w-40">
          <Select
            :options="hopModeOptions"
            :model-value="hopMode"
            data-testid="semantic-query-hop-mode"
            @update:model-value="(value) => (hopMode = String(value))"
          />
        </div>
        <div v-if="hopMode === 'multi'" class="w-32">
          <Select
            :options="maxHopsOptions"
            :model-value="maxHops"
            data-testid="semantic-query-max-hops"
            @update:model-value="(value) => (maxHops = String(value))"
          />
        </div>
        <label class="flex items-center gap-1.5 text-sm" data-testid="semantic-query-shared">
          <Checkbox v-model="includeShared" :disabled="running" />
          包含共享库
        </label>
        <Button size="sm" :disabled="running" data-testid="semantic-query-submit" @click="run">
          <Search class="mr-1 h-4 w-4" /> {{ running ? "查询中..." : "查询" }}
        </Button>
        <p v-if="formError" class="text-sm text-destructive" data-testid="semantic-query-error">
          {{ formError }}
        </p>
      </div>
    </div>

    <div v-if="result" class="rounded-lg border p-4" data-testid="semantic-query-results">
      <p class="text-sm font-medium">
        「{{ result.query }}」命中 {{ result.returnedCount }} 条
        <Badge v-if="result.multiHop" variant="secondary" class="ml-2">
          多跳 ≤{{ result.maxHops }}
        </Badge>
        <Badge v-if="result.includeShared" variant="secondary" class="ml-2">含共享库</Badge>
      </p>

      <!-- 单跳命中列表 -->
      <ul v-if="singleHopRows.length" class="mt-3 space-y-2">
        <li
          v-for="hit in singleHopRows"
          :key="hit.entity"
          class="flex items-start gap-2 text-sm"
          data-testid="semantic-hit-row"
        >
          <Badge variant="outline">{{ hit.entityType ?? "未知类型" }}</Badge>
          <div class="min-w-0">
            <p class="font-medium">{{ hit.name ?? hit.entity }}</p>
            <p v-if="hit.description" class="text-xs text-muted-foreground">{{ hit.description }}</p>
            <p class="font-mono text-xs text-muted-foreground">{{ hit.entity }}</p>
          </div>
        </li>
      </ul>

      <!-- 多跳路径行 -->
      <ul v-else-if="multiHopRows.length" class="mt-3 space-y-2">
        <li
          v-for="(hit, index) in multiHopRows"
          :key="`${hit.start}-${index}`"
          class="text-sm"
          data-testid="semantic-multihop-row"
        >
          <div class="flex flex-wrap items-center gap-1">
            <Badge variant="outline">{{ hit.startType ?? "未知类型" }}</Badge>
            <span class="font-medium">{{ hit.start }}</span>
            <template v-for="(edge, edgeIndex) in hit.edges" :key="edgeIndex">
              <span class="text-muted-foreground">-[{{ edge.predicate }}]-&gt;</span>
              <span>{{ edge.node }}</span>
            </template>
            <Badge variant="secondary">{{ hit.hopCount }} 跳</Badge>
          </div>
        </li>
      </ul>

      <p v-else class="mt-3 text-sm text-muted-foreground">无命中结果。</p>
    </div>
  </div>
</template>
