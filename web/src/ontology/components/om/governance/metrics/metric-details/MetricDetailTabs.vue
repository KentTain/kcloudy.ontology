<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { MetricDetailPermissions, MetricDetailTab } from "./metric-detail-types";
import { METRIC_DETAIL_TABS } from "./metric-detail-types";

const props = defineProps<{
  feedCount?: number;
  modelValue: MetricDetailTab;
  permissions: MetricDetailPermissions;
}>();

defineEmits<{
  "update:modelValue": [value: MetricDetailTab];
}>();

const visibleTabs = computed(() =>
  METRIC_DETAIL_TABS.filter(
    (tab) => tab.value !== "custom_properties" || props.permissions.ViewCustomFields
  )
);

function tabCount(value: MetricDetailTab) {
  return value === "activity_feed" ? props.feedCount : undefined;
}
</script>

<template>
  <Tabs
    class="flex min-h-0 flex-1 flex-col gap-0"
    :model-value="modelValue"
    @update:model-value="(value) => $emit('update:modelValue', value as MetricDetailTab)">
    <TabsList class="w-fit max-w-full min-w-120 overflow-x-auto overflow-y-clip">
      <TabsTrigger v-for="tab in visibleTabs" :key="tab.value" :value="tab.value">
        {{ tab.label }}
        <Badge class="h-4.5 min-w-4.5 rounded-sm px-1.25" v-if="tabCount(tab.value) !== undefined">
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
