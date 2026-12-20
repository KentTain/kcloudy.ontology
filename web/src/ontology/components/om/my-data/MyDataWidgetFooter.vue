<script lang="ts" setup>
import { Button } from "@/components/ui/button";

defineProps<{
  show?: boolean;
  text?: string;
}>();

defineEmits<{
  click: [];
}>();
</script>

<template>
  <div class="border-t px-4 py-1.5" v-if="show">
    <Button class="h-8 w-full justify-center gap-1 text-xs" size="sm" variant="link" @click="$emit('click')">
      {{ text ?? "查看更多" }}
    </Button>
  </div>
</template>
