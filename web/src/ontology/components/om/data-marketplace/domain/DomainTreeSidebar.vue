<script lang="ts" setup>
import { onClickOutside, watchDebounced } from "@vueuse/core";
import {
  ChevronDownIcon,
  ChevronRightIcon,
  GlobeIcon,
  Loader2Icon,
  MoreHorizontalIcon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  SquarePenIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, nextTick, ref, watch } from "vue";
import { toast } from "vue-sonner";
import type { TreeNode, TreeNodeValue } from "@/components";
import { ShadcnTree } from "@/components";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { type Domain, metadataClient } from "@/ontology/api/om";
import { domainDisplayName, domainFqn } from "./domain-utils";

const props = defineProps<{
  selectedFqn?: string;
}>();

const emit = defineEmits<{
  addSubDomain: [value: Domain];
  delete: [value: Domain];
  edit: [value: Domain];
  loaded: [value: Domain[]];
  select: [fqn: string];
}>();

interface DomainTreeNode extends TreeNode {
  children: DomainTreeNode[];
  domain: Domain;
}

const keyword = ref("");
const rootNodes = ref<Domain[]>([]);
const searchResults = ref<Domain[]>([]);
const loading = ref(false);
const searchLoading = ref(false);
const domainSearchOpen = ref(false);
const domainSearchRef = ref<HTMLElement>();
const childrenByFqn = ref<Record<string, Domain[]>>({});
const loadedFqns = ref(new Set<string>());
const selectedTreeValues = ref<TreeNodeValue[]>([]);
const expandedTreeValues = ref<TreeNodeValue[]>([]);
let searchRequestId = 0;

const treeData = computed<DomainTreeNode[]>(() => {
  if (keyword.value.trim()) {
    return searchResults.value.map(domainToNode);
  }
  return rootNodes.value.map(domainToNode);
});

onClickOutside(domainSearchRef, closeDomainSearch);

watchDebounced(
  keyword,
  () => {
    void searchDomains();
  },
  { debounce: 300, maxWait: 800 }
);

watch(
  [() => props.selectedFqn, treeData],
  () => {
    syncSelectedTreeValue();
  },
  { immediate: true }
);

void loadRoot(true);

defineExpose({
  refresh: loadRoot,
  updateDomain,
});

async function loadRoot(reset = false) {
  if (reset) {
    rootNodes.value = [];
    searchResults.value = [];
    childrenByFqn.value = {};
    loadedFqns.value = new Set();
    expandedTreeValues.value = [];
  }
  loading.value = true;
  try {
    const response = await metadataClient.api.domain.listDomainHierarchy({
      deleted: false,
      limit: 100,
    });
    rootNodes.value = response.items;
    emit("loaded", response.items);
    if (!props.selectedFqn && response.items[0]) {
      const fqn = domainFqn(response.items[0]);
      if (fqn) {
        emit("select", fqn);
      }
    }
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "域树加载失败");
  } finally {
    loading.value = false;
  }
}

async function loadChildren(parent: Domain) {
  const key = domainFqn(parent);
  if (!key) {
    return [];
  }
  if (loadedFqns.value.has(key)) {
    return childrenByFqn.value[key] ?? [];
  }
  try {
    const response = await metadataClient.api.domain.listDomainHierarchy({
      directChildrenOf: key,
      limit: 100,
    });
    childrenByFqn.value = {
      ...childrenByFqn.value,
      [key]: response.items,
    };
    loadedFqns.value = new Set([...loadedFqns.value, key]);
    return response.items;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "子域加载失败");
  }
  return [];
}

async function searchDomains() {
  const query = keyword.value.trim();
  searchRequestId += 1;
  const requestId = searchRequestId;
  if (!query) {
    searchResults.value = [];
    searchLoading.value = false;
    return;
  }

  searchLoading.value = true;
  try {
    const response = await metadataClient.api.domain.searchDomains({
      deleted: false,
      page: 1,
      query,
      size: 100,
    });
    if (requestId !== searchRequestId) {
      return;
    }
    searchResults.value = response.items;
    emit("loaded", response.items);
  } catch (error) {
    if (requestId === searchRequestId) {
      toast.error(error instanceof Error ? error.message : "域搜索失败");
    }
  } finally {
    if (requestId === searchRequestId) {
      searchLoading.value = false;
    }
  }
}

function domainToNode(domain: Domain): DomainTreeNode {
  const key = domainFqn(domain);
  const children = key ? (childrenByFqn.value[key] ?? []) : [];
  const hasKnownChildren =
    children.length > 0 || (domain.childrenCount ?? domain.children?.length ?? 0) > 0;
  return {
    children: children.map(domainToNode),
    domain,
    isLeaf: !hasKnownChildren,
    label: domainDisplayName(domain),
    selected: Boolean(props.selectedFqn && props.selectedFqn === key),
    value: domainNodeValue(domain),
  };
}

function updateDomain(updatedDomain: Domain) {
  rootNodes.value = replaceDomainInList(rootNodes.value, updatedDomain);
  searchResults.value = replaceDomainInList(searchResults.value, updatedDomain);

  const nextChildrenByFqn: Record<string, Domain[]> = {};
  for (const [fqn, children] of Object.entries(childrenByFqn.value)) {
    nextChildrenByFqn[fqn] = replaceDomainInList(children, updatedDomain);
  }
  childrenByFqn.value = nextChildrenByFqn;
  syncSelectedTreeValue();
}

function replaceDomainInList(domains: Domain[], updatedDomain: Domain) {
  let changed = false;
  const nextDomains = domains.map((domain) => {
    if (!isSameDomain(domain, updatedDomain)) {
      return domain;
    }
    changed = true;
    return mergeDomainForTree(domain, updatedDomain);
  });
  return changed ? nextDomains : domains;
}

function isSameDomain(left: Domain, right: Domain) {
  const leftFqn = domainFqn(left);
  const rightFqn = domainFqn(right);
  return Boolean(
    (left.id && right.id && left.id === right.id) || (leftFqn && rightFqn && leftFqn === rightFqn)
  );
}

function mergeDomainForTree(current: Domain, updated: Domain) {
  return {
    ...current,
    ...updated,
    children: updated.children ?? current.children,
    childrenCount: updated.childrenCount ?? current.childrenCount,
    parent: updated.parent ?? current.parent,
  };
}

function domainNodeValue(domain: Domain) {
  return domainFqn(domain) || domain.id || domain.name || domainDisplayName(domain);
}

function handleTreeClick(node: TreeNode) {
  const domain = (node as DomainTreeNode).domain;
  const fqn = domainFqn(domain);
  if (!fqn) {
    return;
  }
  selectedTreeValues.value = [fqn];
  emit("select", fqn);
}

function loadTreeNodeChildren(node: TreeNode, callback: (children: TreeNode[]) => void) {
  const domain = (node as DomainTreeNode).domain;
  void loadChildren(domain).then((children) => {
    callback(children.map(domainToNode));
  });
}

function syncSelectedTreeValue() {
  selectedTreeValues.value = props.selectedFqn ? [props.selectedFqn] : [];
  if (props.selectedFqn) {
    expandAncestors(props.selectedFqn);
  }
}

function expandAncestors(fqn: string) {
  const parts = fqn.split(".");
  const ancestorFqns: string[] = [];
  for (let index = 1; index < parts.length; index += 1) {
    ancestorFqns.push(parts.slice(0, index).join("."));
  }
  if (ancestorFqns.length === 0) {
    return;
  }
  expandedTreeValues.value = Array.from(new Set([...expandedTreeValues.value, ...ancestorFqns]));
}

async function openDomainSearch() {
  domainSearchOpen.value = true;
  await nextTick();
  domainSearchRef.value?.querySelector("input")?.focus();
}

function closeDomainSearch() {
  keyword.value = "";
  domainSearchOpen.value = false;
}

function escapeHtml(value: string) {
  const htmlEscapes: Record<string, string> = {
    "'": "&#39;",
    '"': "&quot;",
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
  };
  return value.replace(/[&<>"']/g, (char) => htmlEscapes[char] ?? char);
}

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function highlightDomainLabel(label: string) {
  const text = keyword.value.trim();
  if (!text || !label) {
    return escapeHtml(label);
  }
  const regexp = new RegExp(`(${escapeRegExp(text)})`, "gi");
  const normalizedText = text.toLowerCase();
  return label
    .split(regexp)
    .map((part) =>
      part.toLowerCase() === normalizedText
        ? `<span class="domain-search-highlight">${escapeHtml(part)}</span>`
        : escapeHtml(part)
    )
    .join("");
}
</script>

<template>
  <Card class="domain-tree-sidebar flex h-full min-h-0 w-full flex-col gap-0 overflow-hidden rounded-none border-0 border-r py-0 shadow-none">
    <div class="border-b px-4 py-3" ref="domainSearchRef">
      <div class="relative" v-if="domainSearchOpen">
        <SearchIcon class="absolute top-2.5 left-2 size-4 text-muted-foreground" />
        <Input class="pl-8" placeholder="搜索域名称或路径" v-model="keyword" />
      </div>
      <div class="flex h-9 items-center justify-between gap-2" v-else>
        <div class="min-w-0">
          <div class="font-medium">域树</div>
          <div class="mt-1 text-xs text-muted-foreground">选择域查看详情</div>
        </div>
        <div class="flex shrink-0 items-center gap-1">
          <Button aria-label="搜索域" size="icon-sm" type="button" variant="ghost" @click="openDomainSearch">
            <SearchIcon class="size-4" />
          </Button>
          <Button aria-label="刷新域树" size="icon-sm" type="button" variant="ghost" :disabled="loading" @click="loadRoot(true)">
            <RefreshCwIcon class="size-4" :class="{ 'animate-spin': loading }" />
          </Button>
        </div>
      </div>
    </div>

    <div class="flex shrink-0 items-center gap-1 border-b px-4 py-2 text-xs text-muted-foreground" v-if="searchLoading">
      <Loader2Icon class="size-3.5 animate-spin" />
      搜索中
    </div>

    <ScrollArea class="domain-tree-scroll min-h-0 min-w-0 flex-1 overflow-x-hidden px-3 py-3 **:data-[orientation=horizontal]:hidden">
      <div class="space-y-3" v-if="loading">
        <div class="flex items-center gap-2" v-for="index in 8" :key="index" :class="index > 1 ? 'pl-5' : ''">
          <Skeleton class="size-4 shrink-0" />
          <Skeleton class="h-4" :class="index % 3 === 0 ? 'w-32' : index % 3 === 1 ? 'w-44' : 'w-24'" />
        </div>
      </div>

      <div class="rounded-md border border-dashed p-4 text-center text-sm text-muted-foreground" v-else-if="treeData.length === 0">
        {{ keyword.trim() ? "未找到匹配域" : "暂无域" }}
      </div>

      <ShadcnTree
        class="min-w-0 max-w-full overflow-x-hidden"
        v-else
        v-model="selectedTreeValues"
        v-model:expanded-value="expandedTreeValues"
        :data="treeData"
        :load-data="loadTreeNodeChildren"
        :multiple="false"
        :reserve-leaf-icon-space="true"
        :show-line="false"
        @on-node-click="handleTreeClick">
        <template #label="{ node }">
          <div class="group/domain-label flex h-6 min-w-0 flex-1 items-center gap-2 truncate py-1 pr-0 text-sm whitespace-nowrap">
            <GlobeIcon class="size-4 shrink-0 text-muted-foreground" />
            <div class="min-w-0 flex-1 truncate">
              <div class="truncate" v-if="keyword.trim()" v-html="highlightDomainLabel(node.label)"></div>
              <div class="truncate" v-else :title="node.label">{{ node.label }}</div>
            </div>
            <DropdownMenu>
              <DropdownMenuTrigger as-child>
                <Button
                  aria-label="域操作"
                  class="size-6 shrink-0 p-0 opacity-0 data-[state=open]:opacity-100 group-hover/domain-label:opacity-100"
                  type="button"
                  variant="ghost"
                  @click.stop="() => void 0">
                  <MoreHorizontalIcon class="size-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem @click.stop="emit('addSubDomain', (node as DomainTreeNode).domain)">
                  <PlusIcon class="mr-2 size-4" />
                  新增子域
                </DropdownMenuItem>
                <DropdownMenuItem @click.stop="emit('edit', (node as DomainTreeNode).domain)">
                  <SquarePenIcon class="mr-2 size-4" />
                  编辑
                </DropdownMenuItem>
                <DropdownMenuItem class="text-destructive" @click.stop="emit('delete', (node as DomainTreeNode).domain)">
                  <Trash2Icon class="mr-2 size-4" />
                  删除
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </template>
        <template #expand>
          <ChevronRightIcon class="size-4" />
        </template>
        <template #collapse>
          <ChevronDownIcon class="size-4" />
        </template>
        <template #leaf-icon>
          <span class="mr-2 inline-flex size-4" />
        </template>
      </ShadcnTree>
    </ScrollArea>
  </Card>
</template>

<style scoped>
.domain-tree-sidebar :deep([data-slot="scroll-area-viewport"]) {
  overflow-x: hidden !important;
}

.domain-tree-sidebar :deep([data-slot="scroll-area-viewport"] > div) {
  display: block !important;
  width: 100% !important;
  min-width: 0 !important;
  max-width: 100% !important;
}

.domain-tree-sidebar :deep(.domain-search-highlight) {
  color: var(--primary);
  background: color-mix(in oklab, var(--primary) 18%, transparent);
  border-radius: 0.25rem;
}
</style>
