<template>
  <span class="text-xs text-muted-foreground" v-if="!items.length">{{ value == null ? "未提供" : "无" }}</span>
  <TooltipProvider v-else>
    <Tooltip v-if="compact">
      <TooltipTrigger as-child>
        <div class="flex min-w-0 items-center gap-1" :title="items.map((item) => item.label).join('、')">
          <Badge class="max-w-40 min-w-0 truncate rounded-md" variant="secondary">{{ items[0]?.label }}</Badge>
          <button
            class="shrink-0 cursor-default text-xs text-muted-foreground"
            type="button"
            v-if="items.length > 1"
            :aria-label="`查看全部 ${items.length} 个关联`"
          >
            +{{ items.length - 1 }}
          </button>
        </div>
      </TooltipTrigger>
      <TooltipContent class="max-w-sm">
        <span class="block whitespace-normal wrap-break-word">{{ items.map((item) => item.label).join("、") }}</span>
      </TooltipContent>
    </Tooltip>
    <div class="flex min-w-0 flex-wrap gap-1" v-else>
      <Badge
        class="max-w-full whitespace-normal break-all rounded-md"
        variant="secondary"
        v-for="item in items"
        :key="item.key"
        :title="item.key"
      >
        {{ item.label }}
      </Badge>
    </div>
  </TooltipProvider>
</template>
<script lang="ts" setup>
import { computed } from "vue";

import { Badge } from "@/components";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

/** 应用配置保留稳定关联名称，表格摘要与卡片完整展示使用同一数据。 */
const props = defineProps<{ value: unknown; compact?: boolean }>();
const items = computed(() => {
  const values = Array.isArray(props.value)
    ? props.value
    : typeof props.value === "string" && props.value
      ? [props.value]
      : [];
  return values.flatMap((value) => {
    if (typeof value === "string") return value ? [{ key: value, label: value }] : [];
    if (!value || typeof value !== "object") return [];
    const key =
      (value as Record<string, unknown>).fullyQualifiedName ||
      (value as Record<string, unknown>).name ||
      (value as Record<string, unknown>).id;
    return typeof key === "string"
      ? [
          {
            key,
            label: String(
              (value as Record<string, unknown>).displayName ||
                (value as Record<string, unknown>).name ||
                key
            ),
          },
        ]
      : [];
  });
});
</script>
