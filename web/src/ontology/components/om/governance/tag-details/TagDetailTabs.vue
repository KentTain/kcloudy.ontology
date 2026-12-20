<script lang="ts" setup>
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TAG_DETAIL_TABS, type TagDetailTab } from "./tag-detail-types";

defineProps<{
  assetCount?: number;
  feedCount?: number;
  modelValue: TagDetailTab;
}>();

defineEmits<{
  "update:modelValue": [value: TagDetailTab];
}>();

function tabCount(value: TagDetailTab, assetCount?: number, feedCount?: number) {
  if (value === "assets") {
    return assetCount;
  }
  if (value === "activity_feed") {
    return feedCount;
  }
  return undefined;
}

void [Badge, Tabs, TabsContent, TabsList, TabsTrigger, TAG_DETAIL_TABS, tabCount];
</script>

<template>
  <Tabs class="flex min-h-0 flex-1 flex-col gap-0" :model-value="modelValue" @update:model-value="(value) => $emit('update:modelValue', value as TagDetailTab)">
    <TabsList class="w-fit max-w-full min-w-120 overflow-x-auto overflow-y-clip">
      <TabsTrigger v-for="tab in TAG_DETAIL_TABS" :key="tab.value" :value="tab.value">
        {{ tab.label }}
        <Badge class="h-4.5 min-w-4.5 rounded-sm px-1.25" v-if="tabCount(tab.value, assetCount, feedCount) !== undefined">
          {{ tabCount(tab.value, assetCount, feedCount) }}
        </Badge>
      </TabsTrigger>
    </TabsList>
    <div class="min-h-0 flex-1 pt-4">
      <TabsContent class="mt-0 min-h-0" v-for="tab in TAG_DETAIL_TABS" :key="tab.value" :value="tab.value">
        <slot :name="tab.value" />
      </TabsContent>
    </div>
  </Tabs>
</template>
