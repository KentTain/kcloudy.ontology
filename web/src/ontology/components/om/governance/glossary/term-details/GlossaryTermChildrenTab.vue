<script lang="ts" setup>
import { ref } from "vue";

import type { Glossary, GlossaryTerm } from "@/ontology/api/om";
import GlossaryTermsTable from "../GlossaryTermsTable.vue";

defineProps<{
  glossary: Glossary;
  term: GlossaryTerm;
}>();

const emit = defineEmits<{
  add: [parent: GlossaryTerm];
  delete: [term: GlossaryTerm];
  edit: [term: GlossaryTerm];
  rootCountChange: [count: number];
}>();

const tableRef = ref<InstanceType<typeof GlossaryTermsTable>>();

defineExpose({
  applyChildTermSaved: (parent: GlossaryTerm, term: GlossaryTerm) =>
    tableRef.value?.applyChildTermSaved(parent, term),
  applyTermDeleted: (term: GlossaryTerm) => tableRef.value?.applyTermDeleted(term),
  applyTermSaved: (term: GlossaryTerm) => tableRef.value?.applyTermSaved(term),
  refresh: (firstPage = true) => tableRef.value?.refresh(firstPage),
});

void [GlossaryTermsTable, emit, tableRef];
</script>

<template>
  <section class="flex h-[calc(100dvh-14.5rem)] min-h-96 flex-col overflow-hidden bg-background">
    <GlossaryTermsTable
      class="px-0! pb-0!"
      ref="tableRef"
      :glossary="glossary"
      :root-term="term"
      @add="emit('add', $event)"
      @delete="emit('delete', $event)"
      @edit="emit('edit', $event)"
      @root-count-change="emit('rootCountChange', $event)" />
  </section>
</template>
