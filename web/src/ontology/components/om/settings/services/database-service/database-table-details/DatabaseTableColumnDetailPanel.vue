<script lang="ts" setup>
import { CircleHelpIcon, Loader2Icon } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { SmartTooltip } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { metadataClient, type TableColumn } from "@/ontology/api/om";
import { isAbortError, tagLabel } from "./database-table-detail-types";
import {
  columnConstraintLabel,
  columnDescription,
  columnDisplayName,
  columnTypeLabel,
} from "./database-table-schema-utils";

interface DetailEntry {
  key: string;
  label: string;
  value: string;
}

interface ProfileMetric {
  key: string;
  label: string;
  tooltip: string;
  value: string;
}

const props = defineProps<{
  column?: TableColumn;
  open: boolean;
}>();

defineEmits<{
  "update:open": [value: boolean];
}>();

const activeColumn = ref<TableColumn>();
const loading = ref(false);
let abortController: AbortController | undefined;

const title = computed(() => columnDisplayName(activeColumn.value ?? { name: "-" }));
const description = computed(() =>
  activeColumn.value ? columnDescription(activeColumn.value) : ""
);
const classificationTags = computed(() =>
  (activeColumn.value?.tags ?? []).filter((tag) => !isGlossaryTag(tag))
);
const glossaryTags = computed(() =>
  (activeColumn.value?.tags ?? []).filter((tag) => isGlossaryTag(tag))
);
const profileMetrics = computed<ProfileMetric[]>(() => {
  const profile = activeColumn.value?.profile;

  return [
    {
      key: "uniqueProportion",
      label: "唯一性",
      tooltip: "列中唯一值的百分比",
      value: formatProfilePercentage(profile?.uniqueProportion),
    },
    {
      key: "nullProportion",
      label: "空性",
      tooltip: "列中空值的百分比",
      value: formatProfilePercentage(profile?.nullProportion),
    },
    {
      key: "distinctProportion",
      label: "去重",
      tooltip: "列中不同值的百分比",
      value: formatProfilePercentage(profile?.distinctProportion),
    },
    {
      key: "valuesCount",
      label: "值数量",
      tooltip: "列中值的总数",
      value: formatProfileNumber(profile?.valuesCount),
    },
  ];
});
const detailEntries = computed<DetailEntry[]>(() => {
  const column = activeColumn.value;
  if (!column) {
    return [];
  }

  return [
    {
      key: "name",
      label: "名称",
      value: column.name || "-",
    },
    {
      key: "displayName",
      label: "显示名称",
      value: column.displayName || "-",
    },
    {
      key: "fullyQualifiedName",
      label: "FQN",
      value: column.fullyQualifiedName || "-",
    },
    {
      key: "dataType",
      label: "类型",
      value: columnTypeLabel(column),
    },
    {
      key: "constraint",
      label: "约束类型",
      value: columnConstraintLabel(column.constraint),
    },
    {
      key: "ordinalPosition",
      label: "位置",
      value: formatValue(column.ordinalPosition),
    },
    {
      key: "children",
      label: "子列",
      value: formatValue(column.children?.length ?? 0),
    },
    {
      key: "dataLength",
      label: "数据长度",
      value: formatValue(column.dataLength),
    },
    {
      key: "profileTimestamp",
      label: "配置文件时间",
      value: formatDateTime(column.profile?.timestamp),
    },
    {
      key: "customMetrics",
      label: "自定义指标",
      value: formatValue(column.customMetrics?.length ?? 0),
    },
  ];
});

watch(
  () => props.column,
  (column) => {
    activeColumn.value = column;
  },
  { immediate: true }
);

watch(
  [() => props.open, () => props.column?.fullyQualifiedName || props.column?.name],
  ([open]) => {
    abortController?.abort();
    if (!open) {
      return;
    }
    void loadColumnDetails();
  }
);

onBeforeUnmount(() => {
  abortController?.abort();
});

async function loadColumnDetails() {
  const fqn = props.column?.fullyQualifiedName || props.column?.name;
  if (!fqn) {
    return;
  }
  const targetColumnKey = fqn;

  const controller = new AbortController();
  abortController = controller;
  loading.value = true;

  try {
    const latestColumn = await metadataClient.api.table.getColumnByName(fqn, {
      entityType: "table",
      fields: "tags,customMetrics,extension,profile",
      signal: controller.signal,
    });
    const currentColumnKey = props.column?.fullyQualifiedName || props.column?.name;
    if (currentColumnKey === targetColumnKey) {
      activeColumn.value = mergeColumnDetails(activeColumn.value, latestColumn);
    }
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "列详情加载失败");
    }
  } finally {
    if (abortController === controller) {
      loading.value = false;
      abortController = undefined;
    }
  }
}

function mergeColumnDetails(current: TableColumn | undefined, latestColumn: TableColumn) {
  const merged = {
    ...current,
    ...latestColumn,
  };

  if (!latestColumn.tags?.length && current?.tags?.length) {
    merged.tags = current.tags;
  }
  if (!latestColumn.children?.length && current?.children?.length) {
    merged.children = current.children;
  }
  if (!latestColumn.customMetrics?.length && current?.customMetrics?.length) {
    merged.customMetrics = current.customMetrics;
  }

  return merged;
}

function isGlossaryTag(tag: NonNullable<TableColumn["tags"]>[number]) {
  return tag.source?.toLowerCase() === "glossary";
}

function formatProfilePercentage(value?: number | null) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "--";
  }
  return `${Math.round(value * 100)}%`;
}

function formatProfileNumber(value?: number | null) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "--";
  }
  return new Intl.NumberFormat("zh-CN").format(value);
}

function formatDateTime(value?: number) {
  if (!value) {
    return "-";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatValue(value: unknown) {
  if (value === undefined || value === null || value === "") {
    return "-";
  }
  return String(value);
}
</script>

<template>
  <Sheet :open="open" @update:open="(value) => $emit('update:open', value)">
    <SheetContent class="gap-0 data-[side=right]:sm:max-w-4xl">
      <SheetHeader class="shrink-0 border-b pr-12">
        <SheetTitle>详情 - {{ title }}</SheetTitle>
      </SheetHeader>

      <div class="min-h-0 flex-1 overflow-y-auto px-4 py-4" v-if="activeColumn">
        <div class="flex flex-col gap-5 pb-2">
          <div class="flex items-center gap-2 rounded-md border bg-muted/30 px-3 py-2 text-sm text-muted-foreground" v-if="loading">
            <Loader2Icon class="size-4 animate-spin" />
            正在加载列详情
          </div>

          <div class="flex flex-col gap-2">
            <h3 class="text-sm font-medium">详细字段</h3>
            <div class="overflow-hidden rounded-md border">
              <div
                class="grid grid-cols-[140px_1fr] text-sm"
                v-for="(entry, index) in detailEntries"
                :key="entry.key"
                :class="{ 'border-b': index < detailEntries.length - 1 }">
                <div class="border-r bg-muted/30 px-3 py-2 font-medium text-muted-foreground">{{ entry.label }}</div>
                <div class="min-w-0 break-all px-3 py-2">{{ entry.value }}</div>
              </div>
            </div>
          </div>

          <div class="flex flex-col gap-2">
            <h3 class="text-sm font-medium">描述</h3>
            <p class="whitespace-pre-wrap wrap-break-word rounded-md border bg-muted/30 p-3 text-sm leading-6">
              {{ description || "暂无描述" }}
            </p>
          </div>

          <div class="flex flex-col gap-2">
            <h3 class="text-sm font-medium">键配置文件指标</h3>
            <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <div class="rounded-md border bg-muted/30 p-3" v-for="metric in profileMetrics" :key="metric.key">
                <div class="flex items-center gap-1">
                  <span class="text-xs font-medium text-muted-foreground">{{ metric.label }}</span>
                  <SmartTooltip content-side="top" :content="metric.tooltip">
                    <CircleHelpIcon class="size-3.5 text-muted-foreground/80" />
                  </SmartTooltip>
                </div>
                <p class="mt-1.5 text-base font-semibold">{{ metric.value }}</p>
              </div>
            </div>
          </div>

          <div class="grid gap-4 md:grid-cols-1">
            <div class="flex flex-col gap-2">
              <h3 class="text-sm font-medium">术语</h3>
              <div class="flex min-h-10 flex-wrap items-center gap-1.5 rounded-md border bg-muted/30 p-3">
                <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" variant="outline" v-for="tag in glossaryTags" :key="tag.tagFQN || tag.name">
                  <span class="truncate">{{ tagLabel(tag) }}</span>
                </Badge>
                <span class="text-sm text-muted-foreground" v-if="!glossaryTags.length">-</span>
              </div>
            </div>

            <div class="flex flex-col gap-2">
              <h3 class="text-sm font-medium">标签</h3>
              <div class="flex min-h-10 flex-wrap items-center gap-1.5 rounded-md border bg-muted/30 p-3">
                <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" variant="outline" v-for="tag in classificationTags" :key="tag.tagFQN || tag.name">
                  <span class="truncate">{{ tagLabel(tag) }}</span>
                </Badge>
                <span class="text-sm text-muted-foreground" v-if="!classificationTags.length">-</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="min-h-0 flex-1 overflow-y-auto px-4 py-4" v-else>
        <p class="text-sm text-muted-foreground">暂无列详情</p>
      </div>
    </SheetContent>
  </Sheet>
</template>
