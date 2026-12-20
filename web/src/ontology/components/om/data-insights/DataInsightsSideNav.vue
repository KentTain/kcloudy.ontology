<script lang="ts" setup>
import { BarChart3Icon, GaugeIcon, PanelLeftCloseIcon, PanelLeftOpenIcon } from "lucide-vue-next";
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { DataInsightTab } from "@/ontology/api/om";
import { insightMenuItems } from "./data-insights-utils";

const props = defineProps<{
  activeTab: DataInsightTab;
  open: boolean;
}>();

const emit = defineEmits<{
  toggle: [];
}>();

const icons: Record<string, unknown> = {
  "app-analytics": GaugeIcon,
  "data-assets": BarChart3Icon,
};

const toggleIcon = computed(() => (props.open ? PanelLeftCloseIcon : PanelLeftOpenIcon));
</script>

<template>
  <aside class="flex h-full w-[280px] flex-col rounded-lg bg-background shadow-xs">
    <div class="flex items-center justify-between border-b px-4 py-3">
      <div>
        <h2 class="text-sm font-semibold">洞察</h2>
        <p class="text-xs text-muted-foreground">Data Insights</p>
      </div>
      <Button aria-label="收起洞察菜单" size="icon-sm" type="button" variant="ghost" @click="emit('toggle')">
        <component class="size-4" :is="toggleIcon" />
      </Button>
    </div>

    <nav class="flex flex-1 flex-col gap-1 p-3">
      <RouterLink
        v-for="item in insightMenuItems"
        :key="item.value"
        :class="cn(
          'flex gap-3 rounded-md px-3 py-2.5 text-sm transition hover:bg-accent hover:text-accent-foreground',
          activeTab === item.value ? 'bg-accent font-medium' : 'text-muted-foreground',
        )"
        :to="item.path">
        <component class="mt-0.5 size-4 shrink-0" :is="icons[item.value]" />
        <span class="min-w-0">
          <span class="block font-medium">{{ item.label }}</span>
          <span class="mt-0.5 block truncate text-xs opacity-80">{{ item.description }}</span>
        </span>
      </RouterLink>
    </nav>
  </aside>
</template>
