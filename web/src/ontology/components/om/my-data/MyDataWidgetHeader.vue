<script lang="ts" setup>
import { ChevronDownIcon } from "lucide-vue-next";
import type { Component } from "vue";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

const props = defineProps<{
  icon: Component;
  options?: Array<{ label: string; value: string }>;
  selected?: string;
  title: string;
}>();

defineEmits<{
  "sort-change": [value: string];
  "title-click": [];
}>();

function selectedLabel() {
  return props.options?.find((option) => option.value === props.selected)?.label;
}
</script>

<template>
  <div class="flex min-h-12 items-center justify-between gap-3 px-4 py-3 shadow-[0_4px_8px_-4px_#0a0d1214]">
    <button class="flex min-w-0 items-center gap-2 text-left" type="button" @click="$emit('title-click')">
      <span class="flex size-8 shrink-0 items-center justify-center rounded-md text-foreground font-normal">
        <component class="size-4.5 " :is="icon" />
      </span>
      <span class="truncate text-sm font-medium text-foreground">{{ title }}</span>
    </button>

    <slot name="actions">
      <DropdownMenu v-if="options?.length">
        <DropdownMenuTrigger as-child>
          <Button class="h-8 max-w-[132px] gap-1 px-2 text-sm text-foreground font-normal" size="sm" variant="outline">
            <span class="truncate">{{ selectedLabel() }}</span>
            <ChevronDownIcon class="size-3.5 shrink-0" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" class="min-w-32">
          <DropdownMenuItem v-for="option in options" :key="option.value" @select="$emit('sort-change', option.value)">
            {{ option.label }}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </slot>
  </div>
</template>
