<template>
  <OntologyPage
    contained
    description="从真实元数据表列或手工字段生成本体属性候选，查看评分与证据，人工确认保存映射并驱动实例生成。"
    title="映射与推荐"
  >
    <SemanticMappingPanel class="min-h-0 flex-1" :columns="sourceColumns" :table-fqn="sourceFqn" />
  </OntologyPage>
</template>
<script lang="ts" setup>
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";

import { metadataClient, type TableColumn } from "@/ontology/api/om";

import SemanticMappingPanel from "@/ontology/components/om/governance/ontology/SemanticMappingPanel.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";

defineOptions({ name: "OntologyMappingsPage" });

const route = useRoute();
// 表详情「前往映射与推荐」深链：source=表 FQN，传面板按前缀过滤；无 query 时缺省 → 全景模式
const sourceFqn = computed(() => {
  const value = route.query.source;
  const raw = Array.isArray(value) ? value[0] : value;
  return raw ? String(raw) : undefined;
});

// deep link 场景按源表拉列结构（面板推荐按钮依赖 columns 非空；表详情嵌入场景由宿主传入）
const sourceColumns = ref<TableColumn[]>([]);
watch(
  sourceFqn,
  async (fqn) => {
    sourceColumns.value = [];
    if (!fqn) return;
    try {
      const response = await metadataClient.api.table.listColumnsPaged({
        fields: "name,displayName,description,dataType",
        limit: 500,
        tableFqn: fqn,
      });
      sourceColumns.value = response.data;
    } catch {
      sourceColumns.value = [];
    }
  },
  { immediate: true }
);
</script>
