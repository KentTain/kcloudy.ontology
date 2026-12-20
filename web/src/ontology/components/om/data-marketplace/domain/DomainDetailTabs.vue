<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DOMAIN_DETAILS_TABS, type DomainDetailsTab } from "./domain-options";

const props = defineProps<{
  assetCount?: number;
  childrenCount?: number;
  dataProductCount?: number;
  mode?: "split" | "standalone";
  modelValue: DomainDetailsTab;
}>();

defineEmits<{
  "update:modelValue": [value: DomainDetailsTab];
}>();

const tabsHeaderClass = computed(() => [
  "max-w-full overflow-x-auto overflow-y-clip",
  props.mode === "split" ? "px-4" : "px-0",
]);

function tabCount(value: DomainDetailsTab) {
  if (value === "assets") {
    return props.assetCount;
  }
  if (value === "subdomains") {
    return props.childrenCount;
  }
  if (value === "data-products") {
    return props.dataProductCount;
  }
  return undefined;
}
</script>

<template>
  <Tabs
    class="flex min-h-0 flex-1 flex-col gap-0 overflow-hidden"
    :model-value="modelValue"
    @update:model-value="$emit('update:modelValue', $event as DomainDetailsTab)">
    <div :class="tabsHeaderClass">
      <TabsList class="w-max min-w-full justify-start sm:min-w-180">
        <TabsTrigger v-for="tab in DOMAIN_DETAILS_TABS" :key="tab.value" :value="tab.value">
          {{ tab.label }}
          <Badge class="h-4.5 min-w-4.5 rounded-sm px-1.25" v-if="tabCount(tab.value) !== undefined">
            {{ tabCount(tab.value) }}
          </Badge>
        </TabsTrigger>
      </TabsList>
    </div>
    <div class="min-h-0 flex-1 overflow-hidden pt-4">
      <TabsContent class="mt-0 h-full min-h-0 overflow-hidden" v-for="tab in DOMAIN_DETAILS_TABS" :key="tab.value" :value="tab.value">
        <slot :name="tab.value" />
      </TabsContent>
    </div>
  </Tabs>
</template>
