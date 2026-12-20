<template>
  <OntologyPage
    contained
    description="创建不可变版本快照，检查差异与校验结果，审批后发布到应用生产图，并可对指定快照执行回滚；发布同时形成共享本体条目。"
    title="版本发布"
  >
    <OntologyReleasesPanel class="min-h-0 flex-1" />
  </OntologyPage>
</template>
<script lang="ts" setup>
import OntologyReleasesPanel from "@/ontology/components/om/governance/ontology/OntologyReleasesPanel.vue";
import OntologyPage from "@/ontology/components/ontology-console/OntologyPage.vue";

defineOptions({ name: "OntologyReleasesPage" });
</script>
