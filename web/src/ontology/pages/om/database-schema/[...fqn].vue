<script lang="ts" setup>
import { computed, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";

import DatabaseSchemaDetailPage from "@/ontology/components/om/settings/services/database-service/database-schema-details/DatabaseSchemaDetailPage.vue";

defineOptions({
  name: "DatabaseSchemaEntityDetailRoute",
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

// 旧整页深链兼容：重定向连接库左树形态（?node=databaseSchema::{fqn}）
onMounted(() => {
  void router.replace({
    path: "/ontology/connections",
    query: { type: "databases", node: `databaseSchema::${fqn.value}` },
  });
});
</script>

<template>
  <DatabaseSchemaDetailPage :fqn="fqn" />
</template>
