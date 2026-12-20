<script setup lang="ts">
/**
 * @提及输入辅助（C10 余项 B1 尾巴）：@ 按钮展开 PeopleSelect，选中人后把
 * `@name` 追加进宿主草稿（emit insert，宿主拼接到输入框）。
 */

import { ref } from "vue";

import PeopleSelect from "@/components/common/feedback/people-select/PeopleSelect.vue";

const props = defineProps<{ testId?: string }>();

const emit = defineEmits<{ insert: [mention: string] }>();

const open = ref(false);
const selectedIds = ref<string[]>([]);

function handlePeopleChange(
  ids: string[],
  users: Array<{ displayName?: string; name?: string; nickname?: string | null; username?: string }>
) {
  selectedIds.value = ids;
  for (const user of users) {
    emit("insert", `@${user.displayName || user.name || ""}`);
  }
}
</script>

<template>
  <div class="relative" :data-testid="props.testId ?? 'mention-insert'">
    <button
      type="button"
      class="h-8 rounded-md border px-2 text-sm text-muted-foreground"
      :data-testid="`${props.testId ?? 'mention-insert'}-toggle`"
      @click="open = !open"
    >
      @ 提及
    </button>
    <div
      v-if="open"
      class="absolute bottom-full right-0 z-10 mb-1 w-64 rounded-md border bg-popover p-2 shadow-md"
      :data-testid="`${props.testId ?? 'mention-insert'}-panel`"
    >
      <PeopleSelect
        :model-value="selectedIds"
        placeholder="搜索并选择要提及的人"
        @change="handlePeopleChange"
      />
    </div>
  </div>
</template>
