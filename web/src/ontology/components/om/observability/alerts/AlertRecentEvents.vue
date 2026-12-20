<script lang="ts" setup>
import { ChevronDownIcon, FilterIcon, Loader2Icon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import {
  type AlertChangeEvent,
  type AlertEventStatus,
  type AlertTypedEvent,
  type EventSubscription,
  metadataClient,
} from "@/ontology/api/om";
import {
  type AlertOption,
  type RecentEventFilter,
  recentEventFilterOptions,
} from "./alert-options";

const props = defineProps<{
  alert: EventSubscription;
}>();

const loading = ref(false);
const events = ref<AlertTypedEvent[]>([]);
const filter = ref<RecentEventFilter>("all");
const page = ref(1);
const pageSize = ref(10);
const total = ref(0);

const filterOption = computed(
  () => recentEventFilterOptions.find((option) => option.value === filter.value) ?? null
);
const showPrevious = computed(() => page.value > 1);
const showNext = computed(() => page.value * pageSize.value < total.value);

watch(
  () => [props.alert.id, filter.value, page.value, pageSize.value],
  () => {
    void fetchEvents();
  },
  { immediate: true }
);

async function fetchEvents() {
  loading.value = true;
  try {
    const response = await metadataClient.api.alerts.getAlertEvents({
      id: props.alert.id,
      limit: pageSize.value,
      offset: (page.value - 1) * pageSize.value,
      status: filter.value === "all" ? undefined : (filter.value as AlertEventStatus),
    });
    events.value = response.data ?? [];
    total.value = response.paging.total ?? events.value.length;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "最近事件加载失败");
  } finally {
    loading.value = false;
  }
}

function onFilterChange(option: AlertOption<RecentEventFilter> | null) {
  filter.value = option?.value ?? "all";
  page.value = 1;
}

function eventData(event: AlertTypedEvent): Partial<AlertChangeEvent> {
  return (
    event.event ??
    (event as unknown as { changeEvent?: Partial<AlertChangeEvent> }).changeEvent ??
    {}
  );
}

function statusLabel(status?: string) {
  if (status === "successful") {
    return "成功";
  }
  if (status === "failed") {
    return "失败";
  }
  if (status === "pending") {
    return "待处理";
  }
  return "--";
}

function statusClass(status?: string) {
  if (status === "successful") {
    return "border-emerald-200 bg-emerald-50 text-emerald-700";
  }
  if (status === "failed") {
    return "border-red-200 bg-red-50 text-red-700";
  }
  return "border-amber-200 bg-amber-50 text-amber-700";
}

function formatDate(timestamp?: number) {
  if (!timestamp) {
    return "--";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(new Date(timestamp));
}
</script>

<template>
  <div class="grid gap-4">
    <div class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
      <div class="pl-1">
        <h3 class="text-sm font-medium">最近事件</h3>
        <p class="text-sm text-muted-foreground">查看该通知最近处理过的事件、状态和变更描述。</p>
      </div>
      <div class="flex items-center gap-2">
        <FilterIcon class="size-4 text-muted-foreground" />
        <UniversalSelect
          class="w-36"
          placeholder="事件状态"
          :model-value="filterOption"
          :options="[...recentEventFilterOptions]"
          :searchable="false"
          @update:model-value="(option) => onFilterChange(option as AlertOption<RecentEventFilter> | null)" />
      </div>
    </div>

    <div class="flex items-center justify-center gap-2 rounded-md border py-12 text-sm text-muted-foreground" v-if="loading">
      <Loader2Icon class="size-4 animate-spin" />
      正在加载最近事件...
    </div>

    <div class="rounded-md border border-dashed px-3 py-12 text-center text-sm text-muted-foreground" v-else-if="!events.length">暂无最近事件</div>

    <div class="grid gap-3" v-else>
      <Collapsible class="rounded-md border" v-for="(typedEvent, index) in events" :key="`${eventData(typedEvent).id ?? index}-${typedEvent.timestamp ?? ''}`">
        <CollapsibleTrigger class="flex w-full items-center justify-between gap-3 px-4 py-3 text-left">
          <div class="flex min-w-0 items-center gap-3">
            <Badge variant="outline" :class="statusClass(typedEvent.status)">{{ statusLabel(typedEvent.status) }}</Badge>
            <div class="min-w-0">
              <p class="truncate text-sm font-medium">{{ eventData(typedEvent).id ?? "--" }}</p>
              <p class="text-xs text-muted-foreground">{{ eventData(typedEvent).entityType ?? "--" }} · {{ eventData(typedEvent).eventType ?? "--" }}</p>
            </div>
          </div>
          <div class="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">
            {{ formatDate(typedEvent.timestamp ?? eventData(typedEvent).timestamp) }}
            <ChevronDownIcon class="size-4" />
          </div>
        </CollapsibleTrigger>
        <CollapsibleContent class="border-t px-4 py-3">
          <div class="grid gap-3 md:grid-cols-3">
            <div>
              <p class="text-xs text-muted-foreground">实体路径</p>
              <p class="break-all text-sm">{{ eventData(typedEvent).entityFullyQualifiedName ?? "--" }}</p>
            </div>
            <div>
              <p class="text-xs text-muted-foreground">实体 ID</p>
              <p class="break-all text-sm">{{ eventData(typedEvent).entityId ?? "--" }}</p>
            </div>
            <div>
              <p class="text-xs text-muted-foreground">更新用户</p>
              <p class="text-sm">{{ eventData(typedEvent).userName ?? "--" }}</p>
            </div>
          </div>
          <pre
            class="mt-3 max-h-80 overflow-auto rounded-md bg-muted p-3 text-xs"
            v-if="eventData(typedEvent).changeDescription">{{ JSON.stringify(eventData(typedEvent).changeDescription, null, 2) }}</pre>
        </CollapsibleContent>
      </Collapsible>
    </div>

    <div class="flex items-center justify-end gap-2">
      <span class="text-sm text-muted-foreground">第 {{ page }} 页，共 {{ total }} 条</span>
      <Button size="sm" type="button" variant="outline" :disabled="loading || !showPrevious" @click="page -= 1">上一页</Button>
      <Button size="sm" type="button" variant="outline" :disabled="loading || !showNext" @click="page += 1">下一页</Button>
    </div>
  </div>
</template>
