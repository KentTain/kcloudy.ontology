<script lang="ts" setup>
import "@vue-flow/core/dist/style.css";
import "@vue-flow/core/dist/theme-default.css";
import "@vue-flow/minimap/dist/style.css";

import { Background } from "@vue-flow/background";
import {
  type Connection,
  type EdgeMouseEvent,
  MarkerType,
  type NodeMouseEvent,
  VueFlow,
  type VueFlowStore,
} from "@vue-flow/core";
import { MiniMap } from "@vue-flow/minimap";
import { Loader2Icon } from "lucide-vue-next";
import { storeToRefs } from "pinia";
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { toast } from "vue-sonner";

import type { LineageGraphEdge, LineageGraphNode, MetadataAsset } from "@/ontology/api/om";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import LineageAddNodeDrawer from "./LineageAddNodeDrawer.vue";
import LineageControls from "./LineageControls.vue";
import LineageNode from "./LineageNode.vue";
import LineageSelfLoopEdge from "./LineageSelfLoopEdge.vue";

const store = useMetadataLineageStore();
const { edges, error, loading, nodes, traceEdges } = storeToRefs(store);
const showMiniMap = ref(true);
const isCanvasLocked = ref(false);
const containerRef = ref<HTMLDivElement>();
const flowInstance = ref<VueFlowStore>();
const defaultEdgeColor = "#b1b1b7";
const activeEdgeColor = "var(--primary)";
const autoFitViewDuration = 800;
const autoFitViewOptions = {
  duration: autoFitViewDuration,
  interpolate: "smooth" as const,
  maxZoom: 0.8,
  padding: 0.2,
};
const refocusViewOptions = {
  maxZoom: 0.8,
  padding: 0.45,
};
let fitViewFrameId: number | undefined;
let autoFitRevision = 0;
let fittedRevision = -1;

const edgeOptions = {
  markerEnd: MarkerType.ArrowClosed,
};

const renderedEdges = computed(() =>
  edges.value.map((edge) => {
    const isActive = store.selectedEdge?.id === edge.id || traceEdges.value.has(edge.id);
    const isDimmed = traceEdges.value.size > 0 && !traceEdges.value.has(edge.id);
    const stroke = isActive ? activeEdgeColor : String(edge.style?.stroke || defaultEdgeColor);

    return {
      ...edge,
      class: traceEdges.value.has(edge.id) ? "lineage-edge-traced" : "",
      markerEnd: {
        color: stroke,
        type: MarkerType.ArrowClosed,
      },
      style: {
        ...(edge.style ?? {}),
        opacity: isDimmed ? 0.18 : 1,
        stroke,
        strokeOpacity: 1,
        strokeWidth: isActive ? 3 : edge.style?.strokeWidth,
      },
    };
  })
);

function handleInit(instance: VueFlowStore) {
  flowInstance.value = instance;
  scheduleFitView();
}

function handleNodesInitialized() {
  scheduleFitView();
}

async function handleNodeClick(payload: NodeMouseEvent) {
  const node = payload.node as LineageGraphNode;
  if (node.data.entity.isTempTable) {
    return;
  }
  const entityType = String(node.data.entity.entityType ?? node.data.entity.type ?? "");
  if (entityType === "load_more") {
    await store.loadMoreLineage(node.data.entity);
    return;
  }
  if (!entityType || !node.data.entity.fullyQualifiedName) {
    return;
  }
  store.selectNode(node);
}

function handleEdgeClick(payload: EdgeMouseEvent) {
  store.selectEdge(payload.edge as LineageGraphEdge);
}

function handleConnect(connection: Connection) {
  if (connection.sourceHandle || connection.targetHandle) {
    toast.info("列级映射请在边详情中维护");
    return;
  }
  store.connectLineageNodes({ source: connection.source, target: connection.target });
}

function handleAddNode(asset: MetadataAsset) {
  const container = containerRef.value;
  const instance = flowInstance.value;
  let position: { x: number; y: number } | undefined;
  if (container && instance) {
    const rect = container.getBoundingClientRect();
    const center = instance.screenToFlowCoordinate({
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    });
    position = { x: center.x - 200, y: center.y - 33 + store.pendingNodeIds.size * 48 };
  }
  store.addLineageNode(asset, position);
  store.closeAddNodePanel();
}

function fitView() {
  flowInstance.value?.fitView?.({ ...autoFitViewOptions, duration: 200 });
}

function refocusSelected() {
  const node = store.selectedNode;
  if (node) {
    flowInstance.value?.fitView?.({
      ...refocusViewOptions,
      duration: 200,
      nodes: [node.id],
    });
  }
}

function refocusHome() {
  const homeNode = nodes.value.find((node) => node.data.isRootNode) ?? nodes.value[0];
  if (homeNode) {
    flowInstance.value?.fitView?.({
      ...refocusViewOptions,
      duration: 200,
      nodes: [homeNode.id],
    });
  }
}

async function rearrange() {
  await store.redrawLineage();
  autoFitRevision += 1;
  scheduleFitView();
}

function scheduleFitView() {
  void nextTick(() => {
    const revision = autoFitRevision;
    if (
      loading.value ||
      !flowInstance.value ||
      nodes.value.length === 0 ||
      fittedRevision === revision
    ) {
      return;
    }
    if (fitViewFrameId !== undefined) {
      cancelAnimationFrame(fitViewFrameId);
    }
    fitViewFrameId = requestAnimationFrame(() => {
      fitViewFrameId = requestAnimationFrame(() => {
        fitViewFrameId = undefined;
        if (
          loading.value ||
          !flowInstance.value ||
          nodes.value.length === 0 ||
          fittedRevision === revision ||
          revision !== autoFitRevision
        ) {
          return;
        }

        fittedRevision = revision;
        void flowInstance.value.fitView(autoFitViewOptions).then((didFit) => {
          if (!didFit && fittedRevision === revision) {
            fittedRevision = -1;
          }
        });
      });
    });
  });
}

watch(
  () => nodes.value.length,
  (nodeCount) => {
    autoFitRevision += 1;
    if (nodeCount > 0) {
      scheduleFitView();
    }
  }
);

watch(loading, (isLoading, wasLoading) => {
  if (!wasLoading && isLoading) {
    autoFitRevision += 1;
  }
  if (wasLoading && !isLoading && nodes.value.length > 0) {
    scheduleFitView();
  }
});

onBeforeUnmount(() => {
  if (fitViewFrameId !== undefined) {
    cancelAnimationFrame(fitViewFrameId);
  }
});
</script>

<template>
  <div ref="containerRef" class="relative h-full min-h-0 w-full overflow-hidden rounded-lg border bg-background" id="lineage-container">
    <div class="absolute inset-0 z-20 flex items-center justify-center bg-background/70 backdrop-blur-sm" v-if="loading">
      <div class="flex items-center gap-2 text-sm text-muted-foreground">
        <Loader2Icon class="size-4 animate-spin" />
        <span>正在加载血缘图...</span>
      </div>
    </div>

    <div class="absolute inset-x-6 top-6 z-20 rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive" v-if="error">
      {{ error }}
    </div>

    <VueFlow
      class="lineage-flow"
      v-model:nodes="nodes"
      :default-edge-options="edgeOptions"
      :delete-key-code="null"
      :edges="renderedEdges"
      :max-zoom="1.6"
      :min-zoom="0.2"
      :nodes-connectable="store.isEditMode"
      :nodes-draggable="!isCanvasLocked"
      :pan-on-drag="!isCanvasLocked"
      :zoom-on-double-click="!isCanvasLocked"
      :zoom-on-pinch="!isCanvasLocked"
      :zoom-on-scroll="!isCanvasLocked"
      @connect="handleConnect"
      @edge-click="handleEdgeClick"
      @init="handleInit"
      @node-click="handleNodeClick"
      @nodes-initialized="handleNodesInitialized"
      @pane-click="store.clearSelection()">
      <Background pattern-color="#aaa" :gap="16" :size="1" />
      <MiniMap class="lineage-minimap" mask-color="#F0F1F6" pannable position="bottom-right" zoomable v-if="showMiniMap" />

      <template #node-lineage="nodeProps">
        <LineageNode :data="nodeProps.data" :selected="nodeProps.selected" />
      </template>
      <template #edge-self-loop="edgeProps">
        <LineageSelfLoopEdge v-bind="edgeProps" />
      </template>
    </VueFlow>

    <div class="absolute inset-0 flex items-center justify-center" v-if="!loading && !error && nodes.length === 0">
      <div class="rounded-lg border border-dashed bg-background px-8 py-6 text-center">
        <h3 class="text-sm font-medium">暂无血缘数据</h3>
        <p class="mt-1 text-sm text-muted-foreground">当前视图没有可展示的上下游关系。</p>
      </div>
    </div>

    <slot name="overlay" />

    <LineageAddNodeDrawer @select="handleAddNode" />

    <LineageControls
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
  </div>
</template>

<style>
/* 画布高度兜底：内嵌形态（表详情页签）父级高度链可能塌陷（实测 2px），
   VueFlow 需要显式高度才能渲染节点——min-height 保证最小可视区 */
.lineage-flow {
  height: 100%;
  min-height: 420px;
}
.vue-flow__background {
  /* background: #F8F9FA; */
  background: #f4f4f5;
}
.lineage-flow .vue-flow__edge.lineage-edge-traced .vue-flow__edge-path {
  stroke-width: 3;
}

.lineage-flow .vue-flow__edge.animated path {
  stroke-dasharray: none;
  animation: none;
}

.lineage-flow .lineage-minimap {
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

.lineage-flow .lineage-minimap svg {
  display: block;
  border-radius: 6px;
}

.lineage-flow .vue-flow__edge .vue-flow__edge-path {
  opacity: 1;
  stroke: #b1b1b7;
  stroke-opacity: 1;
}
</style>
