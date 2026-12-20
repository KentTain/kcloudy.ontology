<script lang="ts" setup>
import {
  ExpandIcon,
  MaximizeIcon,
  MinimizeIcon,
  RefreshCcwIcon,
  ZoomInIcon,
  ZoomOutIcon,
} from "lucide-vue-next";

import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

withDefaults(
  defineProps<{
    fullscreen?: boolean;
    loading?: boolean;
    showFullscreen?: boolean;
  }>(),
  {
    fullscreen: false,
    loading: false,
    showFullscreen: false,
  }
);

const emit = defineEmits<{
  fitView: [];
  refresh: [];
  toggleFullscreen: [];
  zoomIn: [];
  zoomOut: [];
}>();

const controls = [
  { action: () => emit("fitView"), event: "fitView", icon: MaximizeIcon, label: "适应视图" },
  { action: () => emit("zoomIn"), event: "zoomIn", icon: ZoomInIcon, label: "放大" },
  { action: () => emit("zoomOut"), event: "zoomOut", icon: ZoomOutIcon, label: "缩小" },
  { action: () => emit("refresh"), event: "refresh", icon: RefreshCcwIcon, label: "刷新" },
] as const;
</script>

<template>
  <TooltipProvider>
    <div class="absolute right-4 bottom-4 z-20 flex items-center gap-1 rounded-md border bg-background p-1 shadow-sm">
      <Tooltip v-for="control in controls" :key="control.event">
        <TooltipTrigger as-child>
          <Button size="icon-sm" type="button" variant="ghost" :disabled="loading && control.event === 'refresh'" @click="control.action">
            <component class="size-4" :is="control.icon" :class="loading && control.event === 'refresh' ? 'animate-spin' : ''" />
            <span class="sr-only">{{ control.label }}</span>
          </Button>
        </TooltipTrigger>
        <TooltipContent>{{ control.label }}</TooltipContent>
      </Tooltip>
      <Tooltip v-if="showFullscreen">
        <TooltipTrigger as-child>
          <Button size="icon-sm" type="button" variant="ghost" :aria-label="fullscreen ? '收起画布' : '画布全屏'" @click="emit('toggleFullscreen')">
            <MinimizeIcon class="size-4" v-if="fullscreen" />
            <ExpandIcon class="size-4" v-else />
          </Button>
        </TooltipTrigger>
        <TooltipContent>{{ fullscreen ? "收起画布" : "画布全屏" }}</TooltipContent>
      </Tooltip>
    </div>
  </TooltipProvider>
</template>
