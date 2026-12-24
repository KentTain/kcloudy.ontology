<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import {
  ChevronDownIcon,
  ChevronRightIcon,
  GlobeIcon,
  Loader2Icon,
  MoreHorizontalIcon,
  PlusIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  type Domain,
  type DomainSearchQueryFilter,
  metadataClient,
  type SuccessExtra,
  type TagLabel,
} from "@/ontology/api/om";
import { mergeSearchQueryFilters, type SearchAggregations } from "@/ontology/components/om/search";
import DomainTypeBadge from "./DomainTypeBadge.vue";
import { DOMAIN_ROOT_QUERY_FILTER } from "./domain-options";
import {
  domainDisplayName,
  domainFqn,
  domainRoute,
  entityDisplayName,
  splitDomainTags,
  tagDisplayName,
} from "./domain-utils";

type DomainTreeNode = Domain & {
  childrenLoaded: boolean;
  treeChildren: DomainTreeNode[];
};

type DomainTreeRow = {
  depth: number;
  node: DomainTreeNode;
};

const props = defineProps<{
  filterQuery?: Record<string, unknown>;
  searchKeyword: string;
}>();

const emit = defineEmits<{
  addSubDomain: [value: Domain];
  aggregationsChange: [value: SearchAggregations | undefined];
  delete: [value: Domain];
  edit: [value: Domain];
}>();

const rootNodes = ref<DomainTreeNode[]>([]);
const expandedKeys = ref(new Set<string>());
const loadingChildrenKeys = ref(new Set<string>());
const childrenCache = new Map<string, DomainTreeNode[]>();
const currentRootTotal = ref(0);
let localRowsRefreshPending = false;

const columns: ColumnDef<DomainTreeRow>[] = [
  {
    cell: ({ row }) => renderName(row.original),
    header: "名称",
    id: "name",
    size: 250,
  },
  {
    cell: ({ row }) => renderOwners(row.original.node),
    header: "所有者",
    id: "owners",
    size: 120,
  },
  {
    cell: ({ row }) => renderTags(splitDomainTags(row.original.node.tags).glossaryTerms),
    header: "术语",
    id: "glossary",
    size: 160,
  },
  {
    cell: ({ row }) => h(DomainTypeBadge, { type: row.original.node.domainType }),
    header: "域类型",
    id: "domainType",
    size: 120,
  },
  {
    cell: ({ row }) => renderTags(splitDomainTags(row.original.node.tags).classificationTags),
    header: "标签",
    id: "tags",
    size: 140,
  },
  {
    cell: ({ row }) => renderActions(row.original.node),
    header: "操作",
    id: "actions",
    size: 120,
  },
];

const tableRows = computed(() => {
  const rows: DomainTreeRow[] = [];
  for (const node of rootNodes.value) {
    appendRows(rows, node, 0);
  }
  return rows;
});
const hasExpandableRows = computed(() => tableRows.value.some((row) => hasChildren(row.node)));

const domainTreeTable = useDataTable<DomainTreeRow>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: fetchRows,
});

watch(
  [() => props.searchKeyword, () => props.filterQuery],
  () => {
    expandedKeys.value = new Set();
  },
  { deep: true }
);

defineExpose({
  refresh: domainTreeTable.refresh,
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<DomainTreeRow[]>> {
  if (localRowsRefreshPending) {
    localRowsRefreshPending = false;
    return {
      data: tableRows.value,
      page,
      page_size,
      total: currentRootTotal.value,
    };
  }

  try {
    childrenCache.clear();
    const query = props.searchKeyword.trim();
    const response = await metadataClient.api.domain.searchDomains({
      deleted: false,
      page,
      query,
      queryFilter: buildDomainListQueryFilter(props.filterQuery),
      signal,
      size: page_size,
    });
    emit("aggregationsChange", response.aggregations as SearchAggregations | undefined);
    currentRootTotal.value = response.total;
    rootNodes.value = await hydrateExpandedNodes(response.items.map(toTreeNode), signal);
    return {
      data: tableRows.value,
      page,
      page_size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "域树加载失败");
    }
    throw error;
  }
}

function buildDomainListQueryFilter(
  filterQuery?: Record<string, unknown>
): DomainSearchQueryFilter {
  return mergeSearchQueryFilters(DOMAIN_ROOT_QUERY_FILTER, filterQuery) as DomainSearchQueryFilter;
}

async function toggleNode(node: DomainTreeNode) {
  const key = domainKey(node);
  if (!key || (node.childrenCount ?? node.children?.length ?? 0) <= 0) {
    return;
  }

  const nextExpanded = new Set(expandedKeys.value);
  if (nextExpanded.has(key)) {
    nextExpanded.delete(key);
    expandedKeys.value = nextExpanded;
    await refreshVisibleRows();
    return;
  }

  nextExpanded.add(key);
  expandedKeys.value = nextExpanded;
  if (!node.childrenLoaded) {
    await loadChildren(node);
  }
  await refreshVisibleRows();
}

async function refreshVisibleRows() {
  localRowsRefreshPending = true;
  await domainTreeTable.refresh(false, true);
}

async function loadChildren(parent: DomainTreeNode) {
  const key = domainFqn(parent);
  if (!key) {
    return;
  }

  const cachedChildren = childrenCache.get(key);
  if (cachedChildren) {
    rootNodes.value = updateNode(rootNodes.value, key, (node) => ({
      ...node,
      childrenLoaded: true,
      treeChildren: cachedChildren,
    }));
    return;
  }

  loadingChildrenKeys.value = new Set([...loadingChildrenKeys.value, key]);
  try {
    const response = await metadataClient.api.domain.listDomainHierarchy({
      directChildrenOf: key,
      limit: 100,
    });
    const children = response.items.map(toTreeNode);
    childrenCache.set(key, children);
    rootNodes.value = updateNode(rootNodes.value, key, (node) => ({
      ...node,
      childrenLoaded: true,
      treeChildren: children,
    }));
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "子域加载失败");
  } finally {
    const nextLoading = new Set(loadingChildrenKeys.value);
    nextLoading.delete(key);
    loadingChildrenKeys.value = nextLoading;
  }
}

function appendRows(rows: DomainTreeRow[], node: DomainTreeNode, depth: number) {
  rows.push({ depth, node });
  const key = domainKey(node);
  if (!key || !expandedKeys.value.has(key)) {
    return;
  }
  for (const child of node.treeChildren) {
    appendRows(rows, child, depth + 1);
  }
}

function renderName(row: DomainTreeRow) {
  const node = row.node;
  const key = domainKey(node);
  const canExpand = hasChildren(node);
  const loading = key ? loadingChildrenKeys.value.has(key) : false;
  const name = domainDisplayName(node);
  const subtitle = domainFqn(node);
  return h(
    "div",
    {
      class: "flex min-w-0 items-center gap-2",
      style: { paddingLeft: `${row.depth * 18}px` },
    },
    [
      canExpand
        ? h(
            Button,
            {
              "aria-label": `${expandedKeys.value.has(key) ? "收起" : "展开"} ${name}`,
              class: "size-7 p-0",
              disabled: loading,
              onClick: () => toggleNode(node),
              type: "button",
              variant: "ghost",
            },
            () =>
              loading
                ? h(Loader2Icon, { class: "size-4 animate-spin" })
                : expandedKeys.value.has(key)
                  ? h(ChevronDownIcon, { class: "size-4" })
                  : h(ChevronRightIcon, { class: "size-4" })
          )
        : hasExpandableRows.value
          ? h("span", { class: "size-7 shrink-0" })
          : undefined,
      h("div", { class: "flex size-8 shrink-0 items-center justify-center rounded-md bg-muted" }, [
        h(GlobeIcon, { class: "size-4" }),
      ]),
      h("div", { class: "min-w-0" }, [
        h(
          RouterLink,
          {
            class: "truncate font-medium text-foreground group-hover:text-primary hover:underline",
            title: name,
            to: domainRoute(domainFqn(node)),
          },
          () => name
        ),
        subtitle && subtitle !== name
          ? h(
              "div",
              { class: "mt-0.5 truncate text-xs text-muted-foreground", title: subtitle },
              subtitle
            )
          : undefined,
      ]),
    ]
  );
}

function renderOwners(domain: Domain) {
  const owners = domain.owners?.length ? domain.owners : domain.owner ? [domain.owner] : [];
  return renderCompactBadgeList(
    owners.map((owner) => ({
      key: owner.id ?? owner.fullyQualifiedName ?? owner.name ?? entityDisplayName(owner),
      label: entityDisplayName(owner),
      variant: "outline",
    }))
  );
}

function renderTags(tags: TagLabel[] = []) {
  return renderCompactBadgeList(
    tags.map((tag) => ({
      key: tag.tagFQN,
      label: tagDisplayName(tag),
      variant: tag.source === "Glossary" ? "secondary" : "outline",
    }))
  );
}

function renderCompactBadgeList(
  items: Array<{
    key: string;
    label: string;
    variant: "outline" | "secondary";
  }>
) {
  if (!items.length) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  const [firstItem, ...restItems] = items;
  if (!firstItem) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return h(
    "div",
    {
      class: "flex max-w-56 min-w-0 items-center gap-1",
      title: items.map((item) => item.label).join("、"),
    },
    [
      h(
        Badge,
        {
          class: "max-w-40 justify-start truncate rounded-md",
          key: firstItem.key,
          variant: firstItem.variant,
        },
        () => firstItem.label
      ),
      restItems.length > 0
        ? h(
            SmartTooltip,
            {
              class: "shrink-0",
              content: escapeTooltipContent(restItems.map((item) => item.label).join("、")),
              contentClass: "max-w-sm",
            },
            () =>
              h(
                "span",
                { class: "cursor-default text-xs text-muted-foreground" },
                `+${restItems.length}`
              )
          )
        : undefined,
    ]
  );
}

function escapeTooltipContent(text: string) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderActions(domain: Domain) {
  return h("div", { class: "flex items-center gap-1" }, [
    h(Button, { class: "p-0", onClick: () => emit("edit", domain), variant: "link" }, () => "编辑"),
    h(DropdownMenu, null, () => [
      h(DropdownMenuTrigger, { asChild: true }, () =>
        h(
          Button,
          { class: "ml-2 flex size-8 p-0 data-[state=open]:bg-muted", variant: "ghost" },
          () => h(MoreHorizontalIcon, { class: "size-4" })
        )
      ),
      h(DropdownMenuContent, { align: "end" }, () => [
        h(DropdownMenuItem, { onClick: () => emit("addSubDomain", domain) }, () => [
          h(PlusIcon, { class: "mr-2 size-4" }),
          "新增子域",
        ]),
        h(
          DropdownMenuItem,
          { class: "text-destructive", onClick: () => emit("delete", domain) },
          () => [h(Trash2Icon, { class: "mr-2 size-4" }), "删除"]
        ),
      ]),
    ]),
  ]);
}

function toTreeNode(domain: Domain): DomainTreeNode {
  const hydratedChildren = (domain.children ?? [])
    .filter((child): child is Domain => isHydratedDomain(child as Domain))
    .map((child) => toTreeNode(child));

  return {
    ...domain,
    childrenLoaded: hydratedChildren.length > 0,
    treeChildren: hydratedChildren,
  };
}

async function hydrateExpandedNodes(
  nodes: DomainTreeNode[],
  signal: AbortSignal
): Promise<DomainTreeNode[]> {
  const hydratedNodes: DomainTreeNode[] = [];

  for (const node of nodes) {
    const key = domainFqn(node);
    if (!key || !expandedKeys.value.has(key) || !hasChildren(node)) {
      hydratedNodes.push(node);
      continue;
    }

    const cachedChildren = childrenCache.get(key);
    const nextNode = node.childrenLoaded
      ? node
      : cachedChildren
        ? {
            ...node,
            childrenLoaded: true,
            treeChildren: cachedChildren,
          }
        : {
            ...node,
            childrenLoaded: true,
            treeChildren: await fetchChildNodes(key, signal),
          };

    hydratedNodes.push({
      ...nextNode,
      treeChildren: await hydrateExpandedNodes(nextNode.treeChildren, signal),
    });
  }

  return hydratedNodes;
}

async function fetchChildNodes(key: string, signal?: AbortSignal) {
  const cachedChildren = childrenCache.get(key);
  if (cachedChildren) {
    return cachedChildren;
  }

  const response = await metadataClient.api.domain.listDomainHierarchy({
    directChildrenOf: key,
    limit: 100,
    signal,
  });
  const children = response.items.map(toTreeNode);
  childrenCache.set(key, children);
  return children;
}

function domainKey(domain: Domain) {
  return domainFqn(domain) || domain.id || "";
}

function hasChildren(domain: Domain) {
  return (domain.childrenCount ?? domain.children?.length ?? 0) > 0;
}

function isHydratedDomain(domain: Domain) {
  return Boolean(
    domain.domainType ||
      domain.owner ||
      domain.owners?.length ||
      domain.tags?.length ||
      domain.experts?.length ||
      domain.childrenCount !== undefined ||
      domain.children?.length ||
      domain.updatedAt
  );
}

function updateNode(
  nodes: DomainTreeNode[],
  key: string,
  updater: (node: DomainTreeNode) => DomainTreeNode
): DomainTreeNode[] {
  return nodes.map((node) => {
    if (domainKey(node) === key) {
      return updater(node);
    }
    return {
      ...node,
      treeChildren: updateNode(node.treeChildren, key, updater),
    };
  });
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}
</script>

<template>
  <DataTable fixed-layout :data-table="domainTreeTable" />
</template>
