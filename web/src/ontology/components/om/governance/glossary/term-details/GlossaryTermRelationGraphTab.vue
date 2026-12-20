<script lang="ts" setup>
import OntologyExplorer from "@/ontology/components/om/governance/ontology/OntologyExplorer.vue";

defineProps<{
  glossaryId?: string;
  termId?: string;
}>();

void OntologyExplorer;
</script>

<template>
  <section class="h-[calc(100dvh-14.5rem)] min-h-96 overflow-hidden">
    <div
      class="flex h-full items-center justify-center rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground"
      v-if="!termId || !glossaryId">
      术语 ID 或所属术语表 ID 缺失，无法加载关系图谱。
    </div>
    <OntologyExplorer scope="term" v-else :key="termId" :entity-id="termId" :hide-header="true" :term-glossary-id="glossaryId" />
  </section>
</template>
