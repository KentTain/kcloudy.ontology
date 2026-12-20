<script lang="ts" setup>
import { CheckIcon, ChevronsUpDownIcon, XIcon } from "lucide-vue-next";
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

const props = defineProps<{
  disabled?: boolean;
  modelValue: string[];
  options: Array<{ description?: string; id: string; label: string }>;
  placeholder: string;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: string[]];
}>();

const selectedLabels = computed(() =>
  props.options
    .filter((option) => props.modelValue.includes(option.id))
    .map((option) => option.label)
);

function toggle(id: string) {
  if (props.modelValue.includes(id)) {
    emit(
      "update:modelValue",
      props.modelValue.filter((value) => value !== id)
    );
    return;
  }
  emit("update:modelValue", [...props.modelValue, id]);
}

function clear() {
  emit("update:modelValue", []);
}
</script>

<template>
  <Popover>
    <PopoverTrigger as-child>
      <Button class="h-9 min-w-40 max-w-full justify-between gap-2 px-3" type="button" variant="outline" :disabled="disabled">
        <span class="min-w-0 truncate text-left">
          {{ selectedLabels.length ? `${selectedLabels.length} 项已选` : placeholder }}
        </span>
        <ChevronsUpDownIcon class="size-4 text-muted-foreground" />
      </Button>
    </PopoverTrigger>
    <PopoverContent align="start" class="w-72 p-0">
      <div class="border-b px-3 py-2">
        <div class="flex items-center justify-between gap-2">
          <p class="text-sm font-medium">{{ placeholder }}</p>
          <Button class="h-7 px-2" size="sm" type="button" variant="ghost" v-if="modelValue.length" @click="clear">
            <XIcon class="size-3.5" />
            清空
          </Button>
        </div>
      </div>
      <div class="max-h-72 overflow-auto p-1">
        <button
          class="flex w-full items-start gap-2 rounded-md px-2 py-2 text-left text-sm hover:bg-muted"
          type="button"
          v-for="option in options"
          :key="option.id"
          @click="toggle(option.id)">
          <Checkbox class="mt-0.5" :model-value="modelValue.includes(option.id)" />
          <span class="min-w-0 flex-1">
            <span class="block truncate font-medium">{{ option.label }}</span>
            <span class="line-clamp-2 text-xs text-muted-foreground" v-if="option.description">
              {{ option.description }}
            </span>
          </span>
          <CheckIcon class="mt-0.5 size-4 text-primary" v-if="modelValue.includes(option.id)" />
        </button>
        <p class="px-2 py-6 text-center text-sm text-muted-foreground" v-if="!options.length">暂无可选项</p>
      </div>
    </PopoverContent>
  </Popover>
  <div class="flex min-w-0 flex-wrap items-center gap-1" v-if="selectedLabels.length">
    <Badge class="max-w-40" variant="secondary" v-for="label in selectedLabels.slice(0, 2)" :key="label">
      <span class="truncate">{{ label }}</span>
    </Badge>
    <Badge variant="outline" v-if="selectedLabels.length > 2">+{{ selectedLabels.length - 2 }}</Badge>
  </div>
</template>
