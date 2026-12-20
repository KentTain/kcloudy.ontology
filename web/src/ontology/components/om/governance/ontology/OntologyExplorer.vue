<script lang="ts" setup>
import { useDebounceFn } from "@vueuse/core";
import { DatabaseIcon, GitBranchIcon, Loader2Icon, SearchIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { GlossaryTerm } from "@/ontology/api/om";
import { glossaryTermDetailPath } from "@/ontology/components/om/governance/glossary/glossary-utils";
import { useOntologyExplorer } from "./composables/use-ontology-explorer";
import OntologyEntityDrawer from "./OntologyEntityDrawer.vue";
import OntologyExportMenu from "./OntologyExportMenu.vue";
import OntologyFilterToolbar from "./OntologyFilterToolbar.vue";
import OntologyGraphControls from "./OntologyGraphControls.vue";
import OntologyGraphG6 from "./OntologyGraphG6.vue";
import OntologyGraphSettings from "./OntologyGraphSettings.vue";
import type { ExplorationMode, OntologyNode, OntologyScope, OntologyStats } from "./types";
import { isTermNode } from "./utils/graph-builders";

const props = withDefaults(
  defineProps<{
    entityId?: string;
    glossaryId?: string;
    hideHeader?: boolean;
    scope?: OntologyScope;
    termGlossaryId?: string;
  }>(),
  {
    scope: "global",
  }
);

const emit = defineEmits<{
  statsChange: [stats: OntologyStats | null];
}>();

const router = useRouter();
const explorer = useOntologyExplorer(props);
const graphRef = ref<InstanceType<typeof OntologyGraphG6> | null>(null);
const searchInput = ref("");

const graphDataToShow = computed(() => explorer.derived.value.graphDataToShow);
const graphStats = computed(() => explorer.derived.value.stats);
const selectedTermAssetState = computed(() => {
  const node = explorer.selectedNode.value;
  if (!node || !isTermNode(node)) {
    return null;
  }
  return {
    loaded: node.loadedAssetCount ?? 0,
    node,
    remaining: Math.max((node.assetCount ?? 0) - (node.loadedAssetCount ?? 0), 0),
    total: node.assetCount ?? 0,
  };
});

const debouncedSearch = useDebounceFn((value: string) => {
  explorer.setFilters({ searchQuery: value });
}, 300);

function setExplorationMode(value: string | number) {
  const mode = String(value) as ExplorationMode;
  explorer.switchExplorationMode(mode);
}

function handleNodeClick(node: OntologyNode, meta?: { loadMore?: boolean }) {
  explorer.selectNode(node);
  if (explorer.explorationMode.value === "data" && isTermNode(node)) {
    explorer.toggleTermAssets(node, meta?.loadMore);
  }
}

function handleEntitySaved(node: OntologyNode, term: GlossaryTerm) {
  explorer.updateNodeData(node, term);
}

function handlePaneClick() {
  explorer.selectNode(null);
}

function glossaryFqnFromNode(node: OntologyNode) {
  if (!node.fullyQualifiedName) {
    return undefined;
  }
  return node.fullyQualifiedName.split(".")[0];
}

async function handleNodeDoubleClick(node: OntologyNode) {
  if (isTermNode(node) && node.fullyQualifiedName) {
    await router.push(glossaryTermDetailPath(node.fullyQualifiedName));
    return;
  }

  if (node.type === "glossary") {
    const glossary = glossaryFqnFromNode(node) ?? node.group;
    if (glossary) {
      await router.push({ path: "/ontology/governance/glossary", query: { glossary } });
      return;
    }
  }

  if (node.type === "metric") {
    toast.info("指标详情路由尚未接入");
    return;
  }

  if (node.type === "dataAsset") {
    toast.info("数据资产详情路由尚未接入");
    return;
  }

  toast.info("当前实体没有可用详情路由");
}

function exportPng() {
  graphRef.value?.exportPng();
}

function exportSvg() {
  graphRef.value?.exportSvg();
}

function fitGraphView() {
  if (typeof graphRef.value?.fitView === "function") {
    graphRef.value.fitView();
  }
}

function zoomGraphIn() {
  if (typeof graphRef.value?.zoomIn === "function") {
    graphRef.value.zoomIn();
  }
}

function zoomGraphOut() {
  if (typeof graphRef.value?.zoomOut === "function") {
    graphRef.value.zoomOut();
  }
}

watch(searchInput, (value) => debouncedSearch(value));
watch(graphStats, (stats) => emit("statsChange", stats));
watch(
  () => [props.scope, props.glossaryId, props.entityId, props.termGlossaryId],
  () => {
    searchInput.value = "";
    explorer.clearFilters();
    void explorer.loadInitial();
  },
  { immediate: true }
);
</script>

<template>
  <div class="flex h-full min-h-0 flex-col overflow-hidden rounded-lg border bg-background">
    <OntologyFilterToolbar
      v-if="!hideHeader"
      :filters="explorer.filters"
      :glossaries="explorer.glossaries.value"
      :has-more-terms="explorer.hasMoreTerms.value"
      :is-loading="explorer.loading.value"
      :is-loading-more="explorer.loadingMore.value"
      :loaded-term-count="explorer.loadedTermCount.value"
      :relation-types="explorer.relationTypes.value"
      :total-term-count="explorer.totalTermCount.value"
      @clear="explorer.clearFilters"
      @load-more="explorer.loadMoreTerms"
      @update:filters="explorer.setFilters" />

    <div class="relative min-h-0 flex-1 overflow-hidden">
      <div
        class="absolute inset-0 bg-[radial-gradient(circle_at_center,color-mix(in_oklab,var(--muted)_100%,transparent)_1.2px,transparent_1.4px)] bg-size-[12px_12px]" />

      <div class="absolute inset-0 z-30 flex items-center justify-center bg-background/75 backdrop-blur-sm" v-if="explorer.loading.value">
        <div class="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2Icon class="size-4 animate-spin" />
          正在加载本体图谱...
        </div>
      </div>

      <div
        class="absolute inset-x-4 top-4 z-30 rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        v-if="explorer.error.value">
        {{ explorer.error.value }}
      </div>

      <OntologyGraphG6
        v-if="graphDataToShow?.nodes.length"
        ref="graphRef"
        :data="graphDataToShow"
        :exploration-mode="explorer.explorationMode.value"
        :glossary-color-map="explorer.derived.value.glossaryColorMap"
        :hierarchy-combos="explorer.derived.value.hierarchyGraphData?.combos"
        :loading="explorer.loading.value"
        :node-positions="explorer.nodePositions.value"
        :relation-types="explorer.relationTypes.value"
        :selected-node-id="explorer.selectedNode.value?.id"
        :settings="explorer.settings"
        @node-click="handleNodeClick"
        @node-double-click="handleNodeDoubleClick"
        @pane-click="handlePaneClick"
        @positions-ready="explorer.nodePositions.value = $event" />

      <div class="absolute inset-0 z-10 flex items-center justify-center p-6" v-else-if="!explorer.loading.value">
        <Empty class="max-w-md rounded-lg bg-transparent p-8 text-center">
          <EmptyHeader>
            <EmptyTitle>{{ explorer.error.value ? "图谱加载失败" : "暂无可展示关系" }}</EmptyTitle>
            <EmptyDescription>
              {{ explorer.error.value || (explorer.filters.searchQuery ? "当前搜索或筛选没有匹配节点。" : "接口返回为空，或当前术语表暂无本体关系。") }}
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button type="button" variant="outline" @click="explorer.refresh"> 刷新 </Button>
          </EmptyContent>
        </Empty>
      </div>

      <div class="absolute bottom-4 left-4 z-20 flex max-w-[calc(100%-12rem)] flex-col items-start gap-2">
        <div
          class="flex items-center gap-2 rounded-md border bg-background p-2 text-sm shadow-sm"
          v-if="selectedTermAssetState && explorer.explorationMode.value === 'data'">
          <Badge variant="secondary">{{ selectedTermAssetState.loaded }} / {{ selectedTermAssetState.total }}</Badge>
          <Button
            size="sm"
            type="button"
            variant="outline"
            v-if="selectedTermAssetState.remaining > 0"
            @click="explorer.toggleTermAssets(selectedTermAssetState.node, true)">
            Load {{ selectedTermAssetState.remaining }} more
          </Button>
        </div>

        <div class="flex max-w-full flex-wrap items-center gap-2 rounded-md border bg-background/95 p-2 shadow-sm backdrop-blur">
          <Tabs :model-value="explorer.explorationMode.value === 'data' ? 'data' : 'model'" @update:model-value="setExplorationMode">
            <TabsList>
              <TabsTrigger value="model">
                <GitBranchIcon class="size-4" />
                模型
              </TabsTrigger>
              <TabsTrigger value="data">
                <DatabaseIcon class="size-4" />
                数据
              </TabsTrigger>
            </TabsList>
          </Tabs>

          <div class="relative w-56 max-w-[45vw]">
            <SearchIcon class="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input class="pl-8" placeholder="搜索图内节点或关系" v-model="searchInput" />
          </div>

          <OntologyExportMenu :rdf-enabled="explorer.rdfEnabled.value" @export-png="exportPng" @export-svg="exportSvg" />
          <OntologyGraphSettings :settings="explorer.settings" @update:settings="explorer.setSettings" />
        </div>
      </div>

      <OntologyGraphControls
        :loading="explorer.loading.value"
        @fit-view="fitGraphView"
        @refresh="explorer.refresh"
        @zoom-in="zoomGraphIn"
        @zoom-out="zoomGraphOut" />
    </div>

    <OntologyEntityDrawer
      :graph-data="graphDataToShow"
      :node="explorer.selectedNode.value"
      :open="Boolean(explorer.selectedNode.value)"
      @saved="handleEntitySaved"
      @update:open="!$event && explorer.selectNode(null)" />
  </div>
</template>
