<template>
  <div class="inline-flex h-9 items-center rounded-md border bg-background p-1 shadow-xs">
    <Button
      class="h-7 px-2 font-normal ml-1.5"
      size="sm"
      type="button"
      v-for="option in DOMAIN_VIEW_MODE_OPTIONS"
      :key="option.value"
      :aria-pressed="selected === option.value"
      :class="{ 'font-medium': selected === option.value }"
      :title="option.label"
      :variant="selected === option.value ? 'secondary' : 'ghost'"
      @click="selected = option.value">
      <component class="size-4" :is="option.icon" />
      <span class="hidden sm:inline">{{ option.label }}</span>
    </Button>
  </div>
</template>

<script lang="ts" setup>
import { computed } from "vue";

import { Button } from "@/components/ui/button";
import { DOMAIN_VIEW_MODE_OPTIONS, type DomainViewMode } from "./domain-options";

const props = defineProps<{
  modelValue: DomainViewMode;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: DomainViewMode];
}>();

const selected = computed({
  get: () => props.modelValue,
  set: (value) => emit("update:modelValue", value),
});
</script>
