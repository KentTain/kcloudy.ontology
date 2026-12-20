<template>
  <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden">
    <div class="flex min-h-40 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
        <Button class="mt-3" size="sm" type="button" variant="outline" @click="loadSampleData">重试</Button>
      </div>
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!messages.length">
      <div>
        <InboxIcon class="mx-auto size-8 text-muted-foreground" />
        <p class="mt-2 text-sm text-muted-foreground">暂无样本数据；样本经采集写入后在此只读展示。</p>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-lg border" v-else>
      <div class="flex-1 overflow-auto">
        <div
          class="border-b px-4 py-2.5 text-sm last:border-b-0"
          :key="index"
          v-for="(message, index) in messages">
          <span class="mr-2 text-xs text-muted-foreground">#{{ index + 1 }}</span>
          <span class="break-all font-mono text-xs">{{ message }}</span>
        </div>
      </div>
      <p class="shrink-0 border-t bg-muted/20 px-4 py-1.5 text-xs text-muted-foreground">
        样本数据只读展示（写样本沿用既有权限入口）；当前 {{ messages.length }} 条样本消息。
      </p>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, InboxIcon, Loader2Icon } from "@lucide/vue";
import { computed, ref, watch } from "vue";

import { Button } from "@/components";
import { type TopicSampleDataResponse, metadataClient } from "@/ontology/api/om";

const props = defineProps<{
  topicId: string;
}>();

const loading = ref(false);
const errorMessage = ref("");
const response = ref<TopicSampleDataResponse>();

const messages = computed(() => response.value?.sampleData?.messages ?? []);

watch(
  () => props.topicId,
  () => {
    void loadSampleData();
  },
  { immediate: true }
);

async function loadSampleData() {
  if (!props.topicId) {
    return;
  }
  loading.value = true;
  errorMessage.value = "";
  try {
    response.value = await metadataClient.api.topic.getTopicSampleData(props.topicId);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "样本数据加载失败";
  } finally {
    loading.value = false;
  }
}
</script>
