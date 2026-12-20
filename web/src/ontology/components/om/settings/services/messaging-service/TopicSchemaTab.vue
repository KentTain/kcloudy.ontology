<template>
  <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden">
    <div
      class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center"
      v-if="!fields.length">
      <div>
        <InboxIcon class="mx-auto size-8 text-muted-foreground" />
        <p class="mt-2 text-sm text-muted-foreground">
          摄取执行未写入 schema（H2）：主题载荷无 schema 字段结构数据。
        </p>
      </div>
    </div>

    <div class="overflow-hidden rounded-lg border" v-else>
      <div class="grid grid-cols-[1fr_1fr_2fr] gap-3 border-b bg-muted/30 px-4 py-2 text-xs font-medium text-muted-foreground">
        <span>字段名</span>
        <span>类型</span>
        <span>描述</span>
      </div>
      <div
        class="grid grid-cols-[1fr_1fr_2fr] gap-3 border-b px-4 py-2.5 text-sm last:border-b-0"
        :key="field.name"
        v-for="field in fields">
        <span class="truncate font-medium" :title="field.name">{{ field.displayName || field.name }}</span>
        <span class="truncate text-muted-foreground">{{ field.dataType || "-" }}</span>
        <span class="truncate text-muted-foreground" :title="field.description ?? ''">{{ field.description || "-" }}</span>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { computed } from "vue";
import { InboxIcon } from "@lucide/vue";
import type { TopicSchemaField } from "@/ontology/api/om";

const props = defineProps<{
  fields?: TopicSchemaField[];
}>();

const fields = computed(() => props.fields ?? []);
</script>
