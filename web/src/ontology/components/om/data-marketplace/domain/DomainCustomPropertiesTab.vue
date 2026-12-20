<script lang="ts" setup>
import { computed } from "vue";

import type { Domain } from "@/ontology/api/om";
import EntityCustomPropertiesTab from "@/ontology/components/om/settings/services/common/custom-properties/EntityCustomPropertiesTab.vue";

const props = withDefaults(
  defineProps<{
    domain: Domain;
    hasPermission?: boolean;
    mode?: "split" | "standalone";
  }>(),
  {
    hasPermission: true,
  }
);

defineEmits<{
  updated: [extension: Record<string, unknown> | undefined];
}>();

const rootClass = computed(() => [
  "h-full overflow-auto",
  props.mode === "standalone" ? "px-0" : "px-4",
]);
</script>

<template>
  <div :class="rootClass">
    <EntityCustomPropertiesTab
      entity-type="domain"
      :entity="domain"
      :has-edit-access="false"
      :has-permission="hasPermission"
      @updated="$emit('updated', $event)" />
  </div>
</template>
