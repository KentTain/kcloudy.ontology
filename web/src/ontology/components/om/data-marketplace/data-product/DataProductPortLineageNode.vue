<script lang="ts" setup>
import { Handle, Position } from "@vue-flow/core";
import { computed } from "vue";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { LineageNodeData } from "@/ontology/api/om";
import LineageEntityIcon from "@/ontology/components/om/lineage/LineageEntityIcon.vue";

type NodeDirection = "center" | "input" | "output";

interface PortLineageNodeData {
  direction: NodeDirection;
  entity: LineageNodeData;
  label: string;
}

const props = defineProps<{
  data: PortLineageNodeData;
  selected?: boolean;
}>();

const entityTypeLabels: Record<string, string> = {
  apiCollection: "API 集合",
  apiEndpoint: "API",
  chart: "图表",
  dashboard: "仪表盘",
  database: "数据库",
  databaseSchema: "Schema",
  dataProduct: "数据产品",
  mlmodel: "模型",
  pipeline: "采集任务",
  searchIndex: "索引",
  storedProcedure: "存储过程",
  table: "数据表",
  topic: "主题",
};

const directionLabels: Record<NodeDirection, string> = {
  center: "中心",
  input: "输入",
  output: "输出",
};

const nodeClass = computed(() =>
  cn(
    "group relative min-h-24 rounded-lg border bg-background text-foreground shadow-xs transition-colors",
    props.data.direction === "center"
      ? "w-60 border-primary shadow-md ring-2 ring-primary/20"
      : "w-56",
    props.data.direction === "input" && "border-l-4 border-l-sky-500",
    props.data.direction === "output" && "border-l-4 border-l-emerald-500",
    props.selected && "border-primary shadow-md ring-2 ring-primary/20"
  )
);

const iconClass = computed(() => {
  switch (props.data.direction) {
    case "center":
      return "bg-primary/10";
    case "input":
      return "bg-sky-500/10";
    default:
      return "bg-emerald-500/10";
  }
});

const entityTypeLabel = computed(
  () =>
    entityTypeLabels[String(props.data.entity.entityType ?? props.data.entity.type ?? "")] ??
    props.data.entity.entityType ??
    props.data.entity.type ??
    "实体"
);

const fullyQualifiedName = computed(
  () => props.data.entity.fullyQualifiedName || props.data.entity.name || "无路径"
);

void [
  Badge,
  Handle,
  LineageEntityIcon,
  Position,
  directionLabels,
  entityTypeLabel,
  fullyQualifiedName,
  iconClass,
  nodeClass,
];
</script>

<template>
  <div :class="nodeClass">
    <Handle class="size-2.5! border-background! bg-muted-foreground!" type="target" v-if="data.direction !== 'input'" :position="Position.Left" />
    <div class="flex items-center gap-3 border-b px-3 py-2.5">
      <div :class="cn('flex size-8 shrink-0 items-center justify-center rounded-md')">
        <LineageEntityIcon size="md" :entity="data.entity" />
      </div>
      <div class="min-w-0 flex-1">
        <div class="truncate text-sm font-semibold" :title="data.label">
          {{ data.label }}
        </div>
        <div class="mt-1 flex flex-wrap items-center gap-1.5">
          <Badge class="h-5 rounded-md px-1.5 text-[11px] leading-4" variant="secondary">
            {{ entityTypeLabel }}
          </Badge>
          <Badge class="h-5 rounded-md px-1.5 text-[11px] leading-4" v-if="data.direction === 'center'">
            {{ directionLabels[data.direction] }}
          </Badge>
          <Badge class="h-5 rounded-md px-1.5 text-[11px] leading-4" variant="outline" v-else>
            {{ directionLabels[data.direction] }}
          </Badge>
        </div>
      </div>
    </div>
    <div class="truncate px-3 py-2 text-xs text-muted-foreground" :title="fullyQualifiedName">
      {{ fullyQualifiedName }}
    </div>
    <Handle class="size-2.5! border-background! bg-muted-foreground!" type="source" v-if="data.direction !== 'output'" :position="Position.Right" />
  </div>
</template>
