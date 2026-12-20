<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { InfoIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  type AlertDiagnosticInfo,
  type EventSubscription,
  metadataClient,
} from "@/ontology/api/om";

const props = defineProps<{
  alert: EventSubscription;
}>();

const loading = ref(false);
const diagnostic = ref<AlertDiagnosticInfo>();

const items = computed(() => [
  {
    description: "系统中事件的最新偏移量。",
    key: "最新偏移量",
    value: diagnostic.value?.latestOffset,
  },
  {
    description: "事件订阅的当前偏移量。",
    key: "当前偏移量",
    value: diagnostic.value?.currentOffset,
  },
  {
    description: "事件订阅开始处理时的初始偏移量。",
    key: "起始偏移量",
    value: diagnostic.value?.startingOffset,
  },
  {
    description: "该通知成功处理的事件数。",
    key: "成功事件",
    value: diagnostic.value?.successfulEventsCount,
  },
  {
    description: "该通知处理失败的事件数。",
    key: "失败事件",
    value: diagnostic.value?.failedEventsCount,
  },
  {
    description: "该通知仍待处理的事件数。",
    key: "待处理事件",
    value: diagnostic.value?.pendingEventsCount,
  },
  {
    description: "该通知已记录的事件总数。",
    key: "事件总数",
    value: diagnostic.value?.totalEventsCount,
  },
  {
    description: "与该通知相关但尚未处理的事件数。",
    key: "相关未处理事件",
    value: diagnostic.value?.relevantUnprocessedEventsCount,
  },
  {
    description: "系统中尚未处理的事件总数。",
    key: "未处理事件总数",
    value: diagnostic.value?.totalUnprocessedEventsCount,
  },
  {
    description: "指示是否所有事件都已处理。",
    key: "已处理所有事件",
    value: diagnostic.value?.hasProcessedAllEvents,
  },
]);

watch(
  () => props.alert.fullyQualifiedName,
  () => {
    void fetchDiagnosticInfo();
  },
  { immediate: true }
);

async function fetchDiagnosticInfo() {
  if (!props.alert.fullyQualifiedName) {
    return;
  }

  loading.value = true;
  try {
    diagnostic.value = await metadataClient.api.alerts.getAlertDiagnosticInfo(
      props.alert.fullyQualifiedName
    );
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "诊断信息加载失败");
  } finally {
    loading.value = false;
  }
}

function formatValue(value: unknown) {
  if (typeof value === "boolean") {
    return value ? "Yes" : "No";
  }
  if (value === undefined || value === null || value === "") {
    return "--";
  }
  return String(value);
}
</script>

<template>
  <div class="rounded-md border p-4">
    <div class="grid gap-4 md:grid-cols-2" v-if="loading">
      <div class="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-3 rounded-md border p-3" v-for="index in 10" :key="index">
        <div class="flex min-w-0 items-center gap-1">
          <Skeleton class="h-4 w-28" />
          <Skeleton class="size-3.5 shrink-0 rounded-full" />
        </div>
        <Skeleton class="ml-auto h-4 w-20" />
      </div>
    </div>
    <div class="grid gap-4 md:grid-cols-2" v-else>
      <div class="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] gap-3 rounded-md border p-3" v-for="item in items" :key="item.key">
        <div class="flex min-w-0 items-center gap-1 text-sm text-muted-foreground">
          <span class="truncate">{{ item.key }}</span>
          <Tooltip>
            <TooltipTrigger as-child>
              <InfoIcon class="size-3.5 shrink-0" />
            </TooltipTrigger>
            <TooltipContent>{{ item.description }}</TooltipContent>
          </Tooltip>
        </div>
        <div class="min-w-0 truncate text-sm font-medium text-right">{{ formatValue(item.value) }}</div>
      </div>
    </div>
  </div>
</template>
