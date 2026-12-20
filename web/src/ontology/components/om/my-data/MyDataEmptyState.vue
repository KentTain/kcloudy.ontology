<script lang="ts" setup>
import type { Component } from "vue";

import { Button } from "@/components/ui/button";

defineProps<{
  actionLabel?: string;
  description?: string;
  icon: Component;
  title: string;
}>();

defineEmits<{
  action: [];
}>();
</script>

<template>
  <div class="flex h-full min-h-[180px] flex-col items-center justify-center px-4 py-8 text-center">
    <component class="size-9 text-muted-foreground/70" :is="icon" />
    <h3 class="mt-3 text-sm font-medium text-foreground">{{ title }}</h3>
    <p class="mt-1 max-w-[260px] text-xs leading-5 text-muted-foreground" v-if="description">{{ description }}</p>
    <Button class="mt-4" size="sm" v-if="actionLabel" @click="$emit('action')">
      {{ actionLabel }}
    </Button>
  </div>
</template>
