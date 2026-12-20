<script lang="ts" setup>
import { computed } from "vue";
import { useRoute } from "vue-router";

import MlModelDetailPage from "@/ontology/components/om/settings/services/ml-model-service/MlModelDetailPage.vue";

defineOptions({
  name: "MlModelDetailRoute",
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
  <MlModelDetailPage :fqn="fqn" />
</template>
