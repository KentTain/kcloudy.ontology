<script lang="ts" setup>
import { GitForkIcon } from "lucide-vue-next";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import type { Glossary } from "@/ontology/api/om";
import OntologyExplorer from "@/ontology/components/om/governance/ontology/OntologyExplorer.vue";

defineProps<{
  glossary?: Glossary;
}>();
</script>

<template>
  <div class="h-full min-h-0 p-4 pt-0">
    <OntologyExplorer scope="glossary" v-if="glossary?.id" :key="glossary.id" :glossary-id="glossary.id" />

    <div class="flex min-h-72 flex-1 items-center justify-center" v-else>
      <Empty class="max-w-md rounded-lg border border-dashed bg-background p-8 text-center">
        <EmptyHeader>
          <div class="mx-auto mb-3 flex size-11 items-center justify-center rounded-md bg-primary/10 text-primary">
            <GitForkIcon class="size-5" />
          </div>
          <EmptyTitle>暂无关系图谱</EmptyTitle>
          <EmptyDescription>请先选择一个业务术语，再查看术语层级、关联术语和资产关系。</EmptyDescription>
        </EmptyHeader>
      </Empty>
    </div>
  </div>
</template>
