<script lang="ts" setup>
import { computed } from "vue";
import { useRoute } from "vue-router";

import DatabaseTableDetailPanel from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableDetailPanel.vue";

defineOptions({
  name: "DatabaseTableEntityDetailRoute",
});

const route = useRoute();
const fqn = computed(() => decodeRouteParam(route.params.fqn));

function decodeRouteParam(value: unknown) {
  const raw = Array.isArray(value) ? value.join("/") : String(value ?? "");
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}
</script>

<template>
  <DatabaseTableDetailPanel :fqn="fqn" />
</template>
