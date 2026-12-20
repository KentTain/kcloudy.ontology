<script lang="ts" setup>
import type { GlossaryTerm } from "@/ontology/api/om";
import EntityCustomPropertiesTab from "@/ontology/components/om/settings/services/common/custom-properties/EntityCustomPropertiesTab.vue";

defineProps<{
  hasPermission: boolean;
  term: GlossaryTerm;
}>();

defineEmits<{
  updated: [extension: Record<string, unknown> | undefined];
}>();

void EntityCustomPropertiesTab;
</script>

<template>
  <EntityCustomPropertiesTab
    entity-type="glossaryTerm"
    :entity="term"
    :has-edit-access="false"
    :has-permission="hasPermission"
    @updated="$emit('updated', $event)" />
</template>
