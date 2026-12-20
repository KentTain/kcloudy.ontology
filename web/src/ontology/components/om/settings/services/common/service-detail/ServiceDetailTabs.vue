<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  type ServiceAssetTab,
  type ServiceDetailTab,
  serviceDetailTabs,
} from "./service-detail-utils";

const props = withDefaults(
  defineProps<{
    agentsCount?: number;
    apiCollectionsCount?: number;
    assetCount?: number;
    assetLabel?: string;
    assetTab?: ServiceAssetTab;
    databasesCount?: number;
    modelValue: ServiceDetailTab;
    showAgents: boolean;
    showConnection: boolean;
  }>(),
  {
    assetLabel: undefined,
    assetTab: "databases",
  }
);

defineEmits<{
  "update:modelValue": [value: string];
}>();

const visibleTabs = computed(() =>
  serviceDetailTabs(props.assetTab, props.assetLabel).filter((tab) => {
    if (tab.value === "agents") {
      return props.showAgents;
    }
    if (tab.value === "connection") {
      return props.showConnection;
    }
    return true;
  })
);

function tabCount(value: ServiceDetailTab) {
  if (value === "databases" || value === "apiCollections") {
    return value === "apiCollections" ? props.apiCollectionsCount : props.databasesCount;
  }
  if (value === "agents") {
    return props.agentsCount;
  }
  if (value === props.assetTab) {
    return props.assetCount;
  }
  return undefined;
}
</script>

<template>
  <Tabs class="flex min-h-0 flex-1 flex-col gap-0" :model-value="modelValue" @update:model-value="(value) => $emit('update:modelValue', String(value))">
    <TabsList class="w-fit max-w-full flex-wrap">
      <TabsTrigger v-for="tab in visibleTabs" :key="tab.value" :value="tab.value">
        {{ tab.label }}
        <Badge class="h-4.5 min-w-4.5 rounded-sm px-1.25" variant="default" v-if="tabCount(tab.value) !== undefined">
          {{ tabCount(tab.value) }}
        </Badge>
      </TabsTrigger>
    </TabsList>
    <div class="min-h-0 flex-1 overflow-y-auto pt-4">
      <TabsContent class="mt-0 flex h-full min-h-0 flex-col" v-for="tab in visibleTabs" :key="tab.value" :value="tab.value">
        <slot :name="tab.value" />
      </TabsContent>
    </div>
  </Tabs>
</template>
