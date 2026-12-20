<script lang="ts" setup>
import {
  CrosshairIcon,
  FocusIcon,
  HomeIcon,
  LockIcon,
  MapIcon,
  MaximizeIcon,
  MinusIcon,
  PlusIcon,
  ShuffleIcon,
  UnlockIcon,
} from "lucide-vue-next";
import { ref } from "vue";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

defineProps<{
  canvasLocked: boolean;
  miniMapVisible: boolean;
}>();

const emit = defineEmits<{
  fitView: [];
  refocusHome: [];
  refocusSelected: [];
  rearrange: [];
  toggleCanvasLock: [];
  toggleMiniMap: [];
  zoomIn: [];
  zoomOut: [];
}>();

const open = ref(false);

function choose(action: "fitView" | "refocusSelected" | "rearrange" | "refocusHome") {
  if (action === "fitView") {
    emit("fitView");
  } else if (action === "refocusSelected") {
    emit("refocusSelected");
  } else if (action === "rearrange") {
    emit("rearrange");
  } else {
    emit("refocusHome");
  }
  open.value = false;
}
</script>

<template>
  <div class="absolute right-4 bottom-4 z-10 flex items-end gap-2">
    <div class="lineage-controls-bar flex rounded-lg bg-background p-1 shadow-xs items-center gap-2">
      <Popover v-model:open="open">
        <PopoverTrigger as-child>
          <Button class="h-7 w-7" size="icon" title="视图选项" type="button" variant="ghost">
            <CrosshairIcon class="size-4" />
          </Button>
        </PopoverTrigger>
        <PopoverContent
          align="end"
          class="w-52 rounded-xl bg-background/95 p-2 shadow-lg backdrop-blur"
          side="left"
          :side-offset="12"
          @open-auto-focus="$event.preventDefault()">
          <button class="lineage-control-menu-item hover:bg-accent!" type="button" @click="choose('fitView')">
            <MaximizeIcon class="size-4" />
            <span>适应屏幕</span>
          </button>
          <button class="lineage-control-menu-item hover:bg-accent!" type="button" @click="choose('refocusSelected')">
            <FocusIcon class="size-4" />
            <span>已重新聚焦到所选项</span>
          </button>
          <button class="lineage-control-menu-item hover:bg-accent!" type="button" @click="choose('rearrange')">
            <ShuffleIcon class="size-4" />
            <span>重新排列节点</span>
          </button>
          <button class="lineage-control-menu-item hover:bg-accent!" type="button" @click="choose('refocusHome')">
            <HomeIcon class="size-4" />
            <span>已重新聚焦到主页</span>
          </button>
        </PopoverContent>
      </Popover>
      <Button
        class="h-7 w-7"
        size="icon"
        type="button"
        variant="ghost"
        :class="cn(canvasLocked && 'bg-accent text-accent-foreground hover:text-accent-foreground')"
        :title="canvasLocked ? '解锁画布' : '锁定画布'"
        @click="emit('toggleCanvasLock')">
        <LockIcon class="size-4" v-if="canvasLocked" />
        <UnlockIcon class="size-4" v-else />
      </Button>
      <Button
        class="h-7 w-7"
        size="icon"
        title="小地图"
        type="button"
        variant="ghost"
        :class="cn(miniMapVisible && 'bg-accent text-accent-foreground hover:text-accent-foreground')"
        @click="emit('toggleMiniMap')">
        <MapIcon class="size-4" />
      </Button>
      <Button class="h-7 w-7" size="icon" title="放大" type="button" variant="ghost" @click="emit('zoomIn')">
        <PlusIcon class="size-4" />
      </Button>
      <Button class="h-7 w-7" size="icon" title="缩小" type="button" variant="ghost" @click="emit('zoomOut')">
        <MinusIcon class="size-4" />
      </Button>
    </div>
  </div>
</template>

<style scoped>
.lineage-control-menu-item {
  display: flex;
  gap: 0.75rem;
  align-items: center;
  width: 100%;
  padding: 0.5rem 0.875rem;
  font-size: 0.875rem;
  color: var(--foreground);
  text-align: left;
  border-radius: 0.5rem;
}

.lineage-control-menu-item:hover {
  background: var(--muted);
}

.lineage-controls-bar {
  box-sizing: border-box;
  height: 34px;
}
</style>
