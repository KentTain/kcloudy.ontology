<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components/ui/badge";

const props = defineProps<{
  disabled?: boolean;
  short?: boolean;
}>();

const label = computed(() => {
  if (props.short) {
    return props.disabled ? "禁用" : "启用";
  }

  return props.disabled ? "已禁用" : "已启用";
});

void Badge;
void label;
</script>

<template>
  <Badge class="whitespace-nowrap h-6 px-2 leading-5 rounded-lg" :variant="disabled ? 'secondary' : 'default'">
    {{ label }}
  </Badge>
</template>
