<template>
  <OntologyPage
    contained
    description="按名称、描述与实体类型搜索语义实体，查找两个实体之间的关系路径，并查看断言/推理三元组及证据链。"
    title="语义服务"
  >
    <Tabs v-model="tab" class="flex min-h-0 flex-1 flex-col overflow-hidden">
      <TabsList class="shrink-0" aria-label="语义查询分区">
        <TabsTrigger value="search">语义搜索</TabsTrigger>
        <TabsTrigger value="relationship">关系路径</TabsTrigger>
        <TabsTrigger value="explain">证据链</TabsTrigger>
      </TabsList>
      <TabsContent class="min-h-0 flex-1 overflow-y-auto" value="search">
        <SemanticQueryPanel class="min-h-0 flex-1" />
      </TabsContent>
      <TabsContent class="min-h-0 flex-1 overflow-y-auto" value="relationship">
        <RelationshipPathPanel class="min-h-0 flex-1" />
      </TabsContent>
      <TabsContent class="min-h-0 flex-1 overflow-y-auto" value="explain">
        <EntityExplainPanel class="min-h-0 flex-1" />
      </TabsContent>
    </Tabs>
  </OntologyPage>
</template>
<script lang="ts" setup>
import { ref } from "vue";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components";
import EntityExplainPanel from "@/ontology/components/governance/EntityExplainPanel.vue";
import RelationshipPathPanel from "@/ontology/components/governance/RelationshipPathPanel.vue";
import SemanticQueryPanel from "@/ontology/components/governance/SemanticQueryPanel.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";

defineOptions({ name: "OntologySemanticPage" });
const tab = ref("search");
</script>
