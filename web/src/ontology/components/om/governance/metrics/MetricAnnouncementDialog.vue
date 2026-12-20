<script lang="ts" setup>
import { ref } from "vue";

import type { FeedThread, Metric } from "@/ontology/api/om";
import AnnouncementDialog from "@/ontology/components/om/announcement/AnnouncementDialog.vue";
import { metricDisplayName, metricFqn } from "./metric-utils";

const emit = defineEmits<{
  saved: [thread: FeedThread];
}>();

const dialogRef = ref<InstanceType<typeof AnnouncementDialog>>();

function metricContext(metric: Metric) {
  return {
    deleted: metric.deleted,
    fqn: metricFqn(metric),
    name: metricDisplayName(metric),
    type: "metric",
  };
}

function openCreateDialog(metric: Metric) {
  dialogRef.value?.openCreateDialog(metricContext(metric));
}

function openEditDialog(metric: Metric, thread: FeedThread) {
  dialogRef.value?.openEditDialog(metricContext(metric), thread);
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});
</script>

<template>
  <AnnouncementDialog ref="dialogRef" @saved="emit('saved', $event)" />
</template>
