<template>
  <img
    v-if="resolvedSrc"
    :src="resolvedSrc"
    :alt="props.name"
    :class="cn('size-full rounded-[inherit] object-cover', props.class)"
  >
  <component
    :is="lucideComponent"
    v-else-if="lucideComponent"
    :class="cn('size-[60%]', props.class)"
  />
  <div
    v-else
    :class="
      cn(
        'relative flex size-full shrink-0 items-center justify-center overflow-hidden font-semibold',
        placeholderClass,
        props.class
      )
    "
  >
    <span>{{ initial }}</span>
  </div>
</template>

<script lang="ts" setup>
import * as LucideIcons from "@lucide/vue";
import type { FunctionalComponent } from "vue";
import { computed, onBeforeUnmount, ref, watch } from "vue";

import { preview_library_file } from "@/document/api/library/document";
import { cn } from "@/lib/utils";

/**
 * 应用图标（三态渲染，P3-A）：上传图标（个人文档库 iconFileId）>
 * 内置 lucide 键（iconKey）> 首字 + 稳定底色占位回退。
 * 上游（iconKey）失败（文件不存在/下载失败）逐级回退到占位态。
 */

const props = withDefaults(
  defineProps<{
    class?: string;
    icon?: string | null;
    iconFileId?: string | null;
    name?: string;
  }>(),
  { class: "", icon: "", iconFileId: "", name: "" }
);

/** blob objectURL 进程内缓存：应用卡/列表/多实例共享同一 fileId 免重复取流 */
const objectUrlCache = new Map<string, string>();

const iconColors = [
  "bg-blue-100 text-blue-700",
  "bg-emerald-100 text-emerald-700",
  "bg-amber-100 text-amber-700",
  "bg-rose-100 text-rose-700",
  "bg-violet-100 text-violet-700",
  "bg-cyan-100 text-cyan-700",
];

/** 图标缺失时展示应用名称首字。 */
const initial = computed(() => props.name.trim().slice(0, 1).toUpperCase() || "本");

/** 根据应用名称稳定生成占位底色。 */
const placeholderClass = computed(() => {
  const hash = Array.from(props.name).reduce((sum, character) => sum + character.charCodeAt(0), 0);
  return iconColors[hash % iconColors.length];
});

const lucideComponent = computed<FunctionalComponent | null>(() => {
  // img 态接管（引用在且未取流失败）时不渲染内置键
  if (!iconLoadFailed.value && props.iconFileId) return null;
  const key = props.icon?.trim();
  if (!key) return null;
  return (LucideIcons as unknown as Record<string, FunctionalComponent | undefined>)[key] ?? null;
});

const resolvedSrc = ref("");
/** 上传图标取流失败标记：本次会话内不再走 img 分支，回退内置键/占位 */
const iconLoadFailed = ref(false);
let loadSequence = 0;

async function loadIconFile(fileId: string): Promise<void> {
  const sequence = ++loadSequence;
  const cached = objectUrlCache.get(fileId);
  if (cached) {
    resolvedSrc.value = cached;
    return;
  }
  resolvedSrc.value = "";
  try {
    const blob = (await preview_library_file(
      { document_id: fileId },
      { responseType: "blob" }
    )) as Blob;
    if (sequence !== loadSequence) return;
    const url = URL.createObjectURL(blob);
    objectUrlCache.set(fileId, url);
    resolvedSrc.value = url;
    iconLoadFailed.value = false;
  } catch {
    if (sequence === loadSequence) iconLoadFailed.value = true;
  }
}

watch(
  () => props.iconFileId,
  (fileId) => {
    iconLoadFailed.value = false;
    if (fileId) void loadIconFile(fileId);
    else resolvedSrc.value = "";
  },
  { immediate: true }
);

onBeforeUnmount(() => {
  loadSequence++;
});
</script>
