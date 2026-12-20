<script lang="ts" setup>
import { computed } from "vue";

import type { Metric } from "@/ontology/api/om";
import AnnouncementDrawer from "@/ontology/components/om/announcement/AnnouncementDrawer.vue";
import { metricDisplayName, metricFqn } from "./metric-utils";

const props = defineProps<{
  metric?: Metric;
  open: boolean;
}>();

const emit = defineEmits<{
  "update:open": [open: boolean];
}>();

const selectedMetricFqn = computed(() => metricFqn(props.metric));
const selectedMetricName = computed(() => metricDisplayName(props.metric));
const canManageAnnouncement = computed(() =>
  Boolean(props.metric && !props.metric.deleted && selectedMetricFqn.value)
);
</script>

<template>
  <AnnouncementDrawer
    entity-type="metric"
    :can-create="canManageAnnouncement"
    :can-delete="canManageAnnouncement"
    :can-edit="canManageAnnouncement"
    :entity-deleted="metric?.deleted"
    :entity-fqn="selectedMetricFqn"
    :entity-name="selectedMetricName"
    :open="open"
    @update:open="emit('update:open', $event)" />
</template>
