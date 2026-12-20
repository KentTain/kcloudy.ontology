<script lang="ts" setup>
import { Skeleton } from "@/components/ui/skeleton";

defineProps<{
  items: Array<{
    id?: string;
    label: string;
    value: string;
  }>;
  loading?: boolean;
  column?: number;
}>();

const emit = defineEmits<{
  select: [id?: string];
}>();
</script>

<template>
  <div class="grid gap-3 md:grid-cols-2" :class="`xl:grid-cols-${column || 4}`">
    <button
      class="data-insights-summary-card rounded-lg border bg-background p-4 text-left shadow-xs transition hover:border-primary/40 hover:bg-accent/30"
      type="button"
      v-for="item in items"
      :key="item.label"
      @click="emit('select', item.id)">
      <div class="flex items-start justify-between gap-3">
        <span class="text-sm text-muted-foreground">{{ item.label }}</span>
      </div>
      <Skeleton class="mt-4 h-7 w-24" v-if="loading" />
      <div class="mt-3 text-base font-medium tracking-normal" v-else>{{ item.value }}</div>
    </button>
  </div>
</template>

<style scoped>
.data-insights-summary-card {
  --summary-decoration-color: #f1eeff;

  position: relative;
  overflow: hidden;
}

.data-insights-summary-card::after {
  position: absolute;
  top: -26px;
  right: -26px;
  width: 72px;
  height: 72px;
  pointer-events: none;
  content: "";
  background: var(--summary-decoration-color);
  border-radius: 50%;
}

.data-insights-summary-card:nth-child(5n + 2) {
  --summary-decoration-color: #edf3ff;
}

.data-insights-summary-card:nth-child(5n + 3) {
  --summary-decoration-color: #ebfbf5;
}

.data-insights-summary-card:nth-child(5n + 4) {
  --summary-decoration-color: #fff6e8;
}

.data-insights-summary-card:nth-child(5n + 5) {
  --summary-decoration-color: #fff0f2;
}
</style>
