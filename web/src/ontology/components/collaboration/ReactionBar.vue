<script setup lang="ts">
/**
 * reactions 表情栏（C10 余项 B1 尾巴）：8 型枚举（OM reaction.json 照抄），
 * 聚合条目计数 + 当前用户已选高亮；点击条目/面板表情 → emit toggle（由宿主调 API）。
 */

import { computed, ref } from "vue";

import type { ReactionEntry } from "@/ontology/api/collaboration/feed";

const props = defineProps<{
  reactions: ReactionEntry[];
  currentUserId: string;
  busy?: boolean;
}>();

const emit = defineEmits<{ toggle: [reactionType: string] }>();

/** OM reactionType 8 型 → emoji 展示 */
const REACTION_EMOJI: Record<string, string> = {
  thumbsUp: "👍",
  thumbsDown: "👎",
  hooray: "🎉",
  laugh: "😄",
  confused: "😕",
  heart: "❤️",
  rocket: "🚀",
  eyes: "👀",
};

const pickerOpen = ref(false);

/** 按型聚合计数，当前用户已选的型高亮 */
const chips = computed(() => {
  const byType = new Map<string, { type: string; count: number; mine: boolean }>();
  for (const entry of props.reactions ?? []) {
    const bucket = byType.get(entry.reactionType) ?? {
      type: entry.reactionType,
      count: 0,
      mine: false,
    };
    bucket.count += 1;
    if (entry.user?.id === props.currentUserId) bucket.mine = true;
    byType.set(entry.reactionType, bucket);
  }
  return [...byType.values()];
});

function handleToggle(type: string) {
  pickerOpen.value = false;
  emit("toggle", type);
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-1" data-testid="reaction-bar">
    <button
      v-for="chip in chips"
      :key="chip.type"
      type="button"
      class="rounded-full border px-1.5 py-0.5 text-xs transition-colors"
      :class="chip.mine ? 'border-primary bg-primary/10 text-primary' : 'text-muted-foreground'"
      :data-testid="`reaction-chip-${chip.type}`"
      :disabled="busy"
      @click="handleToggle(chip.type)"
    >
      {{ REACTION_EMOJI[chip.type] ?? chip.type }} {{ chip.count }}
    </button>
    <div class="relative">
      <button
        type="button"
        class="rounded-full border px-1.5 py-0.5 text-xs text-muted-foreground"
        data-testid="reaction-picker-toggle"
        :disabled="busy"
        @click="pickerOpen = !pickerOpen"
      >
        😊+
      </button>
      <div
        v-if="pickerOpen"
        class="absolute bottom-full z-10 mb-1 flex gap-0.5 rounded-md border bg-popover p-1 shadow-md"
        data-testid="reaction-picker"
      >
        <button
          v-for="(emoji, type) in REACTION_EMOJI"
          :key="type"
          type="button"
          class="rounded px-1 py-0.5 text-sm hover:bg-muted"
          :data-testid="`reaction-option-${type}`"
          :disabled="busy"
          @click="handleToggle(type)"
        >
          {{ emoji }}
        </button>
      </div>
    </div>
  </div>
</template>
