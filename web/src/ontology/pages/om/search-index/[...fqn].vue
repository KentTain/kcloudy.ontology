<script lang="ts" setup>
import { computed } from "vue";
import { useRoute } from "vue-router";

import SearchIndexDetailPage from "@/ontology/components/om/settings/services/search-service/SearchIndexDetailPage.vue";

defineOptions({
  name: "SearchIndexDetailRoute",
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
  <SearchIndexDetailPage :fqn="fqn" />
</template>
