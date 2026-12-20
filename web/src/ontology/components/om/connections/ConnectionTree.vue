<script lang="ts" setup>
/**
 * 连接库左树：类型 → 服务 → 资产（assetChain 全类型，CR-20261111-02）
 *
 * - 第一层固定类型节点（connection-type-registry，security 不出口）
 * - 服务/资产层懒加载：ShadcnTree loadData（isLeaf=false 触发，回调挂 children）；
 *   资产层统一走实体列表 service/parent 直接子级过滤
 * - 搜索对已加载节点本地过滤（懒加载边界，过滤态禁用 loadData）
 * - 支持 ?node= 深链还原：revealNode 沿 FQN 段逐级加载并展开选中
 */
import {
  ArchiveIcon,
  BracesIcon,
  BrainCircuitIcon,
  ChartNoAxesColumnIcon,
  DatabaseIcon,
  FileIcon,
  FolderIcon,
  InboxIcon,
  LayoutDashboardIcon,
  PackageIcon,
  PlusIcon,
  RadioIcon,
  RefreshCwIcon,
  SearchIcon,
  TableIcon,
  WebhookIcon,
  WorkflowIcon,
} from "lucide-vue-next";
import type { Component } from "vue";
import { computed, reactive, ref, watch } from "vue";
import type { TreeNode, TreeNodeValue } from "@/components";
import { ShadcnTree } from "@/components";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { metadataClient, type ServiceEntity, type SettingsServiceTab } from "@/ontology/api/om";
import { listEntitiesFiltered } from "@/ontology/api/shared/entityEngine";
import { getServiceIconSrc } from "@/ontology/components/om/service-icon-utils";
import {
  type ConnectionAssetChainStep,
  type ConnectionNodeKind,
  type ConnectionTreeSource,
  type ConnectionTypeConfig,
  connectionTypeConfig,
  connectionTypeConfigs,
  encodeConnectionNode,
  parseConnectionNode,
} from "@/ontology/components/om/settings/services/connection-type-registry";

type ConnectionViewTreeNode = TreeNode & {
  children: ConnectionViewTreeNode[];
  source: ConnectionTreeSource;
};

const props = defineProps<{
  createPermission?: boolean;
  /** 当前选中节点 id（encoded ?node= 形态）；变更时深链还原 */
  modelValue?: string;
  /** 类型层回退（服务/资产深链无类型信息时按此定位类型节点，与 ?type= 同源） */
  typeTab?: SettingsServiceTab;
}>();

const emit = defineEmits<{
  create: [tab: SettingsServiceTab];
  "update:modelValue": [value: string];
  select: [source: ConnectionTreeSource];
}>();

const keyword = ref("");
const refreshing = ref(false);
const selectedValues = ref<TreeNodeValue[]>([]);
const expandedValues = ref<TreeNodeValue[]>([]);
/** 节点子级总数（懒加载首页 paging.total，label 徽标） */
const countByValue = ref<Record<string, number>>({});

// ---------------------------------------------------------------------------
// 静态类型层
// ---------------------------------------------------------------------------

// 静态类型层（reactive 树本体：loadData 回调直接挂 children 需要响应式触发重渲染，
// computed 返回的普通对象赋 children 不追踪——ExploreTree 同型先例靠 store 响应式）
const treeData = reactive(
  connectionTypeConfigs.map((config) => ({
    children: [],
    isLeaf: false,
    label: config.label,
    source: {
      expandable: true,
      kind: "type",
      name: config.label,
      typeTab: config.tab,
    },
    value: encodeConnectionNode("type", config.tab),
  }))
) as ConnectionViewTreeNode[];

/** 过滤仅作用于已加载节点（保留命中节点的祖先链） */
const visibleTreeData = computed(() => {
  const text = keyword.value.trim().toLowerCase();
  if (!text) {
    return treeData;
  }
  return filterTree(treeData, text);
});

function filterTree(nodes: ConnectionViewTreeNode[], text: string): ConnectionViewTreeNode[] {
  const result: ConnectionViewTreeNode[] = [];
  for (const node of nodes) {
    const children = filterTree(node.children, text);
    const matched = node.label.toLowerCase().includes(text);
    if (!matched && children.length === 0) {
      continue;
    }
    result.push({ ...node, children, isLeaf: children.length === 0 ? true : node.isLeaf });
  }
  return result;
}

// ---------------------------------------------------------------------------
// 懒加载（type→services；资产链逐级 service/parent 直接子级过滤）
// ---------------------------------------------------------------------------

function typeConfigOf(source: ConnectionTreeSource): ConnectionTypeConfig | undefined {
  return connectionTypeConfig(source.typeTab);
}

async function fetchServices(config: ConnectionTypeConfig): Promise<ServiceEntity[]> {
  if (!config.serviceCategory) {
    return [];
  }
  const response = await metadataClient.api.settingsServices.listServices({
    include: "non-deleted",
    limit: 100,
    serviceCategory: config.serviceCategory,
  });
  return response.data ?? [];
}

/** 资产层通用拉取：链首 ?service= / 子层 ?parent=（后端 FQN 直接子级过滤）；
 * 返回分页 total 供树徽标计数（首页截断时与右侧页签计数同源一致） */
async function fetchAssetChildren(
  source: ConnectionTreeSource,
  step: ConnectionAssetChainStep,
  parentFqn: string
): Promise<{ nodes: ConnectionViewTreeNode[]; total: number }> {
  const isChainHead = source.kind === "service";
  const response = await listEntitiesFiltered(step.collection, {
    include: "non-deleted",
    limit: 100,
    parent: isChainHead ? undefined : parentFqn,
    service: isChainHead ? parentFqn : undefined,
  });
  return {
    nodes: response.data.map((row) =>
      toAssetNode(
        step.entityType,
        row.fullyQualifiedName || row.name,
        row.displayName || row.name,
        source.typeTab
      )
    ),
    total: response.paging?.total ?? response.data.length,
  };
}

function toServiceNode(
  row: ServiceEntity,
  typeTab: SettingsServiceTab,
  expandable: boolean
): ConnectionViewTreeNode {
  const fqn = row.fullyQualifiedName || row.name;
  return {
    children: [],
    isLeaf: !expandable,
    label: row.displayName || row.name || fqn,
    source: {
      expandable,
      entityType: undefined,
      fqn,
      kind: "service",
      name: row.name || fqn,
      serviceType: row.serviceType,
      typeTab,
    },
    value: encodeConnectionNode("service", fqn),
  };
}

function toAssetNode(
  kind: string,
  fqn: string,
  name: string,
  typeTab: SettingsServiceTab
): ConnectionViewTreeNode {
  // 展开能力按资产链「是否有下一级」判断（链首 database 的父是服务，
  // 不能用 parentEntityType 是否为空判定——那会把链首误标叶子）
  const chain = connectionTypeConfig(typeTab)?.assetChain ?? [];
  const index = chain.findIndex((item) => item.entityType === kind);
  const hasNext = index >= 0 && index < chain.length - 1;
  return {
    children: [],
    isLeaf: !hasNext,
    label: name,
    source: {
      expandable: hasNext,
      entityType: kind,
      fqn,
      kind: kind as ConnectionNodeKind,
      name,
      typeTab,
    },
    value: encodeConnectionNode(kind as ConnectionNodeKind, fqn),
  };
}

/** 同上语义，附带分页 total（树徽标与右侧页签计数同源） */
async function loadChildrenWithTotal(
  source: ConnectionTreeSource
): Promise<{ nodes: ConnectionViewTreeNode[]; total?: number }> {
  const config = typeConfigOf(source);
  if (!config) {
    return { nodes: [] };
  }
  if (source.kind === "type") {
    const services = await fetchServices(config);
    return {
      nodes: services.map((row) =>
        toServiceNode(row, source.typeTab, config.assetChain.length > 0)
      ),
    };
  }
  if (source.kind === "service" && config.assetChain.length > 0) {
    return fetchAssetChildren(source, config.assetChain[0], source.fqn ?? "");
  }
  if (source.entityType) {
    const nextIndex =
      config.assetChain.findIndex((item) => item.entityType === source.entityType) + 1;
    const next = config.assetChain[nextIndex];
    if (next) {
      return fetchAssetChildren(source, next, source.fqn ?? "");
    }
  }
  return { nodes: [] };
}

async function loadData(node: TreeNode, callback: (children: TreeNode[]) => void) {
  const source = (node as ConnectionViewTreeNode).source;
  try {
    const { nodes, total } = await loadChildrenWithTotal(source);
    countByValue.value = {
      ...countByValue.value,
      [String(node.value)]: total ?? nodes.length,
    };
    callback(nodes);
  } catch {
    callback([]);
  }
}

// ---------------------------------------------------------------------------
// 选中与深链还原
// ---------------------------------------------------------------------------

watch(
  () => props.modelValue,
  (value) => {
    if (!value || selectedValues.value[0] === value) {
      return;
    }
    void revealNode(value);
  },
  { immediate: true }
);

function selectNode(node: TreeNode) {
  const value = String(node.value);
  selectedValues.value = [value];
  emit("update:modelValue", value);
  emit("select", (node as ConnectionViewTreeNode).source);
}

function findNode(
  nodes: ConnectionViewTreeNode[],
  value: string
): ConnectionViewTreeNode | undefined {
  for (const node of nodes) {
    if (node.value === value) {
      return node;
    }
    const hit = findNode(node.children, value);
    if (hit) {
      return hit;
    }
  }
  return undefined;
}

/** 深链还原：沿 FQN 段逐级加载展开（service=段0，database=段0.1，schema=段0.1.2） */
async function revealNode(encoded: string) {
  const parsed = parseConnectionNode(encoded);
  if (!parsed) {
    return;
  }
  try {
    if (parsed.kind === "type") {
      selectedValues.value = [encoded];
      emit("select", {
        expandable: true,
        kind: "type",
        name: connectionTypeConfig(parsed.tab ?? "databases")?.label ?? parsed.tab ?? "",
        tab: parsed.tab,
        typeTab: parsed.tab ?? "databases",
      } as ConnectionTreeSource);
      return;
    }
    // 服务/资产节点：先确定类型层（?type= 由父组件同步保证合法）
    const typeTab = parsed.tab ?? props.typeTab ?? "databases";
    const config = connectionTypeConfig(typeTab);
    if (!config) {
      return;
    }
    const typeId = encodeConnectionNode("type", typeTab);
    const typeNode = findNode(treeData, typeId);
    if (!typeNode) {
      return;
    }
    const fqn = parsed.fqn ?? "";
    const segments = fqn.split(".");
    const chain: string[] = [typeId];
    let cursor = typeNode;
    if (parsed.kind === "service") {
      await ensureChildren(cursor);
      const serviceId = encodeConnectionNode("service", fqn);
      const serviceNode = findNode(typeNode.children, serviceId);
      if (!serviceNode) {
        return;
      }
      chain.push(serviceId);
      cursor = serviceNode;
    } else {
      // 资产节点：逐级加载 服务→库→(结构)→命中层
      await ensureChildren(cursor);
      const serviceFqn = segments[0];
      const serviceId = encodeConnectionNode("service", serviceFqn);
      const serviceNode = findNode(typeNode.children, serviceId);
      if (!serviceNode) {
        return;
      }
      chain.push(serviceId);
      cursor = serviceNode;
      const chainSteps = config.assetChain;
      for (let index = 0; index < chainSteps.length; index += 1) {
        const step = chainSteps[index];
        // 资产 FQN 含服务段前缀：database=服务段+1 段、schema=+2 段、table=+3 段
        const stepFqn = segments.slice(0, index + 2).join(".");
        const stepId = encodeConnectionNode(step.entityType, stepFqn);
        await ensureChildren(cursor);
        if (step.entityType === parsed.kind) {
          const hit = findNode(cursor.children, stepId);
          if (!hit) {
            return;
          }
          chain.push(stepId);
          cursor = hit;
          break;
        }
        const childNode = findNode(cursor.children, stepId);
        if (!childNode) {
          return;
        }
        chain.push(stepId);
        cursor = childNode;
      }
    }
    expandedValues.value = Array.from(new Set([...expandedValues.value, ...chain.slice(0, -1)]));
    selectedValues.value = [encoded];
    emit("select", cursor.source);
  } catch {
    // 深链实体不存在（已删除等）：保持现状不选中
  }
}

/** 节点子级懒加载（深链路径用：直接挂 children，不走展开回调） */
async function ensureChildren(node: ConnectionViewTreeNode) {
  if (node.children.length > 0 || !node.source.expandable) {
    return;
  }
  const { nodes: children, total } = await loadChildrenWithTotal(node.source);
  node.children = children;
  countByValue.value = { ...countByValue.value, [String(node.value)]: total ?? children.length };
}

// ---------------------------------------------------------------------------
// 刷新：对已展开且已挂子级的节点重拉子级（保留选中/展开态）
// ---------------------------------------------------------------------------

async function refreshLoaded() {
  refreshing.value = true;
  try {
    const stale = collectLoadedExpanded(treeData);
    for (const node of stale) {
      const { nodes: children, total } = await loadChildrenWithTotal(node.source);
      node.children = children;
      countByValue.value = {
        ...countByValue.value,
        [String(node.value)]: total ?? children.length,
      };
    }
  } finally {
    refreshing.value = false;
  }
}

function collectLoadedExpanded(nodes: ConnectionViewTreeNode[]): ConnectionViewTreeNode[] {
  const result: ConnectionViewTreeNode[] = [];
  for (const node of nodes) {
    if (expandedValues.value.includes(String(node.value)) && node.children.length > 0) {
      result.push(node);
      result.push(...collectLoadedExpanded(node.children));
    }
  }
  return result;
}

// ---------------------------------------------------------------------------
// 图标
// ---------------------------------------------------------------------------

const assetIcons: Record<string, Component> = {
  apiCollection: WebhookIcon,
  apiEndpoint: BracesIcon,
  chart: ChartNoAxesColumnIcon,
  container: ArchiveIcon,
  dashboard: LayoutDashboardIcon,
  database: DatabaseIcon,
  databaseSchema: PackageIcon,
  directory: FolderIcon,
  file: FileIcon,
  mlmodel: BrainCircuitIcon,
  pipeline: WorkflowIcon,
  searchIndex: SearchIcon,
  table: TableIcon,
  topic: RadioIcon,
};

function iconComponent(source: ConnectionTreeSource): Component | undefined {
  if (source.kind === "type") {
    return typeConfigOf(source)?.icon;
  }
  if (source.kind === "service") {
    return undefined;
  }
  return source.entityType ? assetIcons[source.entityType] : undefined;
}

function iconSrc(source: ConnectionTreeSource): string | undefined {
  if (source.kind === "service") {
    return getServiceIconSrc(source.serviceType);
  }
  return undefined;
}

function nodeCount(node: TreeNode): number | undefined {
  const value = countByValue.value[String(node.value)];
  const source = (node as ConnectionViewTreeNode).source;
  // 类型/可展开节点显示计数；表等叶节点不显示
  return source.expandable ? value : undefined;
}

defineExpose({
  refresh: refreshLoaded,
});
</script>

<template>
  <aside class="flex h-full min-h-0 flex-col overflow-hidden rounded-lg border bg-background">
    <div class="shrink-0 border-b px-3 py-3">
      <div class="flex h-8 items-center justify-between">
        <span class="text-sm font-medium">数据源
          <p class="mt-1.5 text-xs leading-4 text-muted-foreground">搜索仅匹配已展开加载的节点</p>
        </span>
        <Button
          aria-label="刷新连接树"
          class="size-7"
          :disabled="refreshing"
          size="icon-sm"
          type="button"
          variant="ghost"
          @click="refreshLoaded">
          <RefreshCwIcon class="size-3.5" :class="{ 'animate-spin': refreshing }" />
        </Button>
      </div>
      <div class="relative mt-2">
        <SearchIcon class="absolute top-2 left-2 size-4 text-muted-foreground" />
        <Input class="pl-8" placeholder="过滤已加载节点" v-model="keyword" />
      </div>
      
    </div>

    <div class="min-h-0 flex-1 overflow-auto p-2">
      <ShadcnTree
        v-if="visibleTreeData.length > 0"
        expand-on-row-click
        v-model="selectedValues"
        v-model:expanded-value="expandedValues"
        :data="visibleTreeData"
        :load-data="keyword ? undefined : loadData"
        :multiple="false"
        :show-line="false"
        @on-node-click="selectNode">
        <template #label="{ node }">
          <div
            class="flex min-w-0 flex-1 items-center gap-1.5 py-0.5 pr-1 text-sm"
            :data-testid="(node as ConnectionViewTreeNode).source.kind === 'type' ? `connection-type-${(node as ConnectionViewTreeNode).source.typeTab}` : undefined">
            <img alt="" class="size-4 shrink-0 object-contain" v-if="iconSrc((node as ConnectionViewTreeNode).source)" :src="iconSrc((node as ConnectionViewTreeNode).source)" />
            <component :is="iconComponent((node as ConnectionViewTreeNode).source)" class="size-4 shrink-0 text-muted-foreground" v-else-if="iconComponent((node as ConnectionViewTreeNode).source)" />
            <div class="min-w-0 flex-1 truncate" :title="(node as ConnectionViewTreeNode).source.fqn || node.label">{{ node.label }}</div>
            <span class="ml-1 shrink-0 rounded-sm border bg-background px-1 text-xs text-muted-foreground" v-if="nodeCount(node) !== undefined">
              {{ nodeCount(node) }}
            </span>
            <Button
              v-if="(node as ConnectionViewTreeNode).source.kind === 'type' && typeConfigOf((node as ConnectionViewTreeNode).source)?.addable && createPermission"
              aria-label="新增服务"
              class="size-5 shrink-0"
              size="icon-sm"
              variant="ghost"
              @click.stop="emit('create', (node as ConnectionViewTreeNode).source.typeTab)">
              <PlusIcon class="size-3.5" />
            </Button>
          </div>
        </template>
      </ShadcnTree>

      <div class="flex h-full flex-col items-center justify-center gap-2 px-2 py-6 text-center text-sm text-muted-foreground" v-if="visibleTreeData.length === 0">
        <InboxIcon class="size-5" />
        无匹配节点
      </div>
    </div>
  </aside>
</template>
