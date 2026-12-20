<script lang="ts" setup>
import { watchDebounced } from "@vueuse/core";
import {
  ChevronDownIcon,
  ChevronRightIcon,
  Loader2Icon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  SquarePenIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { RowActions, SmartTooltip } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  type EntityStatus,
  type Glossary,
  type GlossaryTerm,
  metadataClient,
} from "@/ontology/api/om";
import GlossaryStatusBadge from "./GlossaryStatusBadge.vue";
import {
  canManageGlossaryTerm,
  entityReferenceDisplayName,
  entityReferencesText,
  GLOSSARY_STATUS_OPTIONS,
  glossaryDisplayName,
  isSystemProvider,
  normalizeGlossaryFqn,
  stripHtml,
} from "./glossary-utils";
import { isSafeCssColor, termDetailPath } from "./term-details/glossary-term-detail-types";

const props = defineProps<{
  glossary?: Glossary;
  rootTerm?: GlossaryTerm;
  class?: string;
}>();

const emit = defineEmits<{
  add: [parent: GlossaryTerm];
  delete: [term: GlossaryTerm];
  edit: [term: GlossaryTerm];
  rootCountChange: [count: number];
}>();

const PAGE_SIZE = 50;
const TREE_TABLE_COLUMNS = [
  { key: "name", label: "名称", minWidth: 240 },
  { key: "description", label: "描述", minWidth: 220 },
  { key: "status", label: "状态", minWidth: 100 },
  { key: "owners", label: "所有者", minWidth: 140 },
  { key: "actions", label: "操作", minWidth: 110 },
] as const;
const TREE_TABLE_MIN_WIDTH = TREE_TABLE_COLUMNS.reduce(
  (total, column) => total + column.minWidth,
  0
);
const treeTableColumns = TREE_TABLE_COLUMNS.map((column) => ({
  ...column,
  width: `${(column.minWidth / TREE_TABLE_MIN_WIDTH) * 100}%`,
}));
const TREE_TABLE_COLUMN_COUNT = TREE_TABLE_COLUMNS.length;
const TREE_TABLE_SKELETON_COLUMN_COUNT = 4;
const TERM_FIELDS = [
  "childrenCount",
  "owners",
  "reviewers",
  "tags",
  "usageCount",
  "domains",
  "extension",
  "relatedTerms",
  "references",
  "synonyms",
];

type GlossaryTermTreeNode = GlossaryTerm & {
  childrenLoaded: boolean;
  childrenPagingAfter?: string;
  treeChildren: GlossaryTermTreeNode[];
};

type TreeDisplayRow =
  | {
      depth: number;
      kind: "term";
      node: GlossaryTermTreeNode;
    }
  | {
      depth: number;
      kind: "loadMore";
      parent: GlossaryTermTreeNode;
    };

const keyword = ref("");
const selectedStatus = ref<EntityStatus | "all">("all");
const rootNodes = ref<GlossaryTermTreeNode[]>([]);
const expandedKeys = ref(new Set<string>());
const loading = ref(false);
const loadingMoreRoot = ref(false);
const loadingChildrenKeys = ref(new Set<string>());
const error = ref("");
const rootPagingAfter = ref<string | undefined>();
const searchOffset = ref(0);
const total = ref<number>();
const hasMoreRoot = ref(false);
let scopeVersion = 0;
let rootRequestId = 0;
const childRequestIds = new Map<string, number>();

const currentGlossaryFqn = computed(() =>
  props.glossary ? normalizeGlossaryFqn(props.glossary) : ""
);
const rootScopeFqn = computed(() =>
  props.rootTerm ? normalizeGlossaryFqn(props.rootTerm) : currentGlossaryFqn.value
);
const glossaryDisabled = computed(() => props.glossary?.disabled === true);
const trimmedKeyword = computed(() => keyword.value.trim());
const statusParam = computed(() =>
  selectedStatus.value === "all" ? undefined : selectedStatus.value
);
const treeTableStyle = computed(() => ({
  minWidth: `${TREE_TABLE_MIN_WIDTH}px`,
}));
const scopeTotal = computed(
  () => total.value ?? (props.rootTerm ? props.rootTerm.childrenCount : props.glossary?.termCount)
);
const visibleRows = computed<TreeDisplayRow[]>(() => {
  const rows: TreeDisplayRow[] = [];
  for (const node of rootNodes.value) {
    appendVisibleRows(rows, node, 0);
  }
  return rows;
});

watch(
  rootScopeFqn,
  () => {
    scopeVersion += 1;
    rootRequestId += 1;
    childRequestIds.clear();
    keyword.value = "";
    selectedStatus.value = "all";
    resetTreeState();
    if (rootScopeFqn.value) {
      void loadRootTerms(true);
    }
  },
  { immediate: true }
);

watchDebounced(
  keyword,
  () => {
    if (rootScopeFqn.value) {
      void loadRootTerms(true);
    }
  },
  { debounce: 400, maxWait: 800 }
);

watch(selectedStatus, () => {
  if (rootScopeFqn.value) {
    void loadRootTerms(true);
  }
});

async function refresh(firstPage = true) {
  await loadRootTerms(firstPage);
}

function applyTermSaved(term: GlossaryTerm) {
  rootNodes.value = updateTermNode(rootNodes.value, term);
}

function applyTermDeleted(term: GlossaryTerm) {
  const result = removeTermNode(rootNodes.value, term);
  if (!result.removedNode) {
    return;
  }

  rootNodes.value = result.nodes;
  const removedKeys = collectNodeKeys(result.removedNode);
  expandedKeys.value = new Set([...expandedKeys.value].filter((key) => !removedKeys.has(key)));
  loadingChildrenKeys.value = new Set(
    [...loadingChildrenKeys.value].filter((key) => !removedKeys.has(key))
  );

  if (result.parentKey) {
    const parentNode = findNode(rootNodes.value, result.parentKey);
    if ((parentNode?.childrenCount ?? 0) === 0) {
      const nextExpanded = new Set(expandedKeys.value);
      nextExpanded.delete(result.parentKey);
      expandedKeys.value = nextExpanded;
    }
  } else {
    total.value = total.value === undefined ? undefined : Math.max(0, total.value - 1);
    if (props.rootTerm) {
      emit(
        "rootCountChange",
        Math.max(0, (props.rootTerm.childrenCount ?? rootNodes.value.length + 1) - 1)
      );
    }
    if (trimmedKeyword.value) {
      searchOffset.value = Math.max(0, searchOffset.value - 1);
    }
  }
}

async function applyChildTermSaved(parent: GlossaryTerm, term: GlossaryTerm) {
  const parentKey = termKey(parent);
  if (!parentKey) {
    await refresh(true);
    return;
  }

  if (props.rootTerm && isSameTerm(props.rootTerm, parent)) {
    rootNodes.value = mergeUniqueNodes(rootNodes.value, [termToTreeNode(term)]);
    total.value = total.value === undefined ? undefined : total.value + 1;
    emit(
      "rootCountChange",
      (props.rootTerm.childrenCount ?? Math.max(0, rootNodes.value.length - 1)) + 1
    );
    return;
  }

  rootNodes.value = updateNode(rootNodes.value, parentKey, (node) => ({
    ...node,
    childrenCount: (node.childrenCount ?? node.treeChildren.length) + 1,
    treeChildren: mergeUniqueNodes(node.treeChildren, [termToTreeNode(term)]),
  }));
  expandedKeys.value = new Set([...expandedKeys.value, parentKey]);
  const parentNode = findNode(rootNodes.value, parentKey);
  if (!parentNode) {
    await refresh(true);
    return;
  }
  await loadChildren(parentNode, false);
}

defineExpose({
  applyChildTermSaved,
  applyTermDeleted,
  applyTermSaved,
  refresh,
});

async function loadRootTerms(reset = true) {
  if (!rootScopeFqn.value) {
    resetTreeState();
    return;
  }

  if (reset) {
    rootNodes.value = [];
    expandedKeys.value = new Set();
    rootPagingAfter.value = undefined;
    searchOffset.value = 0;
    hasMoreRoot.value = false;
  }

  const isLoadMore = !reset;
  if (isLoadMore) {
    loadingMoreRoot.value = true;
  } else {
    loading.value = true;
  }
  error.value = "";
  const requestId = ++rootRequestId;
  const requestScopeVersion = scopeVersion;
  const requestScopeFqn = rootScopeFqn.value;

  try {
    const response = trimmedKeyword.value
      ? await metadataClient.api.glossary.searchGlossaryTerms({
          entityStatus: statusParam.value,
          fields: [
            "children",
            "relatedTerms",
            "reviewers",
            "owners",
            "tags",
            "usageCount",
            "domains",
            "extension",
            "childrenCount",
            "synonyms",
          ],
          glossaryFqn: requestScopeFqn,
          limit: PAGE_SIZE,
          offset: searchOffset.value,
          q: trimmedKeyword.value,
        })
      : await metadataClient.api.glossary.listGlossaryTerms({
          after: rootPagingAfter.value,
          directChildrenOf: requestScopeFqn,
          entityStatus: statusParam.value,
          fields: TERM_FIELDS,
          limit: PAGE_SIZE,
        });

    if (
      requestId !== rootRequestId ||
      requestScopeVersion !== scopeVersion ||
      requestScopeFqn !== rootScopeFqn.value
    ) {
      return;
    }

    const scopedData = trimmedKeyword.value
      ? response.data.filter((term) => isDescendantOfScope(term, requestScopeFqn))
      : response.data;
    const nextNodes = scopedData.map(termToTreeNode);
    rootNodes.value = isLoadMore ? mergeUniqueNodes(rootNodes.value, nextNodes) : nextNodes;
    total.value = response.total ?? rootNodes.value.length;

    if (trimmedKeyword.value) {
      searchOffset.value += response.data.length;
      hasMoreRoot.value =
        response.data.length === PAGE_SIZE &&
        searchOffset.value < (response.total ?? searchOffset.value);
    } else {
      rootPagingAfter.value = response.paging?.after;
      hasMoreRoot.value = Boolean(response.paging?.after);
    }
  } catch (loadError) {
    if (
      requestId === rootRequestId &&
      requestScopeVersion === scopeVersion &&
      !isAbortError(loadError)
    ) {
      error.value = loadError instanceof Error ? loadError.message : "术语树加载失败";
      toast.error(error.value);
    }
  } finally {
    if (requestId === rootRequestId && requestScopeVersion === scopeVersion) {
      loading.value = false;
      loadingMoreRoot.value = false;
    }
  }
}

async function toggleNode(node: GlossaryTermTreeNode) {
  const key = termKey(node);
  if (!key || (node.childrenCount ?? 0) <= 0) {
    return;
  }

  const nextExpanded = new Set(expandedKeys.value);
  if (nextExpanded.has(key)) {
    nextExpanded.delete(key);
    expandedKeys.value = nextExpanded;
    return;
  }

  nextExpanded.add(key);
  expandedKeys.value = nextExpanded;
  if (!node.childrenLoaded) {
    await loadChildren(node, false);
  }
}

async function loadChildren(parent: GlossaryTermTreeNode, append: boolean) {
  const key = termKey(parent);
  if (!key) {
    return;
  }

  loadingChildrenKeys.value = new Set([...loadingChildrenKeys.value, key]);
  const requestId = (childRequestIds.get(key) ?? 0) + 1;
  childRequestIds.set(key, requestId);
  const requestScopeVersion = scopeVersion;
  try {
    const response = await metadataClient.api.glossary.listGlossaryTerms({
      after: append ? parent.childrenPagingAfter : undefined,
      directChildrenOf: key,
      entityStatus: statusParam.value,
      fields: TERM_FIELDS,
      limit: PAGE_SIZE,
    });
    if (childRequestIds.get(key) !== requestId || requestScopeVersion !== scopeVersion) {
      return;
    }
    const children = response.data.map(termToTreeNode);
    rootNodes.value = updateNode(rootNodes.value, key, (node) => ({
      ...node,
      childrenLoaded: true,
      childrenPagingAfter: response.paging?.after,
      treeChildren: append ? mergeUniqueNodes(node.treeChildren, children) : children,
    }));
  } catch (loadError) {
    if (
      childRequestIds.get(key) === requestId &&
      requestScopeVersion === scopeVersion &&
      !isAbortError(loadError)
    ) {
      toast.error(loadError instanceof Error ? loadError.message : "子术语加载失败");
    }
  } finally {
    if (childRequestIds.get(key) === requestId && requestScopeVersion === scopeVersion) {
      const nextLoading = new Set(loadingChildrenKeys.value);
      nextLoading.delete(key);
      loadingChildrenKeys.value = nextLoading;
    }
  }
}

function appendVisibleRows(rows: TreeDisplayRow[], node: GlossaryTermTreeNode, depth: number) {
  rows.push({ depth, kind: "term", node });
  const key = termKey(node);
  if (!key || !expandedKeys.value.has(key)) {
    return;
  }

  for (const child of node.treeChildren) {
    appendVisibleRows(rows, child, depth + 1);
  }
  if (node.childrenPagingAfter) {
    rows.push({ depth: depth + 1, kind: "loadMore", parent: node });
  }
}

function termToTreeNode(term: GlossaryTerm): GlossaryTermTreeNode {
  const nestedChildren = Array.isArray(term.children)
    ? term.children.filter(isGlossaryTerm).map(termToTreeNode)
    : [];

  return {
    ...term,
    childrenLoaded: nestedChildren.length > 0,
    treeChildren: nestedChildren,
  };
}

function isGlossaryTerm(value: unknown): value is GlossaryTerm {
  return Boolean(
    value &&
      typeof value === "object" &&
      "name" in value &&
      ("id" in value || "fullyQualifiedName" in value)
  );
}

function termKey(term: GlossaryTerm) {
  return normalizeGlossaryFqn(term) || term.id || term.name;
}

function mergeUniqueNodes(current: GlossaryTermTreeNode[], next: GlossaryTermTreeNode[]) {
  const seen = new Set(current.map(termKey));
  const merged = [...current];
  for (const node of next) {
    const key = termKey(node);
    if (!key || seen.has(key)) {
      continue;
    }
    seen.add(key);
    merged.push(node);
  }
  return merged;
}

function updateNode(
  nodes: GlossaryTermTreeNode[],
  key: string,
  updater: (node: GlossaryTermTreeNode) => GlossaryTermTreeNode
): GlossaryTermTreeNode[] {
  return nodes.map((node) => {
    if (termKey(node) === key) {
      return updater(node);
    }
    if (node.treeChildren.length) {
      return {
        ...node,
        treeChildren: updateNode(node.treeChildren, key, updater),
      };
    }
    return node;
  });
}

function findNode(nodes: GlossaryTermTreeNode[], key: string): GlossaryTermTreeNode | undefined {
  for (const node of nodes) {
    if (termKey(node) === key) {
      return node;
    }
    const child = findNode(node.treeChildren, key);
    if (child) {
      return child;
    }
  }
  return undefined;
}

function removeTermNode(
  nodes: GlossaryTermTreeNode[],
  term: GlossaryTerm
): {
  nodes: GlossaryTermTreeNode[];
  parentKey?: string;
  removedNode?: GlossaryTermTreeNode;
} {
  const targetIndex = nodes.findIndex((node) => isSameTerm(node, term));
  if (targetIndex >= 0) {
    return {
      nodes: nodes.filter((_, index) => index !== targetIndex),
      removedNode: nodes[targetIndex],
    };
  }

  for (const node of nodes) {
    const result = removeTermNode(node.treeChildren, term);
    if (!result.removedNode) {
      continue;
    }

    const removedDirectChild = result.parentKey === undefined;
    const nextChildrenCount = removedDirectChild
      ? Math.max(0, (node.childrenCount ?? node.treeChildren.length) - 1)
      : node.childrenCount;
    return {
      nodes: nodes.map((current) =>
        current === node
          ? {
              ...node,
              childrenCount: nextChildrenCount,
              childrenPagingAfter: nextChildrenCount === 0 ? undefined : node.childrenPagingAfter,
              treeChildren: result.nodes,
            }
          : current
      ),
      parentKey: result.parentKey ?? termKey(node),
      removedNode: result.removedNode,
    };
  }

  return { nodes };
}

function collectNodeKeys(node: GlossaryTermTreeNode) {
  const keys = new Set<string>();
  const key = termKey(node);
  if (key) {
    keys.add(key);
  }
  for (const child of node.treeChildren) {
    for (const childKey of collectNodeKeys(child)) {
      keys.add(childKey);
    }
  }
  return keys;
}

function updateTermNode(nodes: GlossaryTermTreeNode[], term: GlossaryTerm): GlossaryTermTreeNode[] {
  return nodes.map((node) => {
    if (isSameTerm(node, term)) {
      const updated = termToTreeNode({
        ...term,
        children: term.children ?? node.children,
        childrenCount: term.childrenCount ?? node.childrenCount,
      });
      return {
        ...node,
        ...updated,
        childrenLoaded: node.childrenLoaded,
        childrenPagingAfter: node.childrenPagingAfter,
        treeChildren: node.treeChildren,
      };
    }

    if (node.treeChildren.length) {
      return {
        ...node,
        treeChildren: updateTermNode(node.treeChildren, term),
      };
    }

    return node;
  });
}

function isSameTerm(current: GlossaryTerm, next: GlossaryTerm) {
  const currentKeys = termIdentityKeys(current);
  return [...termIdentityKeys(next)].some((key) => currentKeys.has(key));
}

function termIdentityKeys(term: GlossaryTerm) {
  return new Set(
    [term.id, term.fullyQualifiedName, normalizeGlossaryFqn(term), term.name].filter(
      (key): key is string => Boolean(key)
    )
  );
}

function resetTreeState() {
  rootNodes.value = [];
  expandedKeys.value = new Set();
  rootPagingAfter.value = undefined;
  searchOffset.value = 0;
  total.value = undefined;
  hasMoreRoot.value = false;
  error.value = "";
}

function isNodeExpanded(node: GlossaryTermTreeNode) {
  const key = termKey(node);
  return Boolean(key && expandedKeys.value.has(key));
}

function isNodeLoading(node: GlossaryTermTreeNode) {
  const key = termKey(node);
  return Boolean(key && loadingChildrenKeys.value.has(key));
}

function canAddChildTerm(term: GlossaryTerm) {
  return (
    glossaryDisabled.value === false &&
    !term.deleted &&
    !term.disabled &&
    !isSystemProvider(term) &&
    Boolean(normalizeGlossaryFqn(term)) &&
    (term.entityStatus ?? "Approved") === "Approved"
  );
}

function canAddRootTerm() {
  return Boolean(props.rootTerm && canAddChildTerm(props.rootTerm));
}

function addRootTerm() {
  if (props.rootTerm && canAddRootTerm()) {
    emit("add", props.rootTerm);
  }
}

function isDescendantOfScope(term: GlossaryTerm, scopeFqn: string) {
  const fqn = normalizeGlossaryFqn(term);
  return Boolean(fqn && fqn !== scopeFqn && fqn.startsWith(`${scopeFqn}.`));
}

function escapeTooltipContent(text: string) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}
</script>

<template>
  <section class="flex h-full min-h-0 flex-1 flex-col overflow-hidden bg-background px-4 pb-4" :class="props.class">
    <div class="flex flex-1 items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground" v-if="!glossary">暂无可展示的术语</div>
    <template v-else>
      <div class="mb-3 flex shrink-0 flex-wrap items-center justify-between gap-2">
        <div class="flex min-w-0 flex-wrap items-center gap-2">
          <div class="relative w-full sm:w-80">
            <SearchIcon class="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input class="pl-8" placeholder="搜索术语" v-model="keyword" />
          </div>
          <Select v-model="selectedStatus">
            <SelectTrigger class="w-36">
              <SelectValue placeholder="状态" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="option in GLOSSARY_STATUS_OPTIONS" :key="option.value" :value="option.value">
                {{ option.label }}
              </SelectItem>
            </SelectContent>
          </Select>
        </div>

        <div class="flex items-center gap-2">
          <Badge class="rounded-lg" variant="outline"> {{ visibleRows.filter((row) => row.kind === "term").length }}/ {{ scopeTotal ?? "?" }} </Badge>
          <Button size="sm" type="button" variant="outline" :disabled="loading" @click="refresh(true)">
            <RefreshCwIcon class="size-4" />
            刷新
          </Button>
          <Button size="sm" type="button" v-if="canAddRootTerm()" :disabled="loading" @click="addRootTerm">
            <PlusIcon class="size-4" />
            新增子术语
          </Button>
        </div>
      </div>

      <div class="relative min-h-0 overflow-hidden rounded-md bg-background">
        <div class="h-full overflow-auto rounded-[inherit] bg-background">
          <Table class="table-fixed bg-background" :style="treeTableStyle">
          <colgroup>
            <col v-for="column in treeTableColumns" :key="column.key" :style="{ width: column.width }" />
          </colgroup>
          <TableHeader class="sticky top-0 z-20 bg-background">
            <TableRow>
              <TableHead v-for="column in treeTableColumns" :key="column.key">
                {{ column.label }}
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <template v-if="loading">
              <TableRow v-for="index in 3" :key="index">
                <TableCell
                  v-for="cellIndex in TREE_TABLE_SKELETON_COLUMN_COUNT"
                  :key="cellIndex"
                  :colspan="cellIndex === TREE_TABLE_SKELETON_COLUMN_COUNT ? TREE_TABLE_COLUMN_COUNT - TREE_TABLE_SKELETON_COLUMN_COUNT + 1 : 1">
                  <Skeleton class="h-8 w-full" />
                </TableCell>
              </TableRow>
            </template>

            <template v-else-if="visibleRows.length">
              <template v-for="row in visibleRows" :key="row.kind === 'term' ? termKey(row.node) : `${termKey(row.parent)}-load-more`">
                <TableRow class="group" v-if="row.kind === 'term'">
                  <TableCell>
                    <div
                      class="flex min-w-0 items-center gap-2"
                      :class="{ 'gap-0': (row.node.childrenCount ?? 0) === 0 }"
                      :style="{ paddingLeft: `${row.depth * 24}px` }">
                      <Button
                        class="size-6 shrink-0"
                        size="icon-sm"
                        type="button"
                        variant="ghost"
                        v-if="(row.node.childrenCount ?? 0) > 0"
                        :aria-label="isNodeExpanded(row.node) ? '收起子术语' : '展开子术语'"
                        :disabled="isNodeLoading(row.node)"
                        @click="toggleNode(row.node)">
                        <Loader2Icon class="size-4 animate-spin" v-if="isNodeLoading(row.node)" />
                        <ChevronDownIcon class="size-4" v-else-if="isNodeExpanded(row.node)" />
                        <ChevronRightIcon class="size-4" v-else />
                      </Button>
                      <span class="size-7 shrink-0 text-center" v-else-if="!row.node.childrenCount">#</span>

                      <div class="min-w-0 flex-1">
                        <SmartTooltip class="block min-w-0 truncate" only-ellipsis-open :content="glossaryDisplayName(row.node)">
                          <RouterLink
                            class="block max-w-full truncate text-left font-medium group-hover:text-primary hover:underline"
                            :style="isSafeCssColor(row.node.style?.color) ? { color: row.node.style?.color } : undefined"
                            :to="termDetailPath(row.node)">
                            {{ glossaryDisplayName(row.node) }}
                          </RouterLink>
                        </SmartTooltip>
                        <SmartTooltip
                          class="mt-0.5 block min-w-0 truncate text-xs text-muted-foreground"
                          only-ellipsis-open
                          v-if="row.node.fullyQualifiedName && row.node.fullyQualifiedName !== row.node.name"
                          :content="row.node.fullyQualifiedName">
                          {{ row.node.fullyQualifiedName }}
                        </SmartTooltip>
                      </div>
                    </div>
                  </TableCell>

                  <TableCell>
                    <span class="text-sm text-muted-foreground" v-if="!row.node.description">--</span>
                    <SmartTooltip
                      class="block min-w-0 truncate text-sm text-muted-foreground"
                      only-ellipsis-open
                      v-else
                      :content="stripHtml(row.node.description)">
                      {{ stripHtml(row.node.description) }}
                    </SmartTooltip>
                  </TableCell>

                  <TableCell>
                    <GlossaryStatusBadge :status="row.node.entityStatus" />
                  </TableCell>

                  <TableCell>
                    <span class="text-sm text-muted-foreground" v-if="!row.node.owners?.length">--</span>
                    <div class="flex min-w-0 items-center gap-1" v-else>
                      <SmartTooltip class="min-w-0 max-w-28" only-ellipsis-open :content="escapeTooltipContent(entityReferenceDisplayName(row.node.owners[0]))">
                        <Badge class="block max-w-full justify-start truncate rounded-md" variant="outline">
                          {{ entityReferenceDisplayName(row.node.owners[0]) }}
                        </Badge>
                      </SmartTooltip>
                      <SmartTooltip
                        class="shrink-0"
                        content-class="max-w-sm"
                        v-if="row.node.owners.length > 1"
                        :content="escapeTooltipContent(entityReferencesText(row.node.owners))">
                        <span class="cursor-default text-xs text-muted-foreground">+{{ row.node.owners.length - 1 }}</span>
                      </SmartTooltip>
                    </div>
                  </TableCell>

                  <TableCell>
                    <div class="flex items-center gap-2">
                      <Button class="h-8 px-0" size="sm" type="button" variant="link" v-if="canAddChildTerm(row.node)" @click="emit('add', row.node)">
                        新增
                      </Button>
                      <RowActions
                        :actions="[
                          {
                            key: 'edit',
                            label: '编辑',
                            icon: SquarePenIcon,
                            disabled: glossaryDisabled || isSystemProvider(row.node),
                            onClick: () => emit('edit', row.node),
                          },
                          {
                            key: 'delete',
                            label: '删除',
                            icon: Trash2Icon,
                            variant: 'destructive',
                            disabled: !canManageGlossaryTerm(glossary, row.node),
                            onClick: () => emit('delete', row.node),
                          },
                        ]" />
                    </div>
                  </TableCell>
                </TableRow>

                <TableRow v-else>
                  <TableCell :colspan="TREE_TABLE_COLUMN_COUNT">
                    <div class="flex items-center" :style="{ paddingLeft: `${row.depth * 24 + 36}px` }">
                      <Button size="sm" type="button" variant="ghost" :disabled="isNodeLoading(row.parent)" @click="loadChildren(row.parent, true)">
                        <Loader2Icon class="size-4 animate-spin" v-if="isNodeLoading(row.parent)" />
                        加载更多子术语
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              </template>
            </template>

            <TableRow v-else>
              <TableCell :colspan="TREE_TABLE_COLUMN_COUNT">
                <Empty class="mx-auto max-w-md p-8 text-center">
                  <EmptyHeader>
                    <EmptyTitle>{{ error ? "术语加载失败" : rootTerm ? "暂无子术语" : "暂无术语" }}</EmptyTitle>
                    <EmptyDescription>
                      {{ error || (keyword ? "没有匹配当前条件的子术语。" : rootTerm ? "当前术语下暂无直属子术语。" : "当前业务术语下暂无根术语。") }}
                    </EmptyDescription>
                  </EmptyHeader>
                  <div class="mt-4 flex justify-center gap-2" v-if="error || canAddRootTerm()">
                    <Button size="sm" type="button" variant="outline" v-if="error" @click="refresh(true)">重试</Button>
                    <Button size="sm" type="button" v-if="canAddRootTerm()" @click="addRootTerm">
                      <PlusIcon class="size-4" />
                      新增子术语
                    </Button>
                  </div>
                </Empty>
              </TableCell>
            </TableRow>
          </TableBody>
          </Table>
        </div>
        <div aria-hidden="true" class="pointer-events-none absolute inset-0 z-30 rounded-[inherit] border"></div>
      </div>

      <div class="flex shrink-0 justify-center py-3" v-if="hasMoreRoot">
        <Button size="sm" type="button" variant="outline" :disabled="loadingMoreRoot" @click="loadRootTerms(false)">
          <Loader2Icon class="size-4 animate-spin" v-if="loadingMoreRoot" />
          {{ rootTerm ? "加载更多子术语" : "加载更多根术语" }}
        </Button>
      </div>
    </template>
  </section>
</template>
