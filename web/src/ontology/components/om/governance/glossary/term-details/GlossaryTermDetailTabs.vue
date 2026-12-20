<script lang="ts" setup>
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  GLOSSARY_TERM_DETAIL_TABS,
  type GlossaryTermDetailTab,
} from "./glossary-term-detail-types";

defineProps<{
  assetCount?: number;
  childrenCount?: number;
  feedCount?: number;
  modelValue: GlossaryTermDetailTab;
}>();

defineEmits<{
  "update:modelValue": [value: GlossaryTermDetailTab];
}>();

function tabCount(
  value: GlossaryTermDetailTab,
  childrenCount?: number,
  assetCount?: number,
  feedCount?: number
) {
  if (value === "glossary_terms") {
    return childrenCount;
  }
  if (value === "assets") {
    return assetCount;
  }
  if (value === "activity_feed") {
    return feedCount;
  }
  return undefined;
}

void [Badge, GLOSSARY_TERM_DETAIL_TABS, Tabs, TabsContent, TabsList, TabsTrigger, tabCount];
</script>

<template>
  <Tabs
    class="flex min-h-0 flex-1 flex-col gap-0"
    :model-value="modelValue"
    @update:model-value="(value) => $emit('update:modelValue', value as GlossaryTermDetailTab)">
    <div class="max-w-full overflow-x-auto overflow-y-clip">
      <TabsList class="w-max min-w-full justify-start sm:min-w-180">
        <TabsTrigger v-for="tab in GLOSSARY_TERM_DETAIL_TABS" :key="tab.value" :value="tab.value">
          {{ tab.label }}
          <Badge class="h-4.5 min-w-4.5 rounded-sm px-1.25" v-if="tabCount(tab.value, childrenCount, assetCount, feedCount) !== undefined">
            {{ tabCount(tab.value, childrenCount, assetCount, feedCount) }}
          </Badge>
        </TabsTrigger>
      </TabsList>
    </div>
    <div class="min-h-0 flex-1 pt-4">
      <TabsContent class="mt-0 min-h-0" v-for="tab in GLOSSARY_TERM_DETAIL_TABS" :key="tab.value" :value="tab.value">
        <slot :name="tab.value" />
      </TabsContent>
    </div>
  </Tabs>
</template>
