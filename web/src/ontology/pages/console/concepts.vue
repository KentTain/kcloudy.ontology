<template>
  <OntologyPage
    contained
    description="管理业务词汇的概念体系与 SKOS 概念，或把 OpenMetadata 术语导入当前应用（稳定 FQN 身份，同批父术语写 broader）。"
    title="SKOS 概念"
  >
    <SkosConceptPanel class="min-h-0 flex-1" />
  </OntologyPage>
</template>
<script lang="ts" setup>
import SkosConceptPanel from "@/ontology/components/om/governance/ontology/SkosConceptPanel.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";

defineOptions({ name: "OntologyConceptsPage" });
</script>
