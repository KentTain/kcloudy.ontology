<script setup lang="ts">
/**
 * 连接器就绪徽标（C5 任务 5.3）：按连接器台账（probe_all）展示
 * ready/missing 状态，missing 时 title 指引缺失依赖与安装命令。
 * 台账未加载/连接器未知时降级为「未知」outline 徽标，不阻塞列表渲染。
 */
import { computed } from "vue";

import { Badge } from "@/components";
import type { ConnectorStatus } from "@/ontology/api/catalog/pipeline";

const props = defineProps<{
  /** 连接器目录名（管线 sourceConfig.config.type） */
  connector?: string;
  connectors: ConnectorStatus[];
}>();

const entry = computed(() =>
  props.connector ? props.connectors.find((item) => item.name === props.connector) : undefined
);

const state = computed(() => entry.value?.status ?? "unknown");

const VARIANT: Record<string, "default" | "destructive" | "outline"> = {
  ready: "default",
  missing: "destructive",
  unknown: "outline",
};

const LABEL: Record<string, string> = {
  ready: "就绪",
  missing: "缺依赖",
  unknown: "未知",
};

const hint = computed(() => {
  if (!entry.value) return props.connector ? `连接器 ${props.connector} 不在台账` : "未指定连接器";
  if (entry.value.status === "ready") return `连接器 ${entry.value.name} 依赖就绪`;
  return `连接器 ${entry.value.name} 缺少依赖: ${entry.value.missingDeps.join(", ")}；${entry.value.installHint}`;
});
</script>

<template>
  <Badge
    :variant="VARIANT[state]"
    class="h-6 px-2 leading-5 rounded-lg"
    :title="hint"
    :data-testid="`connector-badge-${connector ?? 'none'}`"
  >
    {{ LABEL[state] }}
  </Badge>
</template>
