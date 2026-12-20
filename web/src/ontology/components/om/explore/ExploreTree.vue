<script lang="ts" setup>
import {
  BookMarkedIcon,
  BoxIcon,
  BracesIcon,
  BrainCircuitIcon,
  ChartNoAxesColumnIcon,
  CircleGaugeIcon,
  CodeXmlIcon,
  Columns3Icon,
  DatabaseIcon,
  FileIcon,
  FileSpreadsheetIcon,
  FolderIcon,
  GlobeIcon,
  InboxIcon,
  LayoutDashboardIcon,
  PackageIcon,
  RadioIcon,
  RefreshCwIcon,
  SearchIcon,
  ServerIcon,
  ShieldCheckIcon,
  TableIcon,
  TagIcon,
  WorkflowIcon,
} from "lucide-vue-next";
import { type Component, computed, ref, watch } from "vue";
import type { TreeNode, TreeNodeValue } from "@/components";
import { ShadcnTree } from "@/components";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ExploreTreeNode } from "@/ontology/api/om/schemas";
import { getGovernanceAssetIconClass } from "@/ontology/components/om/asset-manager/asset-icon-utils";
import { getServiceIconSrc } from "@/ontology/components/om/service-icon-utils";

type ExploreViewTreeNode = TreeNode & {
  children: ExploreViewTreeNode[];
  source: ExploreTreeNode;
};
type NodeIcon =
  | {
      src: string;
      type: "image";
    }
  | {
      component: Component;
      type: "component";
    };

const props = defineProps<{
  error?: string;
  loadChildren: (node: ExploreTreeNode) => Promise<ExploreTreeNode[]>;
  loading: boolean;
  nodes: ExploreTreeNode[];
  selectedNode?: ExploreTreeNode;
}>();

const emit = defineEmits<{
  refresh: [];
  select: [node: ExploreTreeNode];
}>();

const keyword = ref("");
const selectedValues = ref<TreeNodeValue[]>([]);
const expandedValues = ref<TreeNodeValue[]>([]);

const treeData = computed(() => props.nodes.map(toTreeNode));
const visibleTreeData = computed(() => {
  const text = keyword.value.trim().toLowerCase();
  if (!text) {
    return treeData.value;
  }

  return filterTree(treeData.value, text);
});

watch(
  () => props.selectedNode?.id,
  (id) => {
    selectedValues.value = id ? [id] : [];
  },
  { immediate: true }
);

function toTreeNode(node: ExploreTreeNode): ExploreViewTreeNode {
  return {
    children: (node.children ?? []).map(toTreeNode),
    isLeaf: node.isLeaf,
    label: node.label,
    source: node,
    value: node.id,
  };
}

function filterTree(nodes: ExploreViewTreeNode[], text: string): ExploreViewTreeNode[] {
  const result: ExploreViewTreeNode[] = [];

  for (const node of nodes) {
    const children = filterTree(node.children, text);
    const matched = node.label.toLowerCase().includes(text);
    if (!matched && children.length === 0) {
      continue;
    }

    result.push({
      ...node,
      children,
      isLeaf: children.length === 0 ? true : node.isLeaf,
    });
  }

  return result;
}

async function loadData(node: TreeNode, callback: (children: TreeNode[]) => void) {
  const source = (node as ExploreViewTreeNode).source;
  const children = await props.loadChildren(source);
  source.children = children;
  callback(children.map(toTreeNode));
}

function selectNode(node: TreeNode) {
  const source = (node as ExploreViewTreeNode).source;
  selectedValues.value = [source.id];
  emit("select", source);
}

function shouldShowCount(node: TreeNode) {
  const source = (node as ExploreViewTreeNode).source;
  return source.meta.isStatic || source.meta.bucketField === "entityType";
}

function nodeCount(node: TreeNode) {
  return (node as ExploreViewTreeNode).source.count ?? 0;
}

function nodeIcon(node: TreeNode): NodeIcon {
  const source = (node as ExploreViewTreeNode).source;
  const { assetType, bucketField, bucketValue, rootSearchIndex } = source.meta;

  if (source.meta.isStatic && assetType) {
    return componentIcon(entityTypeIcon(assetType));
  }
  if (bucketField === "serviceType") {
    return serviceImageIcon(bucketValue);
  }
  if (bucketField === "service.displayName.keyword") {
    return serviceImageIcon(rootSearchIndex);
  }
  if (bucketField === "database.displayName") {
    return serviceImageIcon(source.meta.filterFields.at(-1)?.value);
  }
  if (bucketField === "databaseSchema.displayName") {
    return componentIcon(PackageIcon);
  }
  if (bucketField === "entityType" && assetType) {
    return componentIcon(entityTypeIcon(assetType));
  }

  return componentIcon(rootIcon(source.id));
}

function nodeIconSrc(node: TreeNode): string | undefined {
  const icon = nodeIcon(node);
  return icon.type === "image" ? icon.src : undefined;
}

function nodeIconComponent(node: TreeNode): Component {
  const icon = nodeIcon(node);
  return icon.type === "component" ? icon.component : DatabaseIcon;
}

function rootIcon(id: string): Component {
  const rootId = getRootId(id);
  const icons: Record<string, Component> = {
    api: CodeXmlIcon,
    container: BoxIcon,
    dashboard: LayoutDashboardIcon,
    database: DatabaseIcon,
    domain: GlobeIcon,
    drive: FolderIcon,
    governance: ShieldCheckIcon,
    mlmodel: BrainCircuitIcon,
    pipeline: WorkflowIcon,
    searchIndex: SearchIcon,
    topic: RadioIcon,
  };

  return icons[rootId] ?? DatabaseIcon;
}

function getRootId(id: string) {
  return id.split(":")[0]?.split("/")[0] ?? id;
}

function serviceTypeIcon(value?: string): Component {
  const normalized = value?.toLowerCase() ?? "";

  if (
    ["dashboard", "looker", "metabase", "powerbi", "superset", "tableau"].some((key) =>
      normalized.includes(key)
    )
  ) {
    return LayoutDashboardIcon;
  }
  if (["airflow", "dagster", "nifi", "pipeline"].some((key) => normalized.includes(key))) {
    return WorkflowIcon;
  }
  if (["kafka", "pubsub", "topic"].some((key) => normalized.includes(key))) {
    return RadioIcon;
  }
  if (["elasticsearch", "opensearch", "search"].some((key) => normalized.includes(key))) {
    return SearchIcon;
  }
  if (["s3", "gcs", "storage", "sftp", "container"].some((key) => normalized.includes(key))) {
    return BoxIcon;
  }
  if (["api", "rest"].some((key) => normalized.includes(key))) {
    return BracesIcon;
  }
  if (["drive"].some((key) => normalized.includes(key))) {
    return FolderIcon;
  }
  if (["ml", "model"].some((key) => normalized.includes(key))) {
    return BrainCircuitIcon;
  }
  if (normalized) {
    return ServerIcon;
  }

  return DatabaseIcon;
}

function serviceImageIcon(value?: string | string[]): NodeIcon {
  const serviceType = Array.isArray(value) ? value[0] : value;
  const iconSrc = getServiceIconSrc(serviceType);

  return iconSrc
    ? {
        src: iconSrc,
        type: "image",
      }
    : componentIcon(serviceTypeIcon(serviceType));
}

function componentIcon(component: Component): NodeIcon {
  return {
    component,
    type: "component",
  };
}

function entityTypeIcon(type: string): Component {
  const icons: Record<string, Component> = {
    apiCollection: CodeXmlIcon,
    apiEndpoint: BracesIcon,
    chart: ChartNoAxesColumnIcon,
    container: BoxIcon,
    dashboard: LayoutDashboardIcon,
    dashboardDataModel: ChartNoAxesColumnIcon,
    database: DatabaseIcon,
    databaseSchema: PackageIcon,
    dataProduct: PackageIcon,
    directory: FolderIcon,
    domain: GlobeIcon,
    file: FileIcon,
    glossaryTerm: BookMarkedIcon,
    metric: CircleGaugeIcon,
    mlmodel: BrainCircuitIcon,
    pipeline: WorkflowIcon,
    searchIndex: SearchIcon,
    spreadsheet: FileSpreadsheetIcon,
    storedProcedure: BracesIcon,
    table: TableIcon,
    tableColumn: Columns3Icon,
    tag: TagIcon,
    topic: RadioIcon,
    worksheet: FileSpreadsheetIcon,
  };

  return icons[type] ?? DatabaseIcon;
}

function nodeIconClass(node: TreeNode) {
  const source = (node as ExploreViewTreeNode).source;
  const rootId = getRootId(source.id);
  const classes: Record<string, string> = {
    api: "text-sky-600",
    container: "text-slate-600",
    dashboard: "text-violet-600",
    database: "text-blue-600",
    domain: "text-emerald-600",
    drive: "text-amber-600",
    governance: "text-teal-600",
    mlmodel: "text-fuchsia-600",
    pipeline: "text-orange-600",
    searchIndex: "text-indigo-600",
    topic: "text-cyan-600",
  };

  if (source.meta.bucketField === "databaseSchema.displayName") {
    return "text-purple-600";
  }
  if (source.meta.bucketField === "entityType") {
    return getGovernanceAssetIconClass(source.meta.assetType);
  }

  return classes[rootId] ?? "text-muted-foreground";
}
</script>

<template>
  <aside class="flex h-full flex-1 flex-col overflow-hidden rounded-lg bg-white">
    <div class="mx-3 border-b py-3">
      <div class="flex h-9 items-center justify-between">
        <span class="text-base font-medium">数据资产</span>
        <Button aria-label="刷新资产树" size="icon-sm" type="button" variant="ghost" :disabled="loading" @click="emit('refresh')">
          <RefreshCwIcon class="size-4" :class="{ 'animate-spin': loading }" />
        </Button>
      </div>
      <div class="relative mt-2">
        <SearchIcon class="absolute top-2.5 left-2 size-4 text-muted-foreground" />
        <Input class="pl-8" placeholder="搜索资产类型或服务" v-model="keyword" />
      </div>
    </div>

    <div class="flex-1 overflow-auto p-3">
      <div class="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive" v-if="error">
        {{ error }}
      </div>

      <ShadcnTree
        expand-on-row-click
        v-else
        v-model="selectedValues"
        v-model:expanded-value="expandedValues"
        :data="visibleTreeData"
        :load-data="keyword ? undefined : loadData"
        :show-line="false"
        @on-node-click="selectNode">
        <template #label="{ node }">
          <div class="flex min-w-0 flex-1 items-center gap-2 truncate py-0.5 pr-1 text-sm whitespace-nowrap">
            <img alt="" class="size-4 shrink-0 object-contain" v-if="nodeIconSrc(node)" :src="nodeIconSrc(node)" />
            <component class="size-4 shrink-0" :is="nodeIconComponent(node)" v-else :class="nodeIconClass(node)" />
            <div class="flex-1 truncate">{{ node.label }}</div>
            <span class="ml-2 rounded-md border bg-background px-1.5 py-0 text-xs text-muted-foreground" v-if="shouldShowCount(node)">
              {{ nodeCount(node) }}
            </span>
          </div>
        </template>
      </ShadcnTree>

      <div class="px-2 py-2 text-sm text-muted-foreground" v-if="!error && loading">资产树加载中...</div>
      <div
        class="flex h-full flex-col items-center justify-center gap-2 px-2 py-6 text-center text-sm text-muted-foreground"
        v-else-if="!error && visibleTreeData.length === 0">
        <InboxIcon class="size-5" />
        暂无可探索资产
      </div>
    </div>
  </aside>
</template>
