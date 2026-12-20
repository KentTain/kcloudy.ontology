<script lang="ts" setup>
import "@vue-flow/core/dist/style.css";
import "@vue-flow/core/dist/theme-default.css";
import "@vue-flow/minimap/dist/style.css";

import { Background } from "@vue-flow/background";
import {
  type Edge,
  MarkerType,
  type Node,
  type NodeMouseEvent,
  Position,
  type ViewportTransform,
  VueFlow,
} from "@vue-flow/core";
import { MiniMap } from "@vue-flow/minimap";
import { useScrollLock } from "@vueuse/core";
import { Maximize2Icon, Minimize2Icon } from "lucide-vue-next";
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { Button } from "@/components/ui/button";
import type { DataProduct, DataProductPort, LineageNodeData } from "@/ontology/api/om";
import LineageControls from "@/ontology/components/om/lineage/LineageControls.vue";
import DataProductPortLineageNode from "./DataProductPortLineageNode.vue";

const props = withDefaults(
  defineProps<{
    assetCount?: number;
    dataProduct: DataProduct;
    fullscreen?: boolean;
    inputPorts: DataProductPort[];
    loading?: boolean;
    outputPorts: DataProductPort[];
  }>(),
  {
    assetCount: 0,
    fullscreen: false,
    loading: false,
  }
);

const emit = defineEmits<{
  "node-click": [port: DataProductPort];
  "update:fullscreen": [value: boolean];
}>();

interface FlowNodeData {
  direction: "center" | "input" | "output";
  entity: LineageNodeData;
  label: string;
  port?: DataProductPort;
}

interface FlowInstance {
  fitView?: (options?: {
    duration?: number;
    maxZoom?: number;
    nodes?: string[];
    padding?: number;
  }) => void;
  getViewport?: () => ViewportTransform;
  setViewport?: (viewport: ViewportTransform, options?: { duration?: number }) => void;
  zoomIn?: () => void;
  zoomOut?: () => void;
}

const nodes = ref<Node<FlowNodeData>[]>([]);
const edges = ref<Edge[]>([]);
const flowInstance = ref<FlowInstance>();
const isCanvasLocked = ref(false);
const selectedNodeId = ref<string>();
const showMiniMap = ref(false);
const bodyScrollLocked = useScrollLock(document.body);
const renderedNodes = computed(() => nodes.value as never[]);
const hasPorts = computed(() => props.inputPorts.length > 0 || props.outputPorts.length > 0);
const autoFitViewOptions = {
  maxZoom: 0.72,
  padding: 0.35,
};
const refocusViewOptions = {
  maxZoom: 1.1,
  padding: 0.45,
};
let compactViewport: ViewportTransform | undefined;
let viewportFrameId: number | undefined;

watch(
  () => [props.dataProduct, props.inputPorts, props.outputPorts] as const,
  () => {
    buildGraph();
  },
  { deep: true, immediate: true }
);

watch(
  () => [nodes.value.length, edges.value.length] as const,
  async () => {
    await nextTick();
    flowInstance.value?.fitView?.({
      ...autoFitViewOptions,
      duration: 150,
    });
  }
);

function buildGraph() {
  selectedNodeId.value = undefined;
  const centerId = "data-product-center";
  const maxPortCount = Math.max(props.inputPorts.length, props.outputPorts.length, 1);
  const portNodeHeight = 96;
  const portNodeGap = 24;
  const portRowHeight = portNodeHeight + portNodeGap;
  const graphContentHeight = (maxPortCount - 1) * portRowHeight + portNodeHeight;
  const graphHeight = Math.max(260, graphContentHeight + 80);
  const portStartY = (graphHeight - graphContentHeight) / 2;
  const centerY = (graphHeight - portNodeHeight) / 2;
  const centerEntity = toLineageEntity(props.dataProduct, "dataProduct");
  const nextNodes: Node<FlowNodeData>[] = [
    {
      data: {
        direction: "center",
        entity: centerEntity,
        label: entityDisplayName(centerEntity),
      },
      draggable: false,
      id: centerId,
      position: { x: 360, y: centerY },
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
      type: "port-lineage",
    },
  ];
  const nextEdges: Edge[] = [];

  for (const [index, port] of props.inputPorts.entries()) {
    const portId = `input-${port.id || port.fullyQualifiedName || index}`;
    const entity = toLineageEntity(port, port.entityType || port.type || "table");
    nextNodes.push({
      data: {
        direction: "input",
        entity,
        label: entityDisplayName(entity),
        port,
      },
      draggable: false,
      id: portId,
      position: { x: 40, y: portStartY + index * portRowHeight },
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
      type: "port-lineage",
    });
    nextEdges.push({
      id: `${portId}-to-${centerId}`,
      markerEnd: {
        color: "#94a3b8",
        type: MarkerType.ArrowClosed,
      },
      source: portId,
      target: centerId,
      type: "smoothstep",
    });
  }

  for (const [index, port] of props.outputPorts.entries()) {
    const portId = `output-${port.id || port.fullyQualifiedName || index}`;
    const entity = toLineageEntity(port, port.entityType || port.type || "table");
    nextNodes.push({
      data: {
        direction: "output",
        entity,
        label: entityDisplayName(entity),
        port,
      },
      draggable: false,
      id: portId,
      position: { x: 700, y: portStartY + index * portRowHeight },
      sourcePosition: Position.Right,
      targetPosition: Position.Left,
      type: "port-lineage",
    });
    nextEdges.push({
      id: `${centerId}-to-${portId}`,
      markerEnd: {
        color: "#94a3b8",
        type: MarkerType.ArrowClosed,
      },
      source: centerId,
      target: portId,
      type: "smoothstep",
    });
  }

  nodes.value = nextNodes;
  edges.value = nextEdges;
}

function handleInit(instance: FlowInstance) {
  flowInstance.value = instance;
  void nextTick(() => instance?.fitView?.({ ...autoFitViewOptions, duration: 200 }));
}

function handleNodeClick(event: NodeMouseEvent) {
  selectedNodeId.value = event.node.id;
  const port = (event.node.data as FlowNodeData).port;
  if (port) {
    emit("node-click", port);
  }
}

function fitView() {
  flowInstance.value?.fitView?.({
    ...autoFitViewOptions,
    duration: 200,
  });
}

function refocusSelected() {
  if (!selectedNodeId.value) {
    fitView();
    return;
  }
  flowInstance.value?.fitView?.({
    ...refocusViewOptions,
    duration: 200,
    nodes: [selectedNodeId.value],
  });
}

function refocusHome() {
  const homeNode = nodes.value[0];
  if (homeNode) {
    flowInstance.value?.fitView?.({
      ...refocusViewOptions,
      duration: 200,
      nodes: [homeNode.id],
    });
    return;
  }
  fitView();
}

async function rearrange() {
  buildGraph();
  await nextTick();
  fitView();
}

function toggleFullscreen() {
  emit("update:fullscreen", !props.fullscreen);
}

function handleKeyDown(event: KeyboardEvent) {
  if (event.key === "Escape" && props.fullscreen) {
    emit("update:fullscreen", false);
  }
}

function scheduleViewportUpdate(fullscreen: boolean, viewport?: ViewportTransform) {
  if (viewportFrameId !== undefined) {
    cancelAnimationFrame(viewportFrameId);
  }
  viewportFrameId = requestAnimationFrame(() => {
    viewportFrameId = requestAnimationFrame(() => {
      viewportFrameId = undefined;
      if (props.fullscreen !== fullscreen) {
        return;
      }
      if (!fullscreen && viewport) {
        flowInstance.value?.setViewport?.(viewport, { duration: 0 });
        compactViewport = undefined;
        return;
      }
      flowInstance.value?.fitView?.({ ...autoFitViewOptions, duration: 200 });
    });
  });
}

watch(
  () => props.fullscreen,
  (fullscreen) => {
    if (fullscreen) {
      compactViewport = flowInstance.value?.getViewport?.();
    }
    bodyScrollLocked.value = fullscreen;
    if (fullscreen) {
      document.addEventListener("keydown", handleKeyDown);
    } else {
      document.removeEventListener("keydown", handleKeyDown);
    }
    void nextTick(() => scheduleViewportUpdate(fullscreen, compactViewport));
  },
  { immediate: true }
);

onBeforeUnmount(() => {
  if (viewportFrameId !== undefined) {
    cancelAnimationFrame(viewportFrameId);
  }
  bodyScrollLocked.value = false;
  document.removeEventListener("keydown", handleKeyDown);
});

function toLineageEntity(entity: DataProduct | DataProductPort, entityType: string) {
  const name = entity.name || entity.displayName || entity.fullyQualifiedName || entity.id || "";

  return {
    ...entity,
    entityType,
    fullyQualifiedName: entity.fullyQualifiedName || name,
    id: entity.id || entity.fullyQualifiedName || name,
    name,
    owners: entity.owners ?? [],
    tags: entity.tags ?? [],
  } as LineageNodeData;
}

function entityDisplayName(entity: LineageNodeData) {
  return (
    entity.displayName || entity.name || entity.fullyQualifiedName || entity.id || "未命名实体"
  );
}

void [
  Background,
  Button,
  DataProductPortLineageNode,
  LineageControls,
  Maximize2Icon,
  MiniMap,
  Minimize2Icon,
  VueFlow,
  fitView,
  emit,
  handleInit,
  handleNodeClick,
  isCanvasLocked,
  toggleFullscreen,
  rearrange,
  refocusHome,
  refocusSelected,
  hasPorts,
  renderedNodes,
  showMiniMap,
  toLineageEntity,
  entityDisplayName,
];
</script>

<template>
  <Teleport to="body" :disabled="!fullscreen">
    <div class="w-full overflow-hidden" :class="fullscreen ? 'fixed inset-0 z-50 h-dvh w-screen bg-background' : 'relative h-[360px] border-t bg-muted/20'">
      <div class="absolute inset-0 z-20 flex items-center justify-center bg-background/70 text-sm text-muted-foreground" v-if="loading">
        正在加载端口血缘...
      </div>
      <div class="absolute inset-0 flex items-center justify-center p-6 text-center" v-else-if="!hasPorts">
        <div>
          <h3 class="text-sm font-semibold">暂无端口血缘</h3>
          <p class="mt-1 text-xs text-muted-foreground">
            {{ assetCount === 0 ? "当前数据产品还没有可用于端口的资产。" : "当前还没有配置输入或输出端口。" }}
          </p>
        </div>
      </div>
      <VueFlow
        class="ports-lineage-flow"
        v-else
        :edges="edges"
        :fit-view-on-init="false"
        :max-zoom="1.6"
        :min-zoom="0.2"
        :nodes="renderedNodes"
        :nodes-connectable="false"
        :nodes-draggable="false"
        :pan-on-drag="!isCanvasLocked"
        :zoom-on-double-click="!isCanvasLocked"
        :zoom-on-pinch="!isCanvasLocked"
        :zoom-on-scroll="!isCanvasLocked"
        @init="handleInit"
        @node-click="handleNodeClick">
        <Background pattern-color="#d4d4d8" :gap="16" :size="1" />
        <MiniMap class="ports-lineage-minimap" mask-color="#F0F1F6" pannable position="bottom-right" zoomable v-if="showMiniMap" />
        <template #node-port-lineage="nodeProps">
          <DataProductPortLineageNode :data="nodeProps.data" :selected="nodeProps.selected" />
        </template>
      </VueFlow>
      <LineageControls
        v-if="!loading && hasPorts"
        :canvas-locked="isCanvasLocked"
        :mini-map-visible="showMiniMap"
        @fit-view="fitView"
        @rearrange="rearrange"
        @refocus-home="refocusHome"
        @refocus-selected="refocusSelected"
        @toggle-canvas-lock="isCanvasLocked = !isCanvasLocked"
        @toggle-mini-map="showMiniMap = !showMiniMap"
        @zoom-in="flowInstance?.zoomIn?.()"
        @zoom-out="flowInstance?.zoomOut?.()" />
      <Button
        class="absolute top-3 right-3 z-10 bg-background/90"
        size="icon"
        type="button"
        variant="outline"
        v-if="!loading && hasPorts"
        :aria-label="fullscreen ? '退出全屏' : '全屏查看端口血缘'"
        @click="toggleFullscreen">
        <Minimize2Icon class="size-4" v-if="fullscreen" />
        <Maximize2Icon class="size-4" v-else />
      </Button>
    </div>
  </Teleport>
</template>

<style>
.ports-lineage-flow .ports-lineage-minimap {
  right: 1rem !important;
  bottom: calc(1rem + 34px + 0.75rem) !important;
  padding: 4px;
  margin: 0 !important;
  overflow: hidden;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 8px;
  box-shadow: 0 2px 8px rgb(15 23 42 / 8%);
}

.ports-lineage-flow .ports-lineage-minimap svg {
  display: block;
  border-radius: 6px;
}
</style>
