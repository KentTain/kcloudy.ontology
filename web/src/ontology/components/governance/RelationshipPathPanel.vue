<script setup lang="ts">
/**
 * 关系路径面板（T15）：两实体间带证据路径查找（查询时计算，只读不写图）。
 * 广度优先最多 3 跳双向搜索，每条边标方向（forward/inverse）与断言来源；
 * 路径摘要由后端渲染（fork 同律 -[pred]-> / <-[pred]-）。
 */

import { Route, Waypoints } from "@lucide/vue";
import { ref } from "vue";

import { Badge, Button, Checkbox, Input, Select } from "@/components";
import { getErrorMessage, notifyError } from "@/framework/utils/feedback";
import {
  explainRelationship,
  type RelationshipEdge,
  type RelationshipResult,
} from "@/ontology/api/governance/workspaceQuery";

const fromRef = ref("");
const toRef = ref("");
const maxHops = ref("2");
const includeShared = ref(true);
const running = ref(false);
const formError = ref("");
const result = ref<RelationshipResult | null>(null);

const maxHopsOptions = [
  { value: "1", label: "1 跳" },
  { value: "2", label: "2 跳" },
  { value: "3", label: "3 跳" },
];

/** 边渲染：forward 主体→客体，inverse 反向呈现；谓词取短名 */
function renderEdge(edge: RelationshipEdge): string {
  const predicate = shortName(edge.predicate);
  return edge.direction === "forward"
    ? `${edge.subject} -[${predicate}]-> ${edge.object}`
    : `${edge.object} <-[${predicate}]- ${edge.subject}`;
}

function shortName(uri: string): string {
  const split = Math.max(uri.lastIndexOf("#"), uri.lastIndexOf("/"));
  return split >= 0 ? uri.slice(split + 1) : uri;
}

async function run() {
  formError.value = "";
  result.value = null;
  if (!fromRef.value.trim()) {
    formError.value = "请填写起点实体";
    return;
  }
  if (!toRef.value.trim()) {
    formError.value = "请填写终点实体";
    return;
  }
  running.value = true;
  try {
    result.value = await explainRelationship({
      from: fromRef.value.trim(),
      to: toRef.value.trim(),
      maxHops: Number.parseInt(maxHops.value, 10) || 2,
      includeShared: includeShared.value,
    });
  } catch (error) {
    notifyError(getErrorMessage(error, "路径查找失败"));
  } finally {
    running.value = false;
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-lg border p-4" data-testid="rel-path-form">
      <div class="flex flex-wrap items-center gap-3">
        <div class="w-64">
          <Input
            :model-value="fromRef"
            placeholder="起点实体（资源 id / om: 缩写 / URI）"
            data-testid="rel-path-from"
            @update:model-value="(value) => (fromRef = String(value))"
          />
        </div>
        <Route class="h-4 w-4 shrink-0 text-muted-foreground" />
        <div class="w-64">
          <Input
            :model-value="toRef"
            placeholder="终点实体（资源 id / om: 缩写 / URI）"
            data-testid="rel-path-to"
            @update:model-value="(value) => (toRef = String(value))"
          />
        </div>
        <div class="w-32">
          <Select
            :options="maxHopsOptions"
            :model-value="maxHops"
            data-testid="rel-path-max-hops"
            @update:model-value="(value) => (maxHops = String(value))"
          />
        </div>
        <label class="flex items-center gap-1.5 text-sm" data-testid="rel-path-shared">
          <Checkbox v-model="includeShared" :disabled="running" />
          包含共享库
        </label>
        <Button size="sm" :disabled="running" data-testid="rel-path-submit" @click="run">
          <Waypoints class="mr-1 h-4 w-4" /> {{ running ? "查找中..." : "查找路径" }}
        </Button>
        <p v-if="formError" class="text-sm text-destructive" data-testid="rel-path-error">
          {{ formError }}
        </p>
      </div>
    </div>

    <div v-if="result" class="rounded-lg border p-4" data-testid="rel-path-results">
      <p class="text-sm font-medium">
        {{ result.from }} 与 {{ result.to }} 共 {{ result.pathCount }} 条路径（≤{{ result.maxHops }} 跳）
      </p>

      <ul v-if="result.paths.length" class="mt-3 space-y-3">
        <li
          v-for="(path, index) in result.paths"
          :key="index"
          class="rounded-md border p-3"
          data-testid="rel-path-item"
        >
          <div class="flex items-center gap-2">
            <Badge variant="outline">{{ path.hops }} 跳</Badge>
            <span class="font-mono text-xs">{{ path.summary }}</span>
          </div>
          <ul class="mt-2 space-y-1">
            <li
              v-for="(edge, edgeIndex) in path.edges"
              :key="edgeIndex"
              class="flex items-center gap-2 text-xs"
              data-testid="rel-path-edge"
            >
              <span class="font-mono">{{ renderEdge(edge) }}</span>
              <Badge variant="secondary">{{ edge.asserted ? "断言" : "推理" }}</Badge>
            </li>
          </ul>
        </li>
      </ul>
      <p v-else class="mt-3 text-sm text-muted-foreground">
        跳数内未找到关联路径——可放宽跳数上限后重试。
      </p>
    </div>
  </div>
</template>
