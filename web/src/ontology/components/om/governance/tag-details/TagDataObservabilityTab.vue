<script lang="ts" setup>
import { computed } from "vue";

import type { Tag } from "@/ontology/api/om";
import DataQualitySummary from "@/ontology/components/om/observability/data-quality/DataQualitySummary.vue";
import {
  buildTagDataQualityFilters,
  tagDataQualityFilterKey,
  tagDisplayName,
  tagFqn,
} from "./tag-detail-types";

const props = defineProps<{
  tag: Tag;
}>();

const fixedFilters = computed(() => buildTagDataQualityFilters(props.tag));
const fixedFilterLabel = computed(() => {
  const labels = {
    certification: "认证",
    tags: "标签",
    tier: "分级",
  };
  return `${labels[tagDataQualityFilterKey(props.tag)]}：${tagFqn(props.tag) || tagDisplayName(props.tag)}`;
});

void DataQualitySummary;
void fixedFilters;
void fixedFilterLabel;
</script>

<template>
  <section class="min-h-0 flex-1 overflow-y-auto p-4 border rounded-lg">
    <DataQualitySummary :fixed-filter-label="fixedFilterLabel" :fixed-filters="fixedFilters" :show-fixed-filter="false" />
  </section>
</template>
