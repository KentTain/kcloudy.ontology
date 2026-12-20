<script lang="ts" setup>
import { onMounted } from "vue";
import { useRouter } from "vue-router";

const router = useRouter();

onMounted(() => {
  router.replace("/ontology/data-insights/data-assets");
});
</script>

<template>
  <div class="h-full bg-muted/20"></div>
</template>
