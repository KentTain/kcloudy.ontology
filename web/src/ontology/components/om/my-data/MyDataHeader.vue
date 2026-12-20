<script lang="ts" setup>
import { HistoryIcon } from "lucide-vue-next";
import { computed, ref } from "vue";
import { Button } from "@/components/ui/button";
import type { Domain } from "@/ontology/api/om";
import DomainSelector from "./DomainSelector.vue";
import HistoryDialog from "./HistoryDialog.vue";
import MyDataSearchBox from "./MyDataSearchBox.vue";
import { getDomainFqn } from "./my-data-utils";

const props = defineProps<{
  domain?: Domain;
}>();

const emit = defineEmits<{
  "update:domain": [value: Domain | undefined];
}>();

const historyOpen = ref(false);
const selectedDomainFqn = computed(() => getDomainFqn(props.domain));
</script>

<template>
  <header class="flex shrink-0 flex-col gap-4 border p-5 bg-background rounded-lg">
    <div class="flex flex-col gap-3 md:flex-row md:items-end md:justify-between ">
      <div class="min-w-0 space-y-1">
        <h1 class="truncate text-xl font-semibold tracking-normal">数据概览</h1>
        <p class="max-w-3xl text-sm text-muted-foreground">查看近期活动、数据资产、治理目标和关注内容概览。</p>
      </div>
    </div>

    <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
      <MyDataSearchBox class="min-w-0 flex-1" :domain-fqn="selectedDomainFqn" />
      <DomainSelector :model-value="domain" @update:model-value="emit('update:domain', $event)" />
      <Button class="h-10 shrink-0 gap-2" type="button" variant="outline" @click="historyOpen = true">
        <HistoryIcon class="size-4" />
        历史记录
      </Button>
    </div>

    <HistoryDialog v-model:open="historyOpen" />
  </header>
</template>
