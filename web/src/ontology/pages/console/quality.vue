<template>
  <OntologyPage
    contained
    description="在导入或发布前检查 RDF/OWL 结构与一致性、SHACL 数据质量，查看本次报告与校验历史；RDFS/OWL RL 推理在此执行。"
    title="质量与合规"
  >
    <CompliancePanel class="min-h-0 flex-1" />
  </OntologyPage>
</template>
<script lang="ts" setup>
import CompliancePanel from "@/ontology/components/governance/CompliancePanel.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";

defineOptions({ name: "OntologyQualityPage" });
</script>
