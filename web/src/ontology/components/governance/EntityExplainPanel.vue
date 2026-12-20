<script setup lang="ts">
/**
 * 证据链面板（T15）：实体相关语句的证据呈现（查询时计算，只读不写图）。
 * 断言三元组按主语侧/宾语侧合并展示；推理三元组恒空（T16 存储规则只做
 * 规则物化不回填本面，RDFS/OWL 现场推理顺延 T21，形状已定）。
 */

import { FileSearch, ScrollText } from "@lucide/vue";
import { ref } from "vue";

import { Badge, Button, Checkbox, Input } from "@/components";
import { getErrorMessage, notifyError } from "@/framework/utils/feedback";
import { type ExplainResult, explainEntity } from "@/ontology/api/governance/workspaceQuery";

const entity = ref("");
const includeShared = ref(true);
const running = ref(false);
const formError = ref("");
const result = ref<ExplainResult | null>(null);

function shortName(uri: string): string {
  const split = Math.max(uri.lastIndexOf("#"), uri.lastIndexOf("/"));
  return split >= 0 ? uri.slice(split + 1) : uri;
}

async function run() {
  formError.value = "";
  result.value = null;
  if (!entity.value.trim()) {
    formError.value = "请填写实体引用";
    return;
  }
  running.value = true;
  try {
    result.value = await explainEntity({
      entity: entity.value.trim(),
      includeShared: includeShared.value,
    });
  } catch (error) {
    notifyError(getErrorMessage(error, "证据链查询失败"));
  } finally {
    running.value = false;
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="rounded-lg border p-4" data-testid="explain-form">
      <div class="flex flex-wrap items-center gap-3">
        <div class="w-96">
          <Input
            :model-value="entity"
            placeholder="实体引用（资源 id / om: 缩写 / 完整 URI）"
            data-testid="explain-entity-input"
            @update:model-value="(value) => (entity = String(value))"
            @keydown.enter="run"
          />
        </div>
        <label class="flex items-center gap-1.5 text-sm" data-testid="explain-shared">
          <Checkbox v-model="includeShared" :disabled="running" />
          包含共享库
        </label>
        <Button size="sm" :disabled="running" data-testid="explain-submit" @click="run">
          <FileSearch class="mr-1 h-4 w-4" /> {{ running ? "查询中..." : "解释依据" }}
        </Button>
        <p v-if="formError" class="text-sm text-destructive" data-testid="explain-error">
          {{ formError }}
        </p>
      </div>
    </div>

    <div v-if="result" class="rounded-lg border p-4" data-testid="explain-results">
      <div class="flex flex-wrap items-center gap-2">
        <ScrollText class="h-4 w-4 text-muted-foreground" />
        <p class="text-sm font-medium">{{ result.entity }} 的证据</p>
        <Badge variant="outline">断言 {{ result.assertedCount }}</Badge>
        <Badge v-if="result.inferredCount" variant="secondary">
          推理 {{ result.inferredCount }}
        </Badge>
        <Badge v-if="result.truncated" variant="destructive">已截断</Badge>
      </div>

      <ul class="mt-3 space-y-1">
        <li
          v-for="(triple, index) in result.assertedTriples"
          :key="index"
          class="flex flex-wrap items-center gap-2 text-xs"
          data-testid="explain-triple"
        >
          <span class="font-mono">{{ triple.subject }}</span>
          <Badge variant="outline">{{ shortName(triple.predicate) }}</Badge>
          <span class="font-mono">{{ triple.object }}</span>
        </li>
      </ul>

      <p
        v-if="!result.assertedTriples.length"
        class="mt-3 text-sm text-muted-foreground"
      >
        断言语句超过返回上限或为空。
      </p>
    </div>
  </div>
</template>
