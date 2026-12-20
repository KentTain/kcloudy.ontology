<template>
  <aside class="flex h-full w-75 min-w-0 flex-col overflow-hidden rounded-lg bg-background shadow-xs">
    <div class="flex items-center justify-between border-b px-4 py-3">
      <div class="min-w-0">
        <h2 class="truncate text-sm font-semibold">业务术语</h2>
        <p class="truncate text-xs text-muted-foreground">Governance / Glossary</p>
      </div>
      <div class="flex items-center gap-2">
        <Button aria-label="刷新业务术语" size="icon-sm" title="刷新业务术语" type="button" variant="ghost" @click="emit('retry')">
          <RefreshCwIcon class="size-4" />
        </Button>
        <Button aria-label="新增业务术语" size="icon-sm" title="新增业务术语" type="button" variant="ghost" @click="emit('add')">
          <PlusIcon class="size-4" />
        </Button>
        <Button
          v-if="showRelations"
          aria-label="术语关系"
          data-testid="glossary-relations-button"
          size="icon-sm"
          title="术语关系"
          type="button"
          variant="ghost"
          @click="emit('relations')">
          <ArrowLeftRightIcon class="size-4" />
        </Button>
      </div>
    </div>

    <div class="glossary-side-nav-scroll min-h-0 flex-1 overflow-y-auto overflow-x-hidden p-3">
      <div aria-hidden="true" class="grid gap-1" v-if="loading">
        <div class="flex w-full min-w-0 items-center gap-1 overflow-hidden rounded-md pr-1" v-for="(row, index) in skeletonRows" :key="index">
          <div class="flex min-w-0 flex-1 items-center gap-3 overflow-hidden px-2 py-2">
            <Skeleton class="size-8 shrink-0 rounded-md" />
            <div class="min-w-0 flex-1 space-y-2 overflow-hidden">
              <Skeleton :class="cn('h-4 max-w-full', row.titleWidth)" />
              <Skeleton :class="cn('h-3 max-w-full', row.metaWidth)" />
            </div>
          </div>
          <Skeleton class="size-8 shrink-0 rounded-md opacity-70" />
        </div>
      </div>

      <div class="rounded-md border border-dashed p-6 text-center text-sm text-muted-foreground" v-else-if="glossaries.length === 0">暂无业务术语</div>

      <nav class="grid min-w-0 gap-0.5 overflow-hidden" v-else>
        <template v-for="row in visibleRows" :key="row.key">
          <!-- 术语库节点（一级） -->
          <div
            v-if="row.kind === 'glossary'"
            :class="cn(
              'group flex w-full min-w-0 max-w-full items-center gap-1 overflow-hidden rounded-md pr-1 transition hover:bg-accent hover:text-accent-foreground',
              selectedGlossaryFqn === row.node?.key ? 'bg-accent text-accent-foreground' : 'text-muted-foreground',
            )">
            <button
              class="flex min-w-0 flex-1 items-center gap-1 overflow-hidden px-1 py-1.5 text-left text-sm"
              type="button"
              @click="row.node && handleGlossaryClick(row.node)">
              <span
                aria-hidden="true"
                class="flex size-5 shrink-0 items-center justify-center rounded hover:bg-accent"
                role="button"
                tabindex="-1"
                :title="row.node?.expanded ? '收起' : row.node?.hasTerms ? '展开' : undefined"
                @click.stop="row.node && toggleGlossary(row.node)">
                <Loader2Icon class="size-3.5 animate-spin text-muted-foreground" v-if="row.node?.loading" />
                <ChevronRightIcon
                  v-else-if="row.node?.hasTerms"
                  :class="cn('size-4 text-muted-foreground transition-transform', row.node.expanded && 'rotate-90')" />
                <span class="size-4" v-else></span>
              </span>
              <div class="flex size-8 shrink-0 items-center justify-center rounded-md bg-[#ebfbf5] text-[#24b47e]">
                <BookMarkedIcon class="size-4" />
              </div>
              <span class="min-w-0 flex-1 overflow-hidden">
                <SmartTooltip
                  class="block w-full min-w-0 max-w-full overflow-hidden truncate whitespace-nowrap font-medium text-foreground"
                  only-ellipsis-open
                  :content="row.node?.displayName ?? ''">
                  {{ row.node?.displayName }}
                </SmartTooltip>
                <span class="mt-1 flex min-w-0 max-w-full items-center gap-2 overflow-hidden">
                  <GlossaryStatusBadge disabled short v-if="row.node?.disabled" />
                  <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline" v-if="row.node?.systemProvider">系统</Badge>
                  <span class="min-w-0 truncate text-xs text-muted-foreground">{{ row.node?.name }}</span>
                  <span class="min-w-0 truncate text-xs text-muted-foreground">{{ row.node?.termCount ?? 0 }} 个术语</span>
                </span>
              </span>
            </button>

            <DropdownMenu :modal="false">
              <DropdownMenuTrigger as-child>
                <Button
                  class="shrink-0 opacity-0 transition-opacity group-hover:opacity-100 data-[state=open]:opacity-100"
                  size="icon-sm"
                  type="button"
                  variant="ghost"
                  :aria-label="`更多操作 ${row.node?.displayName}`">
                  <MoreHorizontalIcon class="size-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" class="w-32">
                <DropdownMenuItem @click.stop="row.node && emit('edit', row.node.glossary)">
                  <EditIcon class="size-4" />
                  编辑
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  variant="destructive"
                  :disabled="!row.node?.canDelete"
                  @click.stop="row.node && emit('delete', row.node.glossary)">
                  <Trash2Icon class="size-4" />
                  删除
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>

          <!-- 术语节点（二~四级，四级为叶子不再展开） -->
          <button
            v-else-if="row.kind === 'term'"
            :class="cn(
              'flex w-full min-w-0 max-w-full items-center gap-1 overflow-hidden rounded-md py-1.5 pr-1 text-left text-sm transition hover:bg-accent hover:text-accent-foreground',
              selectedTermFqn === row.term?.fqn ? 'bg-accent text-accent-foreground' : 'text-muted-foreground',
            )"
            :style="{ paddingLeft: `${(row.depth - 1) * 16 + 24}px` }"
            type="button"
            @click="row.term && emit('select-term', row.term.fqn)">
            <span
              v-if="row.term && canExpandTerm(row)"
              aria-hidden="true"
              class="flex size-5 shrink-0 items-center justify-center rounded hover:bg-accent"
              role="button"
              tabindex="-1"
              :title="row.term.expanded ? '收起' : '展开'"
              @click.stop="toggleTerm(row.term)">
              <ChevronRightIcon
                :class="cn('size-4 text-muted-foreground transition-transform', row.term.expanded && 'rotate-90')" />
            </span>
            <span class="size-5 shrink-0" v-else></span>
            <span class="min-w-0 flex-1 overflow-hidden">
              <SmartTooltip
                class="block w-full min-w-0 max-w-full overflow-hidden truncate whitespace-nowrap"
                only-ellipsis-open
                :content="row.term ? termDisplayName(row.term.term) : ''">
                {{ row.term ? termDisplayName(row.term.term) : "" }}
              </SmartTooltip>
            </span>
            <Badge
              v-if="row.term && row.term.children.length > 0 && !row.term.expanded"
              class="h-4.5 min-w-4.5 shrink-0 rounded-sm px-1.25 text-[11px]"
              variant="secondary">
              {{ row.term.children.length }}
            </Badge>
          </button>
        </template>
      </nav>
    </div>
  </aside>
</template>

<script lang="ts" setup>
import {
  ArrowLeftRightIcon,
  BookMarkedIcon,
  ChevronRightIcon,
  EditIcon,
  Loader2Icon,
  MoreHorizontalIcon,
  PlusIcon,
  RefreshCwIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { SmartTooltip } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { type Glossary, type GlossaryTerm, metadataClient } from "@/ontology/api/om";
import GlossaryStatusBadge from "./GlossaryStatusBadge.vue";
import {
  canDeleteGlossary,
  glossaryDisplayName,
  isSystemProvider,
  normalizeGlossaryFqn,
} from "./glossary-utils";
import { termDisplayName } from "./term-details/glossary-term-detail-types";

const props = defineProps<{
  error?: string;
  glossaries: Glossary[];
  loading?: boolean;
  selectedGlossaryFqn?: string;
  selectedTermFqn?: string;
  /** 术语关系入口显隐（ontology:relation-type:read 门禁由父级判定） */
  showRelations?: boolean;
}>();

const emit = defineEmits<{
  add: [];
  delete: [glossary: Glossary];
  edit: [glossary: Glossary];
  relations: [];
  retry: [];
  "select-glossary": [fqn: string];
  "select-term": [fqn: string];
}>();

/** 树的层级上限：库(0) → 术语(1) → 子术语(2) → 孙术语(3)，孙术语为叶子 */
const TERM_TREE_MAX_DEPTH = 3;
/** 单库术语全量拉取上限（术语管理全量面在右侧详情，树只做导航） */
const GLOSSARY_TERM_FETCH_LIMIT = 1000;
/** 全量拉取用轻量字段（childrenCount 后端不下发，子节点数由前端按 FQN 段计算） */
const TERM_TREE_FIELDS = [
  "fullyQualifiedName",
  "name",
  "displayName",
  "entityStatus",
  "disabled",
  "provider",
];

interface TermTreeNode {
  children: TermTreeNode[];
  expanded: boolean;
  fqn: string;
  term: GlossaryTerm;
}

interface GlossaryNodeState {
  canDelete: boolean;
  disabled?: boolean;
  displayName: string;
  expanded: boolean;
  glossary: Glossary;
  hasTerms: boolean;
  key: string;
  loading: boolean;
  name: string;
  rootTerms: TermTreeNode[];
  systemProvider: boolean;
  termCount?: number;
}

interface TreeRow {
  depth: number;
  key: string;
  kind: "glossary" | "term";
  node?: GlossaryNodeState;
  term?: TermTreeNode;
}

const skeletonRows = [
  { metaWidth: "w-20", titleWidth: "w-32" },
  { metaWidth: "w-28", titleWidth: "w-40" },
  { metaWidth: "w-16", titleWidth: "w-28" },
  { metaWidth: "w-24", titleWidth: "w-36" },
  { metaWidth: "w-18", titleWidth: "w-30" },
  { metaWidth: "w-28", titleWidth: "w-36" },
];

const glossaryStates = ref<Record<string, GlossaryNodeState>>({});
const requestIds = new Map<string, number>();

watch(
  () => props.error,
  (error) => {
    if (error) {
      toast.error(error);
    }
  }
);

/** 库列表变化后重建节点状态，保留既有展开/子树缓存 */
watch(
  () => props.glossaries,
  (glossaries) => {
    const next: Record<string, GlossaryNodeState> = {};
    for (const glossary of glossaries) {
      const key = normalizeGlossaryFqn(glossary);
      const existing = glossaryStates.value[key];
      next[key] = existing
        ? { ...existing, displayName: glossaryDisplayName(glossary), glossary, key }
        : createGlossaryNode(glossary, key);
    }
    glossaryStates.value = next;
  },
  { immediate: true }
);

watch(
  () => props.selectedGlossaryFqn,
  (fqn) => {
    if (!fqn || props.selectedTermFqn) {
      return;
    }
    const node = glossaryStates.value[fqn];
    if (node && !node.expanded) {
      void toggleGlossary(node);
    }
  },
  { immediate: true }
);

watch(
  () => [props.selectedTermFqn, props.selectedGlossaryFqn, props.glossaries.length] as const,
  ([termFqn, glossaryFqn]) => {
    if (!termFqn || !glossaryFqn) {
      return;
    }
    void revealTerm(glossaryFqn, termFqn);
  },
  { immediate: true }
);

function createGlossaryNode(glossary: Glossary, key: string): GlossaryNodeState {
  return {
    canDelete: canDeleteGlossary(glossary),
    disabled: glossary.disabled,
    displayName: glossaryDisplayName(glossary),
    expanded: false,
    glossary,
    hasTerms: (glossary.termCount ?? 0) > 0,
    key,
    loading: false,
    name: glossary.name,
    rootTerms: [],
    systemProvider: isSystemProvider(glossary),
    termCount: glossary.termCount,
  };
}

function handleGlossaryClick(node: GlossaryNodeState) {
  emit("select-glossary", node.key);
  if (!node.expanded && node.hasTerms) {
    void toggleGlossary(node);
  }
}

async function toggleGlossary(node: GlossaryNodeState) {
  if (node.loading) {
    return;
  }
  if (!node.expanded) {
    node.expanded = true;
    if (node.rootTerms.length === 0) {
      await loadGlossaryTerms(node);
    }
    return;
  }
  node.expanded = false;
}

function canExpandTerm(row: { depth: number; term?: TermTreeNode }) {
  return Boolean(row.term && row.depth < TERM_TREE_MAX_DEPTH && row.term.children.length > 0);
}

function toggleTerm(node: TermTreeNode) {
  node.expanded = !node.expanded;
}

/** 单次拉取库下全部术语，按 FQN 相对段数组树（后端不下发 childrenCount） */
async function loadGlossaryTerms(node: GlossaryNodeState) {
  node.loading = true;
  const requestId = (requestIds.get(node.key) ?? 0) + 1;
  requestIds.set(node.key, requestId);
  try {
    const response = await metadataClient.api.glossary.listGlossaryTerms({
      fields: TERM_TREE_FIELDS,
      glossary: node.key,
      limit: GLOSSARY_TERM_FETCH_LIMIT,
    });
    if (requestIds.get(node.key) !== requestId) {
      return;
    }
    node.rootTerms = buildTermTree(node.key, response.data);
    node.hasTerms = node.rootTerms.length > 0 || (node.termCount ?? 0) > 0;
  } catch (error) {
    if (requestIds.get(node.key) === requestId && !isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "术语加载失败");
    }
    node.expanded = false;
  } finally {
    if (requestIds.get(node.key) === requestId) {
      node.loading = false;
    }
  }
}

/** 按 FQN 相对段数建树，超过四级的层级不出现在树中（管理走右侧详情） */
function buildTermTree(glossaryFqn: string, terms: GlossaryTerm[]): TermTreeNode[] {
  const nodesByFqn = new Map<string, TermTreeNode>();
  const roots: TermTreeNode[] = [];

  const sorted = [...terms].sort((a, b) =>
    (a.fullyQualifiedName || a.name || "").localeCompare(b.fullyQualifiedName || b.name || "")
  );

  for (const term of sorted) {
    const fqn = term.fullyQualifiedName || term.name || "";
    if (!fqn || nodesByFqn.has(fqn)) {
      continue;
    }
    const node: TermTreeNode = { children: [], expanded: false, fqn, term };
    nodesByFqn.set(fqn, node);

    const relative = fqn.startsWith(`${glossaryFqn}.`)
      ? fqn.slice(glossaryFqn.length + 1)
      : fqn;
    const segments = relative.split(".").filter(Boolean);
    const depth = segments.length;
    const parentFqn =
      depth > 1 ? fqn.slice(0, fqn.length - segments[depth - 1].length - 1) : "";
    const parent = depth > 1 ? nodesByFqn.get(parentFqn) : undefined;

    if (parent && depth <= TERM_TREE_MAX_DEPTH) {
      parent.children.push(node);
    } else if (depth === 1) {
      roots.push(node);
    }
    // 深度超限的节点不入树（父节点已在四级截断处不可展开，仍能经右侧详情管理）
  }

  return roots;
}

/** 术语树选中后展开到目标节点（深链恢复），库下全量数据无需逐级请求 */
async function revealTerm(glossaryFqn: string, termFqn: string) {
  const node = glossaryStates.value[glossaryFqn];
  if (!node) {
    return;
  }
  if (!node.expanded) {
    node.expanded = true;
  }
  if (node.rootTerms.length === 0) {
    await loadGlossaryTerms(node);
  }

  const expandChain = (terms: TermTreeNode[]): boolean => {
    for (const item of terms) {
      if (termFqn === item.fqn) {
        return true;
      }
      if (termFqn.startsWith(`${item.fqn}.`) && item.children.length > 0) {
        if (expandChain(item.children)) {
          item.expanded = true;
          return true;
        }
      }
    }
    return false;
  };
  expandChain(node.rootTerms);
}

/** 结构变化（术语增删改）后重建指定库子树，保留展开态 */
async function refreshGlossary(glossaryFqn?: string) {
  const target = glossaryFqn ?? props.selectedGlossaryFqn;
  if (!target) {
    return;
  }
  const node = glossaryStates.value[target];
  if (!node) {
    return;
  }
  node.hasTerms = (node.glossary.termCount ?? 0) > 0 || node.rootTerms.length > 0;
  if (!node.expanded) {
    return;
  }
  const expandedKeys = collectExpandedKeys(node.rootTerms);
  await loadGlossaryTerms(node);
  restoreExpansion(node.rootTerms, expandedKeys);
}

function collectExpandedKeys(terms: TermTreeNode[]) {
  const keys = new Set<string>();
  const walk = (nodes: TermTreeNode[]) => {
    for (const item of nodes) {
      if (item.expanded) {
        keys.add(item.fqn);
        walk(item.children);
      }
    }
  };
  walk(terms);
  return keys;
}

function restoreExpansion(terms: TermTreeNode[], keys: Set<string>) {
  for (const item of terms) {
    if (keys.has(item.fqn)) {
      item.expanded = true;
      restoreExpansion(item.children, keys);
    }
  }
}

function appendTermRows(rows: TreeRow[], terms: TermTreeNode[], depth: number, keyPrefix: string) {
  for (const term of terms) {
    rows.push({
      depth,
      key: `${keyPrefix}/${term.fqn}`,
      kind: "term",
      term,
    });
    if (term.expanded && depth < TERM_TREE_MAX_DEPTH) {
      appendTermRows(rows, term.children, depth + 1, `${keyPrefix}/${term.fqn}`);
    }
  }
}

const visibleRows = computed<TreeRow[]>(() => {
  const rows: TreeRow[] = [];
  for (const node of Object.values(glossaryStates.value)) {
    rows.push({ depth: 0, key: node.key, kind: "glossary", node });
    if (!node.expanded) {
      continue;
    }
    appendTermRows(rows, node.rootTerms, 1, node.key);
  }
  return rows;
});

defineExpose({
  refreshGlossary,
  revealTerm,
});

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}
</script>

<style scoped>
.glossary-side-nav-scroll {
  scrollbar-width: none;
}

.glossary-side-nav-scroll::-webkit-scrollbar {
  width: 0;
  height: 0;
}

.glossary-side-nav-scroll:hover {
  scrollbar-color: #ccc transparent;
  scrollbar-width: thin;
}

.glossary-side-nav-scroll:hover::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

.glossary-side-nav-scroll:hover::-webkit-scrollbar-track {
  background: transparent;
}
</style>
