<script lang="ts" setup>
import { Skeleton } from "@/components/ui/skeleton";

defineProps<{
  loading?: boolean;
}>();
</script>

<template>
  <section class="flex h-[460px] overflow-hidden rounded-lg border border-[#eaecf5] bg-background text-card-foreground ">
    <div class="flex min-w-0 flex-1 flex-col">
      <slot name="header" />
      <div class="flex min-h-0 flex-1 flex-col">
        <div class="space-y-3 p-4" v-if="loading">
          <Skeleton class="h-14 w-full rounded-md" />
          <Skeleton class="h-14 w-full rounded-md" />
          <Skeleton class="h-14 w-full rounded-md" />
          <Skeleton class="h-14 w-3/4 rounded-md" />
        </div>
        <slot v-else />
      </div>
      <slot name="footer" />
    </div>
  </section>
</template>
