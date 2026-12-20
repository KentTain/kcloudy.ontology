<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type {
  DataProductDetailPermissions,
  DataProductDetailTab,
} from "./data-product-detail-types";
import { visibleDataProductDetailTabs } from "./data-product-detail-types";

const props = defineProps<{
  assetCount?: number;
  feedCount?: number;
  inputPortsCount?: number;
  modelValue: DataProductDetailTab;
  outputPortsCount?: number;
  permissions: DataProductDetailPermissions;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: DataProductDetailTab];
}>();

const visibleTabs = computed(() => visibleDataProductDetailTabs(props.permissions));

function tabCount(value: DataProductDetailTab) {
  switch (value) {
    case "activity-feed":
      return props.feedCount;
    case "assets":
      return props.assetCount;
    case "input-output-ports":
      return props.inputPortsCount !== undefined || props.outputPortsCount !== undefined
        ? (props.inputPortsCount ?? 0) + (props.outputPortsCount ?? 0)
        : undefined;
    default:
      return undefined;
  }
}

void [Badge, Tabs, TabsContent, TabsList, TabsTrigger, emit, tabCount, visibleTabs];
</script>

<template>
  <Tabs class="flex min-h-0 flex-1 flex-col gap-0" :model-value="modelValue" @update:model-value="emit('update:modelValue', $event as DataProductDetailTab)">
    <TabsList class="w-fit max-w-full min-w-0 overflow-x-auto overflow-y-clip">
      <TabsTrigger v-for="tab in visibleTabs" :key="tab.value" :value="tab.value">
        {{ tab.label }}
        <Badge class="h-4.5 min-w-4.5 rounded-sm px-1.25" variant="default" v-if="tabCount(tab.value) !== undefined">
          {{ tabCount(tab.value) }}
        </Badge>
      </TabsTrigger>
    </TabsList>
    <div class="min-h-0 flex-1 pt-4">
      <TabsContent class="mt-0 min-h-0" v-for="tab in visibleTabs" :key="tab.value" :value="tab.value">
        <slot :name="tab.value" />
      </TabsContent>
    </div>
  </Tabs>
</template>
