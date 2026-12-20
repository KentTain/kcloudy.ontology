<script lang="ts" setup>
import { computed, ref } from "vue";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useUserStore } from "@/framework/stores";
import OntologyExplorer from "@/ontology/components/om/governance/ontology/OntologyExplorer.vue";
import OntologyFilesPanel from "@/ontology/components/om/governance/ontology/OntologyFilesPanel.vue";
import OntologyReleasesPanel from "@/ontology/components/om/governance/ontology/OntologyReleasesPanel.vue";
import SkosConceptPanel from "@/ontology/components/om/governance/ontology/SkosConceptPanel.vue";
import TBoxModelPanel from "@/ontology/components/om/governance/ontology/TBoxModelPanel.vue";
import type { OntologyStats } from "@/ontology/components/om/governance/ontology/types";

defineOptions({
  name: "OntologyPage",
});

const userStore = useUserStore();
const canViewModel = computed(() => userStore.hasPermission("ontology:model:read"));
const canViewSkos = computed(() => userStore.hasPermission("ontology:skos:read"));
const canViewArtifact = computed(() => userStore.hasPermission("ontology:artifact:read"));
const canViewRelease = computed(() => userStore.hasPermission("ontology:release:read"));

const activeTab = ref("graph");

const stats = ref<OntologyStats | null>(null);
const statsItems = computed(() => {
  if (!stats.value) {
    return [];
  }
  return [
    { label: "术语", value: stats.value.termCount },
    { label: "指标", value: stats.value.metricCount },
    { label: "关系", value: stats.value.relationCount },
    {
      label: stats.value.source === "rdf" ? "孤立节点 (RDF)" : "孤立节点",
      value: stats.value.isolatedCount,
    },
  ];
});
</script>

<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5">
      <header class="flex shrink-0 items-end justify-between gap-3">
        <div class="min-w-0 space-y-1">
          <h1 class="truncate text-xl font-semibold tracking-normal">本体建模</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">浏览业务术语、术语、指标和数据资产之间的语义关系。</p>
        </div>

        <div class="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap sm:items-center">
          <template v-if="statsItems.length">
            <div class="rounded-md border bg-background px-3 py-1 flex items-center justify-center" v-for="item in statsItems" :key="item.label">
              <p class="text-sm text-muted-foreground">{{ item.label }}：</p>
              <p class="text-sm font-semibold leading-none">{{ item.value }}</p>
            </div>
          </template>
          <template v-else>
            <Skeleton class="h-12 w-full sm:w-24" v-for="index in 4" :key="index" />
          </template>
        </div>
      </header>

      <Tabs v-model="activeTab" class="flex min-h-0 flex-1 flex-col gap-3">
        <TabsList class="shrink-0" data-testid="ontology-page-tabs">
          <TabsTrigger value="graph" data-testid="ontology-tab-graph">图谱</TabsTrigger>
          <TabsTrigger v-if="canViewModel" value="tbox" data-testid="ontology-tab-tbox">TBox 建模</TabsTrigger>
          <TabsTrigger v-if="canViewSkos" value="skos" data-testid="ontology-tab-skos">SKOS 概念</TabsTrigger>
          <TabsTrigger v-if="canViewArtifact" value="files" data-testid="ontology-tab-files">文件库</TabsTrigger>
          <TabsTrigger v-if="canViewRelease" value="release" data-testid="ontology-tab-release">发布</TabsTrigger>
        </TabsList>

        <TabsContent class="min-h-0 flex-1 overflow-hidden" value="graph">
          <OntologyExplorer @stats-change="stats = $event" />
        </TabsContent>
        <TabsContent v-if="canViewModel" class="min-h-0 flex-1 overflow-hidden" value="tbox">
          <TBoxModelPanel />
        </TabsContent>
        <TabsContent v-if="canViewSkos" class="min-h-0 flex-1 overflow-hidden" value="skos">
          <SkosConceptPanel />
        </TabsContent>
        <TabsContent v-if="canViewArtifact" class="min-h-0 flex-1 overflow-hidden" value="files">
          <OntologyFilesPanel />
        </TabsContent>
        <TabsContent v-if="canViewRelease" class="min-h-0 flex-1 overflow-hidden" value="release">
          <OntologyReleasesPanel />
        </TabsContent>
      </Tabs>
    </div>
  </main>
</template>
