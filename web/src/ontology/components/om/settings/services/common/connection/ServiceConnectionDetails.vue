<template>
  <div class="overflow-hidden rounded-lg border bg-background" v-if="rows.length">
    <div class="border-b bg-muted/80 px-4 py-3">
      <h3 class="text-sm font-medium">连接参数</h3>
    </div>

    <div class="grid md:grid-cols-2">
      <div
        class="flex min-w-0 items-center justify-between border-border/70 px-4 py-3 md:odd:border-r"
        v-for="(row, index) in rows"
        :key="row.key"
        :class="isLastGridRow(index) ? '' : 'border-b'">
        <div class="flex min-w-0 items-center gap-1.5">
          <p class="truncate text-xs font-medium text-muted-foreground">{{ row.label }}:</p>
          <SmartTooltip content-side="top" v-if="row.description" :content="row.description">
            <CircleHelpIcon class="size-3.5 shrink-0 text-muted-foreground/80" />
          </SmartTooltip>
        </div>
        <pre
          class="max-h-44 overflow-auto whitespace-pre-wrap wrap-break-word text-sm leading-6 text-foreground"
          v-if="row.value.includes('\n')">{{ row.secret && row.value !== "-" ? "••••••••" : row.value }}</pre>
        <p class="break-all text-sm leading-6" v-else :class="row.value === '-' ? 'text-muted-foreground' : 'font-medium text-foreground'">
          {{ row.secret && row.value !== "-" ? "••••••••" : row.value }}
        </p>
      </div>
    </div>
  </div>
  <div class="rounded-md border border-dashed px-4 py-8 text-center text-sm text-muted-foreground" v-else>当前连接器暂无可展示的连接配置。</div>
</template>

<script lang="ts" setup>
import { CircleHelpIcon } from "lucide-vue-next";
import { computed } from "vue";
import { SmartTooltip } from "@/components";
import type { ServiceCategory } from "@/ontology/api/om";
import { getConnectionSchemaFields } from "@/ontology/components/om/settings/services/connection-schema-utils";
import { connectionDisplayRows } from "./connection-display-utils";

const props = defineProps<{
  config: Record<string, unknown>;
  serviceCategory: ServiceCategory;
  serviceType: string;
}>();

const rows = computed(() =>
  connectionDisplayRows(
    getConnectionSchemaFields(props.serviceCategory, props.serviceType, {
      includeFilterPatterns: props.serviceCategory === "apiServices",
    }),
    props.config,
    { displayAllFields: props.serviceCategory === "apiServices" }
  )
);

function isLastGridRow(index: number) {
  const count = rows.value.length;
  const firstIndexInLastRow = count % 2 === 0 ? count - 2 : count - 1;
  return index >= firstIndexInLastRow;
}

void [SmartTooltip, CircleHelpIcon, isLastGridRow];
</script>
