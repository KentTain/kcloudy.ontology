<script lang="ts" setup>
import { computed } from "vue";
import { useRoute } from "vue-router";

import DashboardDetailPage from "@/ontology/components/om/settings/services/dashboard-service/DashboardDetailPage.vue";

defineOptions({
  name: "DashboardDetailRoute",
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
  <DashboardDetailPage :fqn="fqn" />
</template>
