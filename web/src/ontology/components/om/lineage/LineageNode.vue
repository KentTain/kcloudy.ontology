<script lang="ts" setup>
import { Handle, Position } from "@vue-flow/core";
import { ChevronDownIcon, ChevronRightIcon, MinusIcon, PlusIcon } from "lucide-vue-next";
import { computed, ref } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { LineageChildData, LineageDirection, LineageGraphNode } from "@/ontology/api/om";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import LineageEntityIcon from "./LineageEntityIcon.vue";
import { displayEntityName, getLineageChildren } from "./lineage-layout";

const props = defineProps<{
  data: LineageGraphNode["data"];
  selected?: boolean;
}>();

const store = useMetadataLineageStore();
const columnsExpanded = ref(false);
const showColumnsWithLineageOnly = ref(true);
const entity = computed(() => props.data.entity);
const allChildren = computed(() => getLineageChildren(entity.value));
const isCompact = computed(
  () => !props.data.isRootNode && !props.data.isUpstreamNode && !props.data.isDownstreamNode
);
const isLoadMore = computed(
  () => String(entity.value.entityType ?? entity.value.type ?? "") === "load_more"
);
const canUseExpandCollapse = computed(() => store.platformView === "None" && !store.isEditMode);
const isPendingNode = computed(() => store.pendingNodeIds.has(props.data.nodeId));
const isTraced = computed(() => store.traceNodes.has(props.data.nodeId));
const columnsWithLineage = computed(() => new Set(props.data.columnsHavingLineage ?? []));
const hasColumnLineage = computed(() => columnsWithLineage.value.size > 0);
const isChildrenExpanded = computed(() => columnsExpanded.value);
const visibleChildren = computed(() => {
  if (!showColumnsWithLineageOnly.value || !hasColumnLineage.value) {
    return allChildren.value;
  }

  return allChildren.value.filter((child) => columnHasLineage(child));
});
const canExpandDownstream = computed(
  () =>
    !isLoadMore.value &&
    canUseExpandCollapse.value &&
    !props.data.hasOutgoers &&
    !entity.value.downstreamExpandPerformed &&
    (props.data.paging?.entityDownstreamCount ?? 0) > 0
);
const canExpandUpstream = computed(
  () =>
    !isLoadMore.value &&
    canUseExpandCollapse.value &&
    !props.data.hasIncomers &&
    !entity.value.upstreamExpandPerformed &&
    ((props.data.paging?.entityUpstreamCount ?? 0) > 0 ||
      Boolean(entity.value.upstreamLineage?.length))
);
const canCollapseDownstream = computed(
  () =>
    !isLoadMore.value &&
    canUseExpandCollapse.value &&
    props.data.hasOutgoers &&
    (props.data.isDownstreamNode || props.data.isRootNode)
);
const canCollapseUpstream = computed(
  () =>
    !isLoadMore.value &&
    canUseExpandCollapse.value &&
    props.data.hasIncomers &&
    (props.data.isUpstreamNode || props.data.isRootNode)
);

function entityTypeLabel(value?: string) {
  const labels: Record<string, string> = {
    apiEndpoint: "API",
    chart: "图表",
    dashboard: "仪表盘",
    database: "数据库",
    databaseSchema: "Schema",
    dataProduct: "数据产品",
    domain: "域",
    load_more: "加载更多",
    mlmodel: "模型",
    pipeline: "采集任务",
    searchIndex: "索引",
    service: "服务",
    storedProcedure: "存储过程",
    table: "数据表",
    topic: "主题",
  };

  return labels[value ?? ""] ?? value ?? "实体";
}

function childDisplayName(child: LineageChildData) {
  return child.displayName || child.name || child.fullyQualifiedName || "未命名字段";
}

function childHandleId(child: LineageChildData) {
  return child.fullyQualifiedName || child.name;
}

function columnHasLineage(child: LineageChildData) {
  const handle = childHandleId(child);
  return Array.from(columnsWithLineage.value).some(
    (column) =>
      column === handle ||
      column === child.name ||
      Boolean(child.fullyQualifiedName && column.endsWith(`.${child.name}`))
  );
}

function toggleChildren(event: MouseEvent) {
  event.stopPropagation();
  columnsExpanded.value = !columnsExpanded.value;
}

function toggleLineageOnly(event: MouseEvent) {
  event.stopPropagation();
  showColumnsWithLineageOnly.value = !showColumnsWithLineageOnly.value;
}

function expandLineage(event: MouseEvent, direction: LineageDirection, depth = 1) {
  event.stopPropagation();
  store.loadDirectionalLineage(direction, entity.value, depth);
}

function collapseLineage(event: MouseEvent, direction: LineageDirection) {
  event.stopPropagation();
  store.collapseLineage(entity.value, direction);
}
</script>

<template>
  <div
    :class="cn(
      isLoadMore
        ? 'group relative w-45 cursor-pointer rounded-md border border-dashed bg-muted/40 text-foreground shadow-xs transition-colors hover:border-primary'
        : isCompact
        ? 'group relative w-100 rounded-md border bg-background text-foreground shadow-xs transition-colors'
        : 'group relative w-100 rounded-lg border bg-background text-foreground shadow-sm transition-colors',
      data.isRootNode && 'border-primary shadow-md ring-2 ring-primary/20',
      data.isDataQualityNode && 'border-amber-500/70 ring-2 ring-amber-500/20',
      isPendingNode && 'border-dashed border-primary/60 shadow-sm',
      isTraced && !selected && 'border-primary/70 shadow-md',
      selected && 'border-primary',
    )">
    <Button
      class="absolute -left-4 top-1/2 z-10 h-7 w-7 -translate-y-1/2 rounded-full border bg-background shadow-sm"
      size="icon"
      title="展开上游"
      type="button"
      variant="secondary"
      v-if="canExpandUpstream"
      @click="expandLineage($event, 'upstream')">
      <PlusIcon class="size-3.5" />
    </Button>
    <Button
      class="absolute -left-4 top-1/2 z-10 h-7 w-7 -translate-y-1/2 rounded-full border bg-background shadow-sm"
      size="icon"
      title="折叠上游"
      type="button"
      variant="secondary"
      v-else-if="canCollapseUpstream"
      @click="collapseLineage($event, 'upstream')">
      <MinusIcon class="size-3.5" />
    </Button>
    <Handle class="size-2.5! border-background! bg-muted-foreground!" type="target" :position="Position.Left" />
    <div :class="cn('flex items-center gap-3 px-3 py-2.5', !isCompact && !isLoadMore && 'border-b')">
      <div :class="cn('mt-0.5 flex shrink-0 items-center justify-center rounded-md bg-muted/70', isCompact ? 'size-7' : 'size-8')">
        <LineageEntityIcon :entity="entity" :size="isCompact ? 'sm' : 'md'" />
      </div>
      <div class="min-w-0 flex-1">
        <div :class="cn('truncate font-semibold', isCompact ? 'text-xs' : 'text-sm')" :title="displayEntityName(entity)">
          {{ isLoadMore ? `加载更多 ${entity.pagination_data?.childrenLength ?? ""}` : displayEntityName(entity) }}
        </div>
        <div class="mt-1 flex items-center gap-1.5" v-if="!isCompact && !isLoadMore">
          <Badge class="h-6 px-2 leading-5 rounded-lg" variant="secondary">{{ entityTypeLabel(String(entity.entityType ?? entity.type ?? "")) }}</Badge>
          <Badge class="h-6 px-2 leading-5 rounded-lg" variant="default" v-if="data.isRootNode">中心</Badge>
          <Badge class="h-6 px-2 leading-5 rounded-lg border-amber-500/40 bg-amber-500/10 text-amber-700" v-if="data.isDataQualityNode">质控</Badge>
          <Badge class="h-6 px-2 leading-5 rounded-lg border-dashed border-primary/50 bg-primary/10 text-primary" v-if="isPendingNode">未保存</Badge>
        </div>
      </div>
    </div>
    <div class="space-y-2 px-3 py-2.5 text-xs" v-if="!isCompact && !isLoadMore">
      <div class="truncate text-muted-foreground" :title="entity.fullyQualifiedName">
        {{ entity.fullyQualifiedName || "无路径" }}
      </div>
      <div class="grid grid-cols-2 gap-2 text-muted-foreground">
        <span>上游 {{ data.paging?.entityUpstreamCount ?? 0 }}</span>
        <span>下游 {{ data.paging?.entityDownstreamCount ?? 0 }}</span>
      </div>
      <div class="space-y-1 border-t pt-2" v-if="allChildren.length">
        <div class="flex items-center justify-between gap-2">
          <button class="flex min-w-0 items-center gap-1 text-muted-foreground hover:text-foreground" type="button" @click="toggleChildren">
            <ChevronDownIcon class="size-3.5" v-if="isChildrenExpanded" />
            <ChevronRightIcon class="size-3.5" v-else />
            <span class="truncate">{{ isChildrenExpanded ? "收起字段" : `字段 ${allChildren.length}` }}</span>
          </button>
          <button
            class="shrink-0 text-muted-foreground hover:text-foreground"
            type="button"
            v-if="hasColumnLineage && isChildrenExpanded"
            @click="toggleLineageOnly">
            {{ showColumnsWithLineageOnly ? "全部" : "仅血缘" }}
          </button>
        </div>
        <div class="max-h-64 space-y-1 overflow-auto pr-1" v-if="isChildrenExpanded">
          <div
            class="relative truncate rounded bg-muted/70 px-2 py-1.5"
            v-for="child in visibleChildren"
            :key="childHandleId(child)"
            :class="columnHasLineage(child) ? 'bg-primary/10 text-primary' : ''"
            :title="child.description || childDisplayName(child)"
            @click="$event.stopPropagation()">
            <Handle
              class="left-0! size-2! border-background! bg-primary!"
              type="target"
              v-if="data.isColumnLineageEnabled"
              :id="childHandleId(child)"
              :position="Position.Left" />
            <span class="truncate">{{ childDisplayName(child) }}</span>
            <span class="ml-1 text-muted-foreground" v-if="child.dataType">{{ child.dataType }}</span>
            <Handle
              class="right-0! size-2! border-background! bg-primary!"
              type="source"
              v-if="data.isColumnLineageEnabled"
              :id="childHandleId(child)"
              :position="Position.Right" />
          </div>
          <div class="rounded bg-muted/60 px-2 py-1 text-muted-foreground" v-if="visibleChildren.length === 0">当前节点暂无列级血缘字段</div>
        </div>
      </div>
    </div>
    <Handle class="size-2.5! border-background! bg-muted-foreground!" type="source" :position="Position.Right" />
    <Button
      class="absolute -right-4 top-1/2 z-10 h-7 w-7 -translate-y-1/2 rounded-full border bg-background shadow-sm"
      size="icon"
      title="展开下游"
      type="button"
      variant="secondary"
      v-if="canExpandDownstream"
      @click="expandLineage($event, 'downstream')">
      <PlusIcon class="size-3.5" />
    </Button>
    <Button
      class="absolute -right-4 top-1/2 z-10 h-7 w-7 -translate-y-1/2 rounded-full border bg-background shadow-sm"
      size="icon"
      title="折叠下游"
      type="button"
      variant="secondary"
      v-else-if="canCollapseDownstream"
      @click="collapseLineage($event, 'downstream')">
      <MinusIcon class="size-3.5" />
    </Button>
  </div>
</template>
