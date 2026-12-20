<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { DatabaseDetailPermissions, DatabaseDetailTab } from "./database-detail-types";
import { DATABASE_DETAIL_TABS } from "./database-detail-types";

const props = defineProps<{
  feedCount?: number;
  modelValue: DatabaseDetailTab;
  permissions: DatabaseDetailPermissions;
  schemaCount?: number;
}>();

defineEmits<{
  "update:modelValue": [value: DatabaseDetailTab];
}>();

const visibleTabs = computed(() =>
  DATABASE_DETAIL_TABS.filter(
    (tab) => tab.value !== "custom_properties" || props.permissions.ViewCustomFields
  )
);

function tabCount(value: DatabaseDetailTab) {
  if (value === "schemas") {
    return props.schemaCount;
  }
  if (value === "activity_feed") {
    return props.feedCount;
  }
  return undefined;
}
</script>

<template>
  <Tabs
    class="flex min-h-0 flex-1 flex-col gap-0"
    :model-value="modelValue"
    @update:model-value="(value) => $emit('update:modelValue', value as DatabaseDetailTab)">
    <TabsList class="h-auto w-fit max-w-full flex-wrap">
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
