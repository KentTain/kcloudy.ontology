<script lang="ts" setup>
import { computed } from "vue";
import { useRoute } from "vue-router";

import TopicDetailPage from "@/ontology/components/om/settings/services/messaging-service/TopicDetailPage.vue";

defineOptions({
  name: "TopicDetailRoute",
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
  <TopicDetailPage :fqn="fqn" />
</template>
