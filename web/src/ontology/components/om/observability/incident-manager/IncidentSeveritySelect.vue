<script lang="ts" setup>
import { Loader2Icon } from "lucide-vue-next";
import { computed, ref } from "vue";
import { toast } from "vue-sonner";
import { Select } from "@/components";
import {
  type IncidentSeverity,
  metadataClient,
  type TestCaseResolutionStatus,
} from "@/ontology/api/om";
import { incidentSeverityOptions } from "./incident-manager-utils";

const props = defineProps<{
  disabled?: boolean;
  incident: TestCaseResolutionStatus;
}>();

const emit = defineEmits<{
  updated: [incident: TestCaseResolutionStatus];
}>();

const loading = ref(false);
const selectedSeverity = computed(() => props.incident.severity ?? "none");
const options = [{ label: "无严重程度", value: "none" }, ...incidentSeverityOptions];

async function onSeverityChange(value: string | number | null) {
  if (props.disabled || loading.value) {
    return;
  }

  const nextSeverity = value === "none" ? undefined : (value as IncidentSeverity);
  if (nextSeverity === props.incident.severity) {
    return;
  }

  loading.value = true;
  try {
    const updated = await metadataClient.api.incidentManager.updateIncidentSeverity(
      props.incident,
      nextSeverity
    );
    emit("updated", updated);
    toast.success("严重程度已更新");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "严重程度更新失败");
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="flex min-w-0 items-center gap-2">
    <Select
      class="w-36"
      placeholder="严重程度"
      trigger-class="h-8 w-36"
      :disabled="disabled || loading"
      :model-value="selectedSeverity"
      :options="options"
      :searchable="false"
      @update:model-value="onSeverityChange" />
    <Loader2Icon class="size-4 shrink-0 animate-spin text-muted-foreground" v-if="loading" />
  </div>
</template>
