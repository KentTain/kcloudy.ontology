<script setup lang="ts">
/**
 * @提及渲染（C10 余项 B1 尾巴）：`@[\w.\-]+` 高亮 span——OM MessageParser 的
 * 渲染层等价（不做 mention 边与通知推送，design §0 记档）。
 * 会话线程/帖子与任务评论共用本组件。
 */

import { computed } from "vue";

const props = defineProps<{ text: string }>();

const MENTION_PATTERN = /@[\w.-]+/g;

const parts = computed(() => props.text.split(MENTION_PATTERN));
const mentions = computed(() => props.text.match(MENTION_PATTERN) ?? []);
</script>

<template>
  <span class="whitespace-pre-wrap break-words" data-testid="mention-text">
    <template v-for="(part, index) in parts" :key="index">
      <span>{{ part }}</span>
      <span
        v-if="index < mentions.length"
        class="rounded bg-primary/10 px-0.5 font-medium text-primary"
        :data-testid="`mention-${index}`"
        >{{ mentions[index] }}</span
      >
    </template>
  </span>
</template>
