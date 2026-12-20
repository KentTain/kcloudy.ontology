<script lang="ts" setup>
import { computed } from "vue";

import DataQualitySummary from "@/ontology/components/om/observability/data-quality/DataQualitySummary.vue";
import { buildGlossaryTermDataQualityFilters, termDisplayName } from "./glossary-term-detail-types";

const props = defineProps<{
  termFqn: string;
  termName?: string;
}>();

const fixedFilters = computed(() => buildGlossaryTermDataQualityFilters(props.termFqn));
const fixedFilterLabel = computed(() => `术语：${props.termFqn || props.termName || "--"}`);

void [DataQualitySummary, fixedFilterLabel, fixedFilters, termDisplayName];
</script>

<template>
  <section class="min-h-0 flex-1 overflow-y-auto p-4 border rounded-lg">
    <DataQualitySummary :fixed-filter-label="fixedFilterLabel" :fixed-filters="fixedFilters" :hidden-filters="['glossaryTerms']" :show-fixed-filter="false" />
  </section>
</template>
