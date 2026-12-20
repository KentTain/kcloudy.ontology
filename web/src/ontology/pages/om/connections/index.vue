<script lang="ts" setup>
/**
 * 连接库：左树（类型→服务→资产）右内容骨架
 *
 * URL 协议（router.replace 同步）：
 * - ?type= 类型层选中（非法回落 databases，沿旧语义）
 * - ?tab= 类型页内 服务/工作流 页签（透传 SettingsServicesPage）
 * - ?node= 树选中节点（type::/service::/database::/databaseSchema::/table:: + 值）
 *
 * 面包屑由本页统一设置（嵌入详情组件 embedded 态不注册）。
 */
import { computed, provide, ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import type { ServiceCategory, SettingsServiceTab } from "@/ontology/api/om";
import ConnectionContentSwitch from "@/ontology/components/om/connections/ConnectionContentSwitch.vue";
import ConnectionTree from "@/ontology/components/om/connections/ConnectionTree.vue";
import { CONNECTION_SELECT_NODE_KEY } from "@/ontology/components/om/connections/connection-select-node";
import AddServiceDialog from "@/ontology/components/om/settings/services/AddServiceDialog.vue";
import type {
  ConnectionNodeKind,
  ConnectionTreeSource,
} from "@/ontology/components/om/settings/services/connection-type-registry";
import {
  connectionTypeConfig,
  encodeConnectionNode,
  parseConnectionNode,
} from "@/ontology/components/om/settings/services/connection-type-registry";
import { resolveServicePermissions } from "@/ontology/components/om/settings/services/services-options";
import { useAppBreadcrumbs } from "@/ontology/composables/useAppBreadcrumbs";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

defineOptions({
  name: "ConnectionsPage",
});

const route = useRoute();
const router = useRouter();
const userStore = useMetadataUserStore();
const permissions = computed(() => resolveServicePermissions(userStore.user));

const treeRef = ref<InstanceType<typeof ConnectionTree>>();
const addDialogOpen = ref(false);
const addCategory = ref<ServiceCategory>();
/** 树选中节点负载（面包屑/类型同步用） */
const selectedSource = ref<ConnectionTreeSource>();

// ---------------------------------------------------------------------------
// URL 状态解析
// ---------------------------------------------------------------------------

function queryValue(key: string): string | null | undefined {
  const raw = route.query[key];
  return Array.isArray(raw) ? raw[0] : raw;
}

/** 类型层选中：?type= 非法回落 databases（沿旧语义） */
const selectedTab = computed<SettingsServiceTab>(() => {
  const requested = queryValue("type");
  return connectionTypeConfig(requested as SettingsServiceTab)
    ? (requested as SettingsServiceTab)
    : "databases";
});

/** 树选中节点：?node= 非法回落类型节点 */
const selectedNode = computed<string>(() => {
  const requested = queryValue("node") ?? undefined;
  const parsed = parseConnectionNode(requested);
  return parsed ? (requested as string) : encodeConnectionNode("type", selectedTab.value);
});

const parsedNode = computed(() => parseConnectionNode(selectedNode.value));

function syncQuery(next: { node: string; tab?: SettingsServiceTab; type?: SettingsServiceTab }) {
  const query: Record<string, string> = {
    ...(route.query as Record<string, string>),
    type: next.type ?? selectedTab.value,
    node: next.node,
  };
  if (next.tab) {
    query.tab = next.tab;
  } else if (parseConnectionNode(next.node)?.kind !== "type") {
    delete query.tab;
  }
  void router.replace({ path: route.path, query });
}

// ---------------------------------------------------------------------------
// 树联动
// ---------------------------------------------------------------------------

function onNodeSelect(source: ConnectionTreeSource) {
  selectedSource.value = source;
  const node =
    source.kind === "type"
      ? encodeConnectionNode("type", source.typeTab)
      : encodeConnectionNode(source.kind, source.fqn ?? "");
  syncQuery({ node, type: source.typeTab });
}

/** 右内容区行点击 → 树内选中该节点（列表行不再整页跳转，CR-20261111-03） */
provide(
  CONNECTION_SELECT_NODE_KEY,
  (kind: ConnectionNodeKind, fqn: string, typeTab: SettingsServiceTab) => {
    onNodeSelect({
      kind,
      fqn,
      name: fqn,
      typeTab,
      expandable: true,
    } satisfies ConnectionTreeSource);
  }
);

function onCreate(tab: SettingsServiceTab) {
  const category = connectionTypeConfig(tab)?.serviceCategory;
  if (!category) {
    return;
  }
  addCategory.value = category;
  addDialogOpen.value = true;
}

function onCreated() {
  treeRef.value?.refresh();
}

// ---------------------------------------------------------------------------
// 左树面板拖拽伸缩
// ---------------------------------------------------------------------------

const TREE_WIDTH_DEFAULT = 320;
const TREE_WIDTH_MIN = 240;
const TREE_WIDTH_MAX = 560;
const treeWidth = ref(TREE_WIDTH_DEFAULT);

function startResize(event: MouseEvent) {
  const startX = event.clientX;
  const startWidth = treeWidth.value;
  const onMove = (move: MouseEvent) => {
    treeWidth.value = Math.min(
      TREE_WIDTH_MAX,
      Math.max(TREE_WIDTH_MIN, startWidth + (move.clientX - startX))
    );
  };
  const onUp = () => {
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
    document.body.style.cursor = "";
    document.body.style.userSelect = "";
  };
  document.body.style.cursor = "col-resize";
  document.body.style.userSelect = "none";
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

// 面包屑：资产节点用 FQN 段逐级展示；祖先节点 kind 按资产链推导
// （段0=服务，段1..n-1 按注册表资产链映射 database/databaseSchema/…）
useAppBreadcrumbs(() => {
  const typeLabel =
    connectionTypeConfig(selectedSource.value?.typeTab ?? selectedTab.value)?.label ?? "数据库";
  const source = selectedSource.value;
  if (!source || source.kind === "type") {
    return [
      { label: "连接库", to: "/ontology/connections" },
      { label: typeLabel, to: `/ontology/connections?type=${selectedTab.value}` },
    ];
  }
  const items: { label: string; to?: string }[] = [
    { label: "连接库", to: "/ontology/connections" },
    { label: typeLabel, to: `/ontology/connections?type=${source.typeTab}` },
  ];
  const segments = (source.fqn ?? "").split(".").filter(Boolean);
  const chain = connectionTypeConfig(source.typeTab)?.assetChain ?? [];
  segments.forEach((segment, index) => {
    const isLast = index === segments.length - 1;
    const fqn = segments.slice(0, index + 1).join(".");
    // 段0=服务节点；其余按资产链 index-1 取实体类型；越界按选中节点类型兜底
    const kind =
      index === 0 ? "service" : (chain[index - 1]?.entityType ?? source.entityType ?? "database");
    items.push({
      label: segment,
      to: isLast
        ? undefined
        : `/ontology/connections?node=${encodeURIComponent(encodeConnectionNode(kind as ConnectionNodeKind, fqn))}&type=${source.typeTab}`,
    });
  });
  return items;
});
</script>

<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div class="min-w-0 space-y-1">
          <h1 class="truncate text-xl font-semibold tracking-normal">连接库</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">
            管理数据库、API、消息队列、仪表板等外部服务连接，从不同来源提取元数据。
          </p>
        </div>
      </header>

      <section class="flex min-h-0 flex-1 gap-3 overflow-hidden">
        <div class="relative h-full shrink-0" :style="{ width: `${treeWidth}px` }">
          <ConnectionTree
            ref="treeRef"
            v-model="selectedNode"
            :create-permission="permissions.create"
            :type-tab="selectedTab"
            @create="onCreate"
            @select="onNodeSelect" />
          <!-- 右缘拖拽手柄：横向伸缩左树（双击复位） -->
          <div
            aria-label="伸缩数据源面板"
            class="absolute top-0 right-0 bottom-0 z-10 flex w-1.5 cursor-col-resize items-center justify-center"
            data-testid="tree-resize-handle"
            title="拖拽伸缩，双击复位"
            @dblclick="treeWidth = TREE_WIDTH_DEFAULT"
            @mousedown.prevent="startResize">
            <span class="h-10 w-0.75 rounded-full bg-border transition-colors group-hover:bg-primary/50"></span>
          </div>
        </div>

        <div class="h-full min-h-0 min-w-0 flex-1 overflow-hidden rounded-lg border bg-background">
          <ConnectionContentSwitch :key="selectedNode" :fallback-tab="selectedTab" :node="parsedNode ?? null" />
        </div>
      </section>
    </div>

    <AddServiceDialog v-model:open="addDialogOpen" :current-service-category="addCategory as ServiceCategory" @success="onCreated" />
  </main>
</template>
