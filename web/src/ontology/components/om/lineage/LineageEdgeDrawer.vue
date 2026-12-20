<script lang="ts" setup>
import { PlusIcon, XIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Select, Textarea } from "@/components";
import { Button } from "@/components/ui/button";
import {
  Drawer,
  DrawerContent,
  DrawerDescription,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import type { ColumnLineage } from "@/ontology/api/om";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import { getLineageChildren } from "./lineage-layout";

interface ColumnOption {
  label: string;
  value: string;
}

interface ColumnRow {
  from: string;
  key: string;
  to: string;
}

const store = useMetadataLineageStore();

const open = computed({
  get: () => Boolean(store.selectedEdge),
  set: (value) => {
    if (!value) {
      store.clearSelection();
    }
  },
});

const edge = computed(() => store.selectedEdge);
const pipeline = computed(() => edge.value?.data.pipeline ?? edge.value?.data.extraInfo?.pipeline);
// 管线撰写边（source 非 Manual）只读；OM 形态 PUT 给手工边归因 pipeline 引用，source=Manual 仍可编辑
const isPipelineAuthored = computed(() => {
  const source = edge.value?.data.source;
  return Boolean(source && source !== "Manual");
});
const isEditable = computed(
  () => store.isEditMode && Boolean(edge.value) && !isPipelineAuthored.value
);

const descriptionDraft = ref("");
const fromColumnValue = ref<string | null>(null);
const toColumnValue = ref<string | null>(null);

const sourceColumns = computed(() => columnOptions(edge.value?.source));
const targetColumns = computed(() => columnOptions(edge.value?.target));
const columnRows = computed<ColumnRow[]>(() =>
  (edge.value?.data.columns ?? []).map((lineage) => ({
    from: fromColumnsOf(lineage).join("、"),
    key: columnRowKey(lineage),
    to: lineage.toColumn ?? "",
  }))
);

watch(
  () => edge.value?.id,
  () => {
    descriptionDraft.value = edge.value?.data.description ?? "";
    fromColumnValue.value = null;
    toColumnValue.value = null;
  },
  { immediate: true }
);

function endpointLabel(
  endpoint: string | { fqnHash?: string; fullyQualifiedName?: string; id?: string }
) {
  return typeof endpoint === "string"
    ? endpoint
    : endpoint.fullyQualifiedName || endpoint.id || endpoint.fqnHash || "未知实体";
}

function columnOptions(nodeId: string | undefined): ColumnOption[] {
  const node = store.nodes.find((item) => item.id === nodeId);
  return getLineageChildren(node?.data.entity)
    .filter((child) => Boolean(child.name))
    .map((child) => ({
      label: child.displayName || child.name || child.fullyQualifiedName || "未命名字段",
      value: child.name,
    }));
}

function fromColumnsOf(lineage: ColumnLineage) {
  const fromColumns = lineage.fromColumns?.length
    ? lineage.fromColumns
    : lineage.fromColumn
      ? [lineage.fromColumn]
      : [];
  return fromColumns.filter(Boolean);
}

function columnRowKey(lineage: ColumnLineage) {
  return `${fromColumnsOf(lineage).join("|")}::${lineage.toColumn ?? ""}`;
}

function commitDescription() {
  if (!edge.value || !isEditable.value) {
    return;
  }
  const next = descriptionDraft.value.trim();
  if ((edge.value.data.description ?? "") === next) {
    return;
  }
  if (!next && edge.value.data.description) {
    toast.info("描述保存后不会真正清空（原值保留），如需清除请删除整条边后重建");
  }
  store.updateLineageEdgeDetails(edge.value.id, { description: next });
}

function addColumnMapping() {
  if (!edge.value || !isEditable.value) {
    return;
  }
  const from = fromColumnValue.value;
  const to = toColumnValue.value;
  if (!from || !to) {
    toast.error("请先选择来源列与目标列");
    return;
  }
  const existing = edge.value.data.columns ?? [];
  const duplicated = existing.some(
    (lineage) => lineage.toColumn === to && fromColumnsOf(lineage).includes(from)
  );
  if (duplicated) {
    toast.info("该列级映射已存在");
    return;
  }
  const next: ColumnLineage[] = [...existing, { fromColumns: [from], toColumn: to }];
  store.updateLineageEdgeDetails(edge.value.id, { columnsLineage: next });
  fromColumnValue.value = null;
  toColumnValue.value = null;
}

function removeColumnRow(row: ColumnRow) {
  if (!edge.value || !isEditable.value) {
    return;
  }
  const next = (edge.value.data.columns ?? []).filter(
    (lineage) => columnRowKey(lineage) !== row.key
  );
  if (!next.length) {
    toast.info("映射清空后保存不会真正生效（原值保留），如需清除请删除整条边后重建");
  }
  store.updateLineageEdgeDetails(edge.value.id, { columnsLineage: next });
}

function removeEdge() {
  if (!edge.value || !isEditable.value) {
    return;
  }
  const label = `${endpointLabel(edge.value.data.fromEntity)} → ${endpointLabel(edge.value.data.toEntity)}`;
  if (!globalThis.confirm(`确定删除血缘边「${label}」吗？删除将在保存后生效。`)) {
    return;
  }
  store.removeLineageEdge(edge.value.id);
}
</script>

<template>
  <Drawer direction="right" v-model:open="open" :should-scale-background="false">
    <DrawerContent class="h-screen w-[420px] max-w-[90vw] sm:max-w-[420px]">
      <DrawerHeader class="flex-row items-start justify-between border-b">
        <div>
          <DrawerTitle>血缘边详情</DrawerTitle>
          <DrawerDescription>{{ store.selectedEdge?.data.source || "Lineage" }}</DrawerDescription>
        </div>
        <Button size="icon" type="button" variant="ghost" @click="store.clearSelection">
          <XIcon class="size-4" />
        </Button>
      </DrawerHeader>
      <div class="min-h-0 flex-1 space-y-5 overflow-auto p-4 text-sm" v-if="store.selectedEdge">
        <div class="rounded-md border border-dashed border-primary/50 bg-primary/5 px-3 py-2 text-xs text-primary" v-if="isEditable">
          编辑态修改仅在保存后生效，取消编辑将丢弃。
        </div>

        <section>
          <div class="text-xs font-medium uppercase text-muted-foreground">来源实体</div>
          <p class="mt-1 break-all">{{ endpointLabel(store.selectedEdge.data.fromEntity) }}</p>
        </section>
        <section>
          <div class="text-xs font-medium uppercase text-muted-foreground">目标实体</div>
          <p class="mt-1 break-all">{{ endpointLabel(store.selectedEdge.data.toEntity) }}</p>
        </section>

        <section>
          <div class="text-xs font-medium uppercase text-muted-foreground">描述</div>
          <Textarea
            class="mt-1 min-h-16"
            placeholder="描述这条血缘关系"
            v-if="isEditable"
            v-model="descriptionDraft"
            @blur="commitDescription" />
          <p class="mt-1 text-muted-foreground" v-else>{{ store.selectedEdge.data.description || "暂无描述" }}</p>
        </section>

        <section v-if="pipeline">
          <div class="text-xs font-medium uppercase text-muted-foreground">Pipeline / Stored Procedure</div>
          <p class="mt-1">{{ pipeline.displayName || pipeline.name }}</p>
          <p class="mt-1 text-xs text-muted-foreground" v-if="isPipelineAuthored">采集管线撰写边，编辑态不可修改。</p>
        </section>

        <section>
          <div class="text-xs font-medium uppercase text-muted-foreground">SQL</div>
          <pre class="mt-2 max-h-64 overflow-auto rounded-md bg-muted p-3 text-xs">{{ store.selectedEdge.data.sqlQuery || "暂无 SQL" }}</pre>
        </section>

        <section>
          <div class="text-xs font-medium uppercase text-muted-foreground">列级血缘</div>
          <div class="mt-2 space-y-1.5" v-if="columnRows.length">
            <div
              class="flex items-center justify-between gap-2 rounded bg-muted/60 px-2.5 py-1.5"
              v-for="row in columnRows"
              :key="row.key">
              <span class="min-w-0 truncate text-xs">{{ row.from }} → {{ row.to }}</span>
              <Button
                class="size-5 shrink-0"
                size="icon"
                title="移除该列级映射"
                type="button"
                variant="ghost"
                v-if="isEditable"
                @click="removeColumnRow(row)">
                <XIcon class="size-3" />
              </Button>
            </div>
          </div>
          <p class="mt-1 text-muted-foreground" v-else>暂无列级映射</p>

          <div class="mt-3 space-y-2 rounded-md border bg-muted/30 p-3" v-if="isEditable">
            <div class="text-xs font-medium">添加列级映射</div>
            <Select
              class="w-full"
              empty-text="来源实体暂无字段"
              label-key="label"
              placeholder="选择来源列"
              value-key="value"
              :model-value="fromColumnValue"
              :options="sourceColumns"
              @update:model-value="fromColumnValue = $event as string | null">
              <template #trigger="{ selectedOption }">
                <span class="truncate text-sm">{{ selectedOption?.label || "选择来源列" }}</span>
              </template>
            </Select>
            <Select
              class="w-full"
              empty-text="目标实体暂无字段"
              label-key="label"
              placeholder="选择目标列"
              value-key="value"
              :model-value="toColumnValue"
              :options="targetColumns"
              @update:model-value="toColumnValue = $event as string | null">
              <template #trigger="{ selectedOption }">
                <span class="truncate text-sm">{{ selectedOption?.label || "选择目标列" }}</span>
              </template>
            </Select>
            <Button class="w-full" size="sm" type="button" variant="outline" @click="addColumnMapping">
              <PlusIcon class="size-4" />
              添加映射
            </Button>
          </div>
        </section>

        <section v-if="isEditable">
          <Button class="w-full" size="sm" type="button" variant="destructive" @click="removeEdge">
            <XIcon class="size-4" />
            删除这条血缘边
          </Button>
        </section>
      </div>
    </DrawerContent>
  </Drawer>
</template>
