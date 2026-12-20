<template>
  <OntologyPage
    contained
    description="建立类与数据/对象属性，检查继承与域/范围关联，并在语义关系图中查看所选类的父类、子类、属性与实例。"
    title="可视化建模（TBox）"
  >
    <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden">
      <div class="flex shrink-0 flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-2">
          <span class="text-sm text-muted-foreground">图谱范围</span>
          <Tabs v-model="scope" class="w-auto">
            <TabsList aria-label="图谱范围">
              <TabsTrigger value="application">应用及引用共享类</TabsTrigger>
              <TabsTrigger value="workspace">仅应用模型</TabsTrigger>
              <TabsTrigger value="all">应用及全部共享词表</TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
        <div class="flex items-center gap-2">
          <Tabs v-model="mode" class="w-auto">
            <TabsList aria-label="图模式">
              <TabsTrigger value="model">模型模式</TabsTrigger>
              <TabsTrigger value="data">数据模式</TabsTrigger>
            </TabsList>
          </Tabs>
          <Button variant="outline" size="sm" :disabled="stats.loading.value" @click="refreshStats">
            <RefreshCwIcon class="size-4" :class="{ 'animate-spin': stats.loading.value }" />刷新统计
          </Button>
        </div>
      </div>
      <p class="shrink-0 text-xs text-muted-foreground" role="status" v-if="scope !== 'workspace'">
        「应用及引用共享类」按引用闭包纳入共享类/属性；「应用及全部共享词表」纳入全部租户共享条目。
      </p>
      <!-- 语义关系图（G6 主图，双中心遗留项①接线：应用图投影 → OntologyGraphData） -->
      <div class="flex min-h-0 flex-[3] flex-col overflow-hidden">
        <WorkspaceModelGraph :application="application" :mode="mode" :scope="scope" class="min-h-0 flex-1" />
      </div>
      <!-- 应用图统计 -->
      <div aria-label="应用图统计" class="grid shrink-0 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <StatCard
          v-for="item in statCards"
          :key="item.label"
          :label="item.label"
          :value="stats.error.value ? '加载失败' : (item.value ?? 0)"
          :loading="stats.loading.value"
          :accent="item.accent"
        />
      </div>
      <!-- 类/属性列表与编辑（TBox CRUD 面板，经 wsPath 走当前应用工作区图） -->
      <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
        <TBoxModelPanel class="min-h-0 flex-1" />
      </div>
    </div>
  </OntologyPage>
</template>
<script lang="ts" setup>
import { RefreshCwIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";

import { Button, StatCard, type StatCardAccent, Tabs, TabsList, TabsTrigger } from "@/components";
import { getApplicationGraph } from "@/ontology/api/governance/workspaceApplications";
import TBoxModelPanel from "@/ontology/components/om/governance/ontology/TBoxModelPanel.vue";
import WorkspaceModelGraph from "@/ontology/components/ontology-console/modeling/WorkspaceModelGraph.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";
import { useOntologyWorkspace } from "@/ontology/components/ontology-console/use-ontology-workspace";

defineOptions({ name: "OntologyModelingPage" });
const { application } = useOntologyWorkspace();
const scope = ref("application");
const mode = ref<"model" | "data">("model");
const stats = useGraphStats();

function useGraphStats() {
  const loading = ref(false);
  const error = ref("");
  const stats = ref<Record<string, number>>({});
  async function load(): Promise<void> {
    if (!application.value) return;
    loading.value = true;
    error.value = "";
    try {
      const response = await getApplicationGraph(application.value, {
        mode: mode.value,
        scope: scope.value,
      });
      stats.value = response.graph.stats;
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : String(cause);
    } finally {
      loading.value = false;
    }
  }
  watch([application, mode, scope], load, { immediate: true });
  return { loading, error, stats, load };
}

function refreshStats(): void {
  void stats.load();
}

const statCards = computed<{ accent?: StatCardAccent; label: string; value?: number }[]>(() => [
  { accent: "blue", label: "应用类", value: stats.stats.value.classes },
  { accent: "green", label: "应用属性", value: stats.stats.value.properties },
  { accent: "purple", label: "应用实例", value: stats.stats.value.individuals },
  { accent: "orange", label: "可见节点", value: stats.stats.value.nodes },
  { accent: "teal", label: "语义关系", value: stats.stats.value.edges },
  { label: "孤立节点", value: undefined },
]);
</script>
