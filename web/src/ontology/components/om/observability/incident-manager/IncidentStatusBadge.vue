<script lang="ts" setup>
import { Badge } from "@/components/ui/badge";
import type { TestCaseResolutionStatusType } from "@/ontology/api/om";
import { getIncidentStatusLabel } from "./incident-manager-utils";

const props = defineProps<{
  status?: TestCaseResolutionStatusType;
}>();

function statusClass(status?: TestCaseResolutionStatusType) {
  switch (status) {
    case "New":
      return "border-sky-200 bg-sky-50 text-sky-700";
    case "Ack":
      return "border-amber-200 bg-amber-50 text-amber-700";
    case "Assigned":
      return "border-violet-200 bg-violet-50 text-violet-700";
    case "Resolved":
      return "border-emerald-200 bg-emerald-50 text-emerald-700";
    default:
      return "border-muted bg-muted text-muted-foreground";
  }
}
</script>

<template>
  <Badge variant="outline" :class="['h-6 rounded-md px-2', statusClass(props.status)]">
    {{ getIncidentStatusLabel(props.status) }}
  </Badge>
</template>
