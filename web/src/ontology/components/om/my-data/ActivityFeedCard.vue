<script lang="ts" setup>
import { DatabaseIcon, MessageCircleIcon, Table2Icon, TagIcon, UserIcon } from "lucide-vue-next";
import { computed } from "vue";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import type { FeedThreadSummary } from "@/ontology/api/om";
import FeedMessageRenderer from "./FeedMessageRenderer.vue";
import {
  formatRelativeTime,
  formatTime,
  getFeedBodyText,
  getFeedEntityInfo,
  getFeedHeaderText,
  getUserInitials,
} from "./my-data-utils";

const props = defineProps<{
  feed: FeedThreadSummary;
  isLast?: boolean;
}>();

defineEmits<{
  click: [];
}>();

const entityInfo = computed(() => getFeedEntityInfo(props.feed));
const bodyText = computed(() => getFeedBodyText(props.feed));
const replyCount = computed(() => props.feed.postsCount ?? props.feed.posts?.length ?? 0);
const avatarClass = computed(() => {
  const palettes = [
    "border-[#7c3aed] bg-[#f5f3ff] text-[#6d28d9]",
    "border-[#2563eb] bg-[#eff6ff] text-[#1d4ed8]",
    "border-[#0891b2] bg-[#ecfeff] text-[#0e7490]",
    "border-[#16a34a] bg-[#f0fdf4] text-[#15803d]",
  ];
  const code = (props.feed.createdBy || "system")
    .split("")
    .reduce((total, char) => total + char.charCodeAt(0), 0);

  return palettes[code % palettes.length];
});
</script>

<template>
  <button class="group block w-full bg-transparent text-left" type="button" @click="$emit('click')">
    <div class="flex gap-3 px-1">
      <div class="flex shrink-0 flex-col items-center">
        <Avatar class="size-7 border">
          <AvatarFallback :class="['text-sm font-medium', avatarClass]">
            {{ getUserInitials(feed.createdByName || feed.createdBy) }}
          </AvatarFallback>
        </Avatar>
        <span class="mt-0 w-px flex-1 bg-[#d6e4ff]" v-if="!isLast" />
      </div>

      <div class="min-w-0 flex-1 overflow-hidden pb-1">
        <div class="flex min-w-0 items-center justify-between gap-3">
          <span class="min-w-0 truncate text-sm font-semibold tracking-normal text-[#181d27]">
            {{ feed.createdByName || feed.createdBy || "系统" }}
          </span>
          <span class="shrink-0 text-xs text-[#717680]" :title="formatTime(feed.threadTs ?? feed.updatedAt)">
            {{ formatRelativeTime(feed.threadTs ?? feed.updatedAt) }}
          </span>
        </div>

        <div class="mt-1 flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-1 text-sm leading-5 text-[#535862]">
          <span>{{ getFeedHeaderText(feed) }}</span>
          <UserIcon class="size-4 shrink-0 text-[#181d27]" v-if="entityInfo.entityType === 'user'" />
          <Table2Icon class="size-4 shrink-0 text-[#181d27]" v-else-if="entityInfo.entityType === 'table'" />
          <TagIcon class="size-4 shrink-0 text-[#181d27]" v-else-if="entityInfo.entityType === 'tag'" />
          <DatabaseIcon class="size-4 shrink-0 text-[#181d27]" v-else />
          <span class="inline-flex min-w-0 items-center font-semibold text-[#0958d9]">
            <span class="max-w-[360px] truncate">
              {{ entityInfo.displayName }}
            </span>
          </span>
        </div>

        <div
          class="mt-2 max-h-24 overflow-hidden whitespace-pre-line rounded-lg border border-[#eaecf5] bg-[#f8f9fc] px-3 py-3 text-sm leading-5 text-[#181d27]"
          v-if="bodyText">
          <FeedMessageRenderer :message="bodyText" />
        </div>

        <div class="mt-3 flex items-center gap-2 text-[13px] text-[#717680]" v-if="replyCount">
          <MessageCircleIcon class="size-3.5" />
          <span>{{ replyCount }} 条回复</span>
        </div>
      </div>
    </div>
  </button>
</template>
