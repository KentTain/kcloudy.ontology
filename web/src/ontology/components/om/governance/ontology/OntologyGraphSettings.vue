<script lang="ts" setup>
import { Settings2Icon } from "lucide-vue-next";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { GraphSettings, LayoutType } from "./types";

const props = defineProps<{
  settings: GraphSettings;
}>();

const emit = defineEmits<{
  "update:settings": [settings: Partial<GraphSettings>];
}>();

function updateLayout(value: unknown) {
  if (typeof value === "string") {
    emit("update:settings", { layout: value as LayoutType });
  }
}
</script>

<template>
  <DropdownMenu>
    <DropdownMenuTrigger as-child>
      <Button size="icon-sm" type="button" variant="outline">
        <Settings2Icon class="size-4" />
        <span class="sr-only">图设置</span>
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end" class="w-56">
      <DropdownMenuLabel>图设置</DropdownMenuLabel>
      <DropdownMenuSeparator />
      <DropdownMenuRadioGroup :model-value="settings.layout" @update:model-value="updateLayout">
        <DropdownMenuRadioItem value="hierarchical">层级布局</DropdownMenuRadioItem>
        <DropdownMenuRadioItem value="circular">环形布局</DropdownMenuRadioItem>
      </DropdownMenuRadioGroup>
      <DropdownMenuSeparator />
      <DropdownMenuCheckboxItem :model-value="props.settings.showEdgeLabels" @update:model-value="emit('update:settings', { showEdgeLabels: Boolean($event) })">
        显示边标签
      </DropdownMenuCheckboxItem>
    </DropdownMenuContent>
  </DropdownMenu>
</template>
