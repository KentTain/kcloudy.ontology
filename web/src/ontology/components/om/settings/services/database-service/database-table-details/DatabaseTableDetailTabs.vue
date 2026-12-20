<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  type DatabaseTableDetailPermissions,
  type DatabaseTableDetailTab,
  TABLE_DETAIL_TABS,
} from "./database-table-detail-types";

const props = defineProps<{
  activityCount?: number;
  columnCount?: number;
  modelValue: DatabaseTableDetailTab;
  permissions: DatabaseTableDetailPermissions;
  queryCount?: number;
  rdfEnabled: boolean;
  semanticEnabled?: boolean;
}>();

defineEmits<{
  "update:modelValue": [value: DatabaseTableDetailTab];
}>();

const visibleTabs = computed(() =>
  TABLE_DETAIL_TABS.filter((tab) => {
    if (tab.value === "custom_properties") {
      return props.permissions.ViewCustomFields;
    }
    if (tab.value === ("knowledge_graph" as string)) {
      return props.rdfEnabled;
    }
    if (tab.value === "semantic") {
      return props.semanticEnabled ?? false;
    }
    return true;
  })
);

function tabCount(value: DatabaseTableDetailTab) {
  if (value === "columns") {
    return props.columnCount;
  }
  if (value === "activity_feed") {
    return props.activityCount;
  }
  if (value === "table_queries") {
    return props.queryCount;
  }
  return undefined;
}
</script>

<template>
  <Tabs
    class="flex min-h-0 flex-1 flex-col gap-0"
    :model-value="modelValue"
    @update:model-value="(value) => $emit('update:modelValue', value as DatabaseTableDetailTab)">
    <TabsList class="h-auto w-fit max-w-full flex-wrap">
      <TabsTrigger class="font-normal" v-for="tab in visibleTabs" :key="tab.value" :value="tab.value">
        {{ tab.label }}
        <Badge class="h-4.5 min-w-4.5 rounded-sm px-1.25 text-xs" v-if="tabCount(tab.value) !== undefined">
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
