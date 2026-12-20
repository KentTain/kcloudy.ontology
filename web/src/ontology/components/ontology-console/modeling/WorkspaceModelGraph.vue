<template>
  <div class="flex h-full min-h-0 flex-col gap-2">
    <div class="flex shrink-0 items-center justify-between gap-2">
      <p class="text-xs text-muted-foreground" role="status">
        {{
          loading
            ? "正在加载工作区图…"
            : error
              ? `加载失败：${error}`
              : `${nodes.length} 节点 · ${edges.length} 关系${sharedCount > 0 ? ` · 共享 ${sharedCount}` : ""}`
        }}
      </p>
      <Button size="sm" variant="ghost" :disabled="loading" @click="load">
        <RefreshCwIcon class="size-3.5" :class="{ 'animate-spin': loading }" />刷新图
      </Button>
    </div>
    <p v-if="sourceTruncated" class="shrink-0 text-xs text-amber-600" role="alert">
      共享来源超过单类目 5000 行上限，仅展示部分共享节点。
    </p>
    <p
      v-else-if="!loading && !error && props.scope && props.scope !== 'workspace' && sharedCount === 0"
      class="shrink-0 text-xs text-muted-foreground"
    >
      共享库暂无租户可见条目：发布共享本体后此处将展示共享类与属性。
    </p>
    <div class="min-h-0 flex-1 overflow-hidden rounded-lg border bg-card">
      <OntologyGraphG6
        v-if="nodes.length || edges.length"
        :data="graphData"
        :exploration-mode="graphMode"
        :glossary-color-map="{}"
        :settings="settings"
      />
      <div v-else-if="!loading" class="flex h-full items-center justify-center text-sm text-muted-foreground">
        {{ error ? "图数据不可用，请刷新重试" : "工作区暂无图数据：先在下方建立类与属性" }}
      </div>
      <Skeleton v-else class="h-full w-full" />
    </div>
  </div>
</template>
<script lang="ts" setup>
import { RefreshCwIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";

import { Button, Skeleton } from "@/components";
import {
  type ApplicationGraphResponse,
  getApplicationGraph,
} from "@/ontology/api/governance/workspaceApplications";
import { DEFAULT_SETTINGS } from "@/ontology/components/om/governance/ontology/constants";
import OntologyGraphG6 from "@/ontology/components/om/governance/ontology/OntologyGraphG6.vue";
import type {
  OntologyGraphData,
  OntologyNode,
} from "@/ontology/components/om/governance/ontology/types";

/**
 * 工作区模型图（双中心遗留项①）：应用图投影 → OntologyGraphData → 项目 G6 主图。
 * alon 自绘贝塞尔 canvas 的替代实现（本项目既定 G6 选型，差异登记实施记录）。
 */
const props = defineProps<{ application: string; mode: "model" | "data"; scope?: string }>();
const loading = ref(false);
const error = ref("");
const graph = ref<ApplicationGraphResponse | null>(null);

async function load(): Promise<void> {
  if (!props.application) return;
  loading.value = true;
  error.value = "";
  try {
    graph.value = await getApplicationGraph(props.application, {
      mode: props.mode,
      scope: props.scope ?? "application",
    });
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause);
  } finally {
    loading.value = false;
  }
}

watch(
  () => [props.application, props.mode, props.scope] as const,
  () => void load(),
  { immediate: true }
);

const nodeKindLabel: Record<string, string> = {
  CLASS: "类",
  PROPERTY: "属性",
  INDIVIDUAL: "实例",
};
const nodes = computed<OntologyNode[]>(() => {
  const raw = graph.value?.graph.nodes ?? [];
  return raw.map((node) => ({
    id: node.uri,
    label: node.label || node.name,
    group: node.kind,
    description: `${nodeKindLabel[node.kind] ?? node.kind} · ${node.name}${node.source === "shared" ? " · 共享" : ""}`,
    viewMode: "overview",
  })) as unknown as OntologyNode[];
});
const sharedCount = computed(
  () => (graph.value?.graph.nodes ?? []).filter((node) => node.source === "shared").length
);
const sourceTruncated = computed(() => graph.value?.sourceTruncated ?? false);
const edges = computed(() => {
  const uriSet = new Set((graph.value?.graph.nodes ?? []).map((node) => node.uri));
  const relationLabel: Record<string, string> = {
    subClassOf: "继承",
    domain: "域",
    range: "范围",
    instanceOf: "实例",
  };
  return (graph.value?.graph.edges ?? [])
    .filter((edge) => uriSet.has(edge.source) && uriSet.has(edge.target))
    .map((edge) => ({
      from: edge.source,
      to: edge.target,
      relationType: edge.relation,
      label: relationLabel[edge.relation] ?? edge.relation,
    }));
});
const graphData = computed<OntologyGraphData>(() => ({ edges: edges.value, nodes: nodes.value }));
const settings = DEFAULT_SETTINGS;
const graphMode = computed(() => (props.mode === "data" ? "data" : "model"));
</script>
