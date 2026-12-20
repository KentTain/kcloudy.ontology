<script lang="ts" setup>
import { BarChart3Icon } from "lucide-vue-next";

withDefaults(
  defineProps<{
    description?: string;
    title?: string;
  }>(),
  {
    description: "当前没有可展示的洞察数据，请确认 Data Insights 应用已配置并等待数据生成。",
    title: "暂无洞察数据",
  }
);
</script>

<template>
  <div class="flex min-h-40 flex-col items-center justify-center rounded-md border border-dashed bg-muted/20 px-6 py-10 text-center">
    <div class="flex size-10 items-center justify-center rounded-md bg-primary/10 text-primary">
      <BarChart3Icon class="size-5" />
    </div>
    <h3 class="mt-3 text-sm font-medium text-foreground">{{ title }}</h3>
    <p class="mt-1 max-w-md text-sm leading-6 text-muted-foreground">{{ description }}</p>
  </div>
</template>
