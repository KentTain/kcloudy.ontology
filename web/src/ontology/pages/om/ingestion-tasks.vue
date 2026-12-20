<script lang="ts" setup>
import { computed } from "vue";

import PipelinesTable from "@/ontology/components/om/settings/services/PipelinesTable.vue";
import { resolveServicePermissions } from "@/ontology/components/om/settings/services/services-options";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

const userStore = useMetadataUserStore();
const permissions = computed(() => resolveServicePermissions(userStore.user));
</script>

<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5">
      <header class="flex shrink-0 flex-col gap-1">
        <h1 class="truncate text-xl font-semibold">采集任务</h1>
        <p class="max-w-3xl text-sm text-muted-foreground">跨数据源服务聚合查看全部采集任务的执行状态、调度与最近执行，失败任务可就地重试。</p>
      </header>
      <PipelinesTable :permissions="permissions" />
    </div>
  </main>
</template>
