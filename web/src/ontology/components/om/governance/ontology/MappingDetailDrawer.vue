<template>
  <Sheet :open="open" @update:open="handleOpenChange">
    <SheetContent class="flex w-full flex-col overflow-hidden p-0 data-[side=right]:sm:max-w-xl">
      <SheetHeader class="border-b p-5 py-4">
        <SheetTitle class="truncate text-lg">{{ detail?.sourceField || "映射详情" }}</SheetTitle>
        <SheetDescription class="flex items-center gap-2">
          <StatusBadge
            v-if="detail"
            :label="MAPPING_STATUS_META[detail.status]?.label ?? detail.status"
            :tone="MAPPING_STATUS_META[detail.status]?.tone ?? 'secondary'" />
          <span class="truncate">v{{ detail?.version ?? "-" }} · 更新于 {{ formatTime(detail?.updatedAt) }}</span>
        </SheetDescription>
      </SheetHeader>

      <ScrollArea class="min-h-0 flex-1">
        <div class="space-y-5 px-5 pb-5" v-if="detail">
          <div class="flex items-center justify-between gap-2" v-if="canWrite">
            <Button size="sm" variant="outline" data-testid="mapping-detail-edit" @click="emit('edit', detail)">
              <PencilIcon class="size-4" />
              编辑
            </Button>
          </div>

          <div class="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" data-testid="mapping-source-missing" v-if="detail.sourceFieldCheck?.sourceFieldMissing">
            {{ detail.sourceFieldCheck.hint || "来源字段未能核对到元数据实体" }}
          </div>
          <div class="rounded-md border bg-muted/30 px-3 py-2 text-xs text-muted-foreground" v-else>
            来源字段已核对（{{ sourceKindLabel }}：{{ detail.sourceFieldCheck?.fqn }}{{ detail.sourceFieldCheck?.column ? ` · 列 ${detail.sourceFieldCheck.column}` : "" }}）
          </div>

          <section class="space-y-2">
            <h3 class="text-sm font-semibold">基础信息</h3>
            <DescriptionList :items="basicItems" :columns="1" bordered />
          </section>

          <section class="space-y-2">
            <h3 class="text-sm font-semibold">目标属性</h3>
            <template v-if="detail.targetPropertyInfo">
              <DescriptionList
                :items="[
                  { label: '显示名', value: detail.targetPropertyInfo.label || '-' },
                  { label: '定义域', value: detail.targetPropertyInfo.domain.join('、') || '-' },
                  { label: '值域', value: detail.targetPropertyInfo.range.join('、') || '-' },
                ]"
                :columns="1"
                bordered />
            </template>
            <p class="text-sm text-muted-foreground" v-else>{{ detail.targetPropertyId || detail.targetProperty }}（属性信息未找到）</p>
          </section>

          <section class="space-y-2">
            <h3 class="text-sm font-semibold">审核信息</h3>
            <DescriptionList
              :items="[
                { label: '审核人', value: detail.reviewedBy || '未记录' },
                { label: '审核时间', value: detail.reviewedAt ? formatTime(detail.reviewedAt) : '未记录' },
                { label: '审核意见', value: detail.reviewComment || '未记录' },
                { label: '创建人', value: detail.createdBy || '未记录' },
                { label: '创建时间', value: detail.createdAt ? formatTime(detail.createdAt) : '未记录' },
              ]"
              :columns="1"
              bordered />
          </section>

          <section class="space-y-2">
            <h3 class="text-sm font-semibold">修订历史</h3>
            <p class="text-sm text-muted-foreground" v-if="!detail.revisions.length">暂无修订记录；修订历史从上线后开始记录。</p>
            <div class="overflow-hidden rounded-md border" v-else data-testid="mapping-revision-list">
              <div class="grid grid-cols-[3rem_5rem_1fr_1fr] gap-2 border-b bg-muted/30 px-3 py-1.5 text-xs font-medium text-muted-foreground">
                <span>#</span><span>动作</span><span>操作人</span><span>时间</span>
              </div>
              <template :key="revision.id" v-for="revision in detail.revisions">
                <button
                  class="grid w-full grid-cols-[3rem_5rem_1fr_1fr] items-center gap-2 border-b px-3 py-1.5 text-left text-sm hover:bg-muted/40"
                  type="button"
                  @click="toggleSnapshot(revision.id)">
                  <span class="text-muted-foreground">{{ revision.revisionNo }}</span>
                  <span>{{ REVISION_ACTION_LABELS[revision.action] ?? revision.action }}</span>
                  <span class="truncate text-muted-foreground">{{ revision.operatorId }}</span>
                  <span class="truncate text-muted-foreground">{{ formatTime(revision.createdAt) }}</span>
                </button>
                <div class="border-b bg-muted/10 px-3 py-2" v-if="snapshotOpenId === revision.id">
                  <p class="mb-1 text-xs text-muted-foreground" v-if="revision.comment">意见：{{ revision.comment }}</p>
                  <pre class="max-h-48 overflow-auto rounded bg-background px-2 py-1.5 text-xs">{{ formatJson(revision.snapshot) }}</pre>
                </div>
              </template>
            </div>
          </section>

          <Collapsible v-model:open="rawOpen">
            <CollapsibleTrigger class="flex items-center gap-1 text-sm font-semibold">
              <ChevronRightIcon class="size-4 transition-transform" :class="{ 'rotate-90': rawOpen }" />
              原始数据
            </CollapsibleTrigger>
            <CollapsibleContent>
              <pre class="mt-2 max-h-64 overflow-auto rounded-md border bg-muted/10 px-3 py-2 text-xs">{{ formatJson(detail) }}</pre>
            </CollapsibleContent>
          </Collapsible>
        </div>

        <div class="flex min-h-40 items-center justify-center text-sm text-muted-foreground px-5" v-else-if="loading">
          <Loader2Icon class="size-5 animate-spin" />
        </div>
        <div class="px-5 py-6 text-sm text-destructive" v-else-if="errorMessage">{{ errorMessage }}</div>
      </ScrollArea>
    </SheetContent>
  </Sheet>
</template>

<script lang="ts" setup>
import { ChevronRightIcon, Loader2Icon, PencilIcon } from "@lucide/vue";
import { computed, ref } from "vue";

import { DescriptionList, StatusBadge } from "@/components";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import {
  getWorkspaceMappingDetail,
  type MappingStatus,
  type WorkspaceMapping,
  type WorkspaceMappingDetail,
} from "@/ontology/api/governance/workspaceMappings";
import { MAPPING_STATUS_META } from "@/ontology/components/om/governance/ontology/mappingStatusMeta";

defineOptions({ name: "MappingDetailDrawer" });

const REVISION_ACTION_LABELS: Record<string, string> = {
  create: "创建",
  update: "更新",
  review: "审核",
  delete: "删除",
};

const emit = defineEmits<{ edit: [mapping: WorkspaceMappingDetail] }>();

const props = withDefaults(
  defineProps<{
    /** 无写权限隐藏编辑入口 */
    canWrite?: boolean;
  }>(),
  { canWrite: false }
);

const open = ref(false);
const loading = ref(false);
const errorMessage = ref("");
const detail = ref<WorkspaceMappingDetail | null>(null);
const snapshotOpenId = ref<string>();
const rawOpen = ref(false);

const sourceKindLabel = computed(() => {
  const kind = detail.value?.sourceFieldCheck?.kind;
  return kind === "METRIC" ? "指标" : kind === "COLUMN" ? "数据表列" : "自定义";
});

const basicItems = computed(() => [
  { label: "源字段", value: detail.value?.sourceField || "-" },
  { label: "目标属性", value: detail.value?.targetPropertyId || detail.value?.targetProperty || "-" },
  { label: "状态", value: MAPPING_STATUS_META[detail.value?.status as MappingStatus]?.label ?? detail.value?.status ?? "-" },
  { label: "置信度", value: detail.value?.confidence === null || detail.value?.confidence === undefined ? "-" : detail.value.confidence.toFixed(2) },
  { label: "版本", value: detail.value ? `v${detail.value.version}` : "-" },
]);

function formatTime(value?: string | null): string {
  if (!value) {
    return "-";
  }
  const time = new Date(value);
  return Number.isNaN(time.getTime())
    ? value
    : new Intl.DateTimeFormat("zh-CN", { dateStyle: "short", timeStyle: "short" }).format(time);
}

function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

function toggleSnapshot(revisionId: string) {
  snapshotOpenId.value = snapshotOpenId.value === revisionId ? undefined : revisionId;
}

async function openDetail(item: WorkspaceMapping) {
  open.value = true;
  loading.value = true;
  errorMessage.value = "";
  detail.value = null;
  snapshotOpenId.value = undefined;
  rawOpen.value = false;
  try {
    detail.value = await getWorkspaceMappingDetail(item.id);
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : "映射详情加载失败";
  } finally {
    loading.value = false;
  }
}

function handleOpenChange(value: boolean) {
  open.value = value;
}

defineExpose({ openDetail });
</script>
