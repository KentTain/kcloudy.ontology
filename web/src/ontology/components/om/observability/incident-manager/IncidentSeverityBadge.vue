<script lang="ts" setup>
import { Badge } from "@/components/ui/badge";
import type { IncidentSeverity } from "@/ontology/api/om";
import { getSeverityLabel } from "./incident-manager-utils";

const props = defineProps<{
  severity?: IncidentSeverity;
}>();

function severityClass(severity?: IncidentSeverity) {
  switch (severity) {
    case "Severity1":
      return "border-red-200 bg-red-50 text-red-700";
    case "Severity2":
      return "border-orange-200 bg-orange-50 text-orange-700";
    case "Severity3":
      return "border-amber-200 bg-amber-50 text-amber-700";
    case "Severity4":
      return "border-blue-200 bg-blue-50 text-blue-700";
    case "Severity5":
      return "border-zinc-200 bg-zinc-50 text-zinc-700";
    default:
      return "border-muted bg-muted text-muted-foreground";
  }
}
</script>

<template>
  <Badge variant="outline" :class="['h-6 rounded-md px-2', severityClass(props.severity)]">
    {{ getSeverityLabel(props.severity) }}
  </Badge>
</template>
