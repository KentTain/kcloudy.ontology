<script lang="ts" setup>
import { computed } from "vue";
import { useRoute } from "vue-router";

import MetricDetailPage from "@/ontology/components/om/governance/metrics/metric-details/MetricDetailPage.vue";

defineOptions({
  name: "MetricEntityDetailRoute",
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
  <MetricDetailPage :fqn="fqn" />
</template>
