<script lang="ts" setup>
import { computed, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

import TagDetailPage from "@/ontology/components/om/governance/tag-details/TagDetailPage.vue";
import {
  parseTagDetailRouteParam,
  tagDetailPath,
} from "@/ontology/components/om/governance/tag-details/tag-detail-types";

const route = useRoute();
const router = useRouter();
const parsedRoute = computed(() => parseTagDetailRouteParam(route.params.fqn));

watch(
  parsedRoute,
  (value) => {
    if (value.hasUnknownTab && value.fqn) {
      void router.replace({
        path: tagDetailPath(value.fqn),
        query: route.query,
      });
    }
  },
  { immediate: true }
);

void TagDetailPage;
</script>

<template>
  <TagDetailPage :fqn="parsedRoute.fqn" :tab="parsedRoute.tab" />
</template>
