<template>
  <div class="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden">
    <div class="flex min-h-40 flex-1 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="errorMessage">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <p class="mt-2 text-sm text-muted-foreground">{{ errorMessage }}</p>
        <Button class="mt-3" size="sm" type="button" variant="outline" @click="loadObservability">重试</Button>
      </div>
    </div>

    <div class="flex min-h-40 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else-if="!groups.length">
      <div>
        <InboxIcon class="mx-auto size-8 text-muted-foreground" />
        <p class="mt-2 text-sm text-muted-foreground">暂无可观测结论：尚无数据表针对该工作流配置观测项。</p>
      </div>
    </div>

    <div class="grid min-h-0 flex-1 content-start gap-3 overflow-y-auto pr-1 lg:grid-cols-2" v-else>
      <div class="flex flex-col gap-3 rounded-lg border p-4" :key="group.tableFqn ?? group.tableId ?? index" v-for="(group, index) in groups">
        <div class="flex items-center justify-between gap-3">
          <h3 class="truncate text-sm font-medium" :title="group.tableFqn ?? ''">{{ group.tableFqn || "未命名数据表" }}</h3>
          <Badge class="h-6 shrink-0 px-2 leading-5" variant="secondary">{{ group.entries.length }} 条结论</Badge>
        </div>
        <div
          class="flex flex-col gap-1.5 rounded-md border px-3 py-2 text-sm"
          :key="entryIndex"
          v-for="(entry, entryIndex) in group.entries">
          <div class="flex flex-wrap gap-x-4 gap-y-1" v-if="entryKeys(entry).length">
            <span :key="key" v-for="key in entryKeys(entry)">
              <span class="text-xs text-muted-foreground">{{ key }}：</span>
              <span class="text-sm">{{ formatEntryValue(entry[key]) }}</span>
            </span>
          </div>
          <span class="text-muted-foreground" v-else>{{ formatEntryValue(entry) }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { AlertTriangleIcon, InboxIcon, Loader2Icon } from "@lucide/vue";
import { computed, ref, watch } from "vue";

import { Badge, Button } from "@/components";
import {
  type PipelineObservabilityResponse,
  type PipelineObservabilityTable,
  metadataClient,
} from "@/ontology/api/om";

const props = defineProps<{
  fqn: string;
}>();

const loading = ref(false);
const errorMessage = ref("");
const response = ref<PipelineObservabilityResponse>();
let loadId = 0;

const groups = computed<PipelineObservabilityTable[]>(() => response.value?.data ?? []);

watch(
  () => props.fqn,
  () => {
    void loadObservability();
  },
  { immediate: true }
);

async function loadObservability() {
  if (!props.fqn) {
    return;
  }
  const id = ++loadId;
  loading.value = true;
  errorMessage.value = "";
  try {
    const result = await metadataClient.api.pipeline.getPipelineObservability(props.fqn);
    if (id !== loadId) {
      return;
    }
    response.value = result;
  } catch (error) {
    if (id !== loadId) {
      return;
    }
    errorMessage.value = error instanceof Error ? error.message : "可观测信息加载失败";
  } finally {
    if (id === loadId) {
      loading.value = false;
    }
  }
}

function entryKeys(entry: Record<string, unknown>): string[] {
  return Object.keys(entry).filter((key) => key !== "pipelineFqn");
}

function formatEntryValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}
</script>
