<script lang="ts" setup>
import { computed, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";

import DatabaseDetailPage from "@/ontology/components/om/settings/services/database-service/database-details/DatabaseDetailPage.vue";

defineOptions({
  name: "DatabaseEntityDetailRoute",
});

const route = useRoute();
const router = useRouter();
const fqn = computed(() => decodeRouteParam(route.params.fqn));

function decodeRouteParam(value: unknown) {
  const raw = Array.isArray(value) ? value.join("/") : String(value ?? "");
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

// 旧整页深链兼容：重定向连接库左树形态（?node=database::{fqn}）
onMounted(() => {
  void router.replace({
    path: "/ontology/connections",
    query: { type: "databases", node: `database::${fqn.value}` },
  });
});
</script>

<template>
  <DatabaseDetailPage :fqn="fqn" />
</template>
