<script lang="ts" setup>
import { RotateCcwIcon } from "lucide-vue-next";
import { computed } from "vue";
import { Select } from "@/components";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import type { Glossary, GlossaryTermRelationType } from "@/ontology/api/om";
import OntologyMultiSelect from "./OntologyMultiSelect.vue";
import type { GraphFilters, GraphViewMode } from "./types";

const props = defineProps<{
  filters: GraphFilters;
  glossaries: Glossary[];
  hasMoreTerms: boolean;
  isLoading?: boolean;
  isLoadingMore?: boolean;
  loadedTermCount: number;
  relationTypes: GlossaryTermRelationType[];
  totalTermCount: number;
}>();

const emit = defineEmits<{
  clear: [];
  loadMore: [];
  "update:filters": [filters: Partial<GraphFilters>];
}>();

const viewModeOptions: Array<{ label: string; value: GraphViewMode }> = [
  { label: "概览", value: "overview" },
  { label: "层级", value: "hierarchy" },
  { label: "跨术语表", value: "crossGlossary" },
];

const glossaryOptions = computed(() =>
  props.glossaries
    .filter((glossary) => glossary.id)
    .map((glossary) => ({
      description: glossary.description,
      id: glossary.id as string,
      label: glossary.displayName || glossary.name,
    }))
);

const relationOptions = computed(() =>
  props.relationTypes.map((relationType) => ({
    description: relationType.description,
    id: relationType.name,
    label: relationType.displayName || relationType.name,
  }))
);

function updateViewMode(value: string | number | null) {
  if (value === null) {
    return;
  }
  const viewMode = String(value) as GraphViewMode;
  emit("update:filters", { viewMode });
}
</script>

<template>
  <div class="flex shrink-0 flex-wrap items-center gap-2 border-b bg-background px-4 py-3">
    <Select
      placeholder="查看模式"
      trigger-class="h-9 w-32"
      :model-value="filters.viewMode"
      :options="viewModeOptions"
      :searchable="false"
      @update:model-value="updateViewMode" />

    <OntologyMultiSelect
      placeholder="术语表"
      :model-value="filters.glossaryIds"
      :options="glossaryOptions"
      @update:model-value="emit('update:filters', { glossaryIds: $event })" />

    <OntologyMultiSelect
      placeholder="关系类型"
      :model-value="filters.relationTypes"
      :options="relationOptions"
      @update:model-value="emit('update:filters', { relationTypes: $event })" />

    <label class="flex h-9 items-center gap-2 rounded-md border bg-background px-3 text-sm">
      <Switch
        :disabled="filters.viewMode === 'crossGlossary'"
        :model-value="filters.showIsolatedNodes"
        @update:model-value="emit('update:filters', { showIsolatedNodes: Boolean($event) })" />
      孤立节点
    </label>

    <div class="ml-auto flex items-center gap-2 text-sm text-muted-foreground">
      <span>{{ loadedTermCount }} / {{ totalTermCount || loadedTermCount }} 术语</span>
      <Button size="sm" type="button" variant="outline" v-if="hasMoreTerms" :disabled="isLoading || isLoadingMore" @click="emit('loadMore')">
        {{ isLoadingMore ? "加载中..." : "加载更多" }}
      </Button>
      <Button size="sm" type="button" variant="ghost" @click="emit('clear')">
        <RotateCcwIcon class="size-4" />
        清空
      </Button>
    </div>
  </div>
</template>
