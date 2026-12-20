<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { watchDebounced } from "@vueuse/core";
import { Columns3Icon, Table2Icon } from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  type EdgeDetails,
  type LineageConfig,
  type LineageData,
  type LineageDirection,
  type LineageEdgeEndpoint,
  type LineageEntityReference,
  type LineageNodeData,
  type LineagePagingInfo,
  type MetadataAsset,
  metadataClient,
  type SearchQueryFilter,
  type SuccessExtra,
  type TagLabel,
} from "@/ontology/api/om";
import { getEntityPath } from "@/ontology/components/om/my-data/my-data-utils";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

type ImpactLevel = "table" | "column";

interface ImpactRow extends Partial<MetadataAsset> {
  docId?: string;
  fromColumn?: string;
  fromEntity?: LineageEntityReference;
  nodeDepth?: number;
  toColumn?: string;
  toEntity?: LineageEntityReference;
}

type LineageNodeRecord = Record<
  string,
  LineageNodeData | { entity?: LineageNodeData; nodeDepth?: number }
>;

const props = withDefaults(
  defineProps<{
    entityType?: string;
    fqn?: string;
    searchValue?: string;
  }>(),
  {
    entityType: undefined,
    fqn: undefined,
    searchValue: "",
  }
);

const store = useMetadataLineageStore();
const direction = ref<LineageDirection>("downstream");
const impactLevel = ref<ImpactLevel>("table");
const debouncedSearchValue = ref(props.searchValue);
const nodeDepth = ref(store.config.downstreamDepth);
const pagingInfo = ref<LineagePagingInfo>();
const upstreamColumnRows = ref<ImpactRow[]>([]);
const downstreamColumnRows = ref<ImpactRow[]>([]);
const paginationInfoKey = ref("");

const activeEntityType = computed(() => props.entityType || store.entityType);
const activeFqn = computed(() => props.fqn || store.entityFqn);

const queryFilter = computed(() => {
  const value = debouncedSearchValue.value.trim();
  if (!value || impactLevel.value !== "table") {
    return undefined;
  }

  const filter: SearchQueryFilter = {
    query: {
      bool: {
        must: [
          {
            bool: {
              should: [
                {
                  wildcard: {
                    "name.keyword": {
                      value: `*${value}*`,
                    },
                  },
                },
                {
                  wildcard: {
                    "displayName.keyword": {
                      value: `*${value}*`,
                    },
                  },
                },
              ],
            },
          },
        ],
      },
    },
  };

  return JSON.stringify(filter);
});

const columnFilter = computed(() => {
  const value = debouncedSearchValue.value.trim();
  if (!value || impactLevel.value !== "column") {
    return undefined;
  }

  return `columnName:${value}`;
});

computed(() => {
  const info =
    direction.value === "downstream"
      ? pagingInfo.value?.downstreamDepthInfo
      : pagingInfo.value?.upstreamDepthInfo;
  const values = (info ?? []).map((item) => item.depth).filter((depth) => depth >= 0);

  if (values.length) {
    return [...new Set(values)];
  }

  const maxDepth =
    direction.value === "downstream" ? store.config.downstreamDepth : store.config.upstreamDepth;

  return Array.from({ length: Math.max(maxDepth, 0) + 1 }, (_, index) => index);
});

const upstreamCount = computed(() => {
  if (impactLevel.value === "column") {
    return upstreamColumnRows.value.length;
  }

  return countDepthEntities(pagingInfo.value?.upstreamDepthInfo, nodeDepth.value);
});

const downstreamCount = computed(() => {
  if (impactLevel.value === "column") {
    return downstreamColumnRows.value.length;
  }

  return countDepthEntities(pagingInfo.value?.downstreamDepthInfo, nodeDepth.value);
});

const tableColumns: ColumnDef<ImpactRow>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderEntityCell(row.original),
    header: "名称",
    size: 160,
  },
  {
    accessorKey: "nodeDepth",
    cell: ({ row }) => String(Math.abs(Number(row.original.nodeDepth ?? 0))),
    header: "节点深度",
    size: 96,
  },
  {
    accessorKey: "description",
    cell: ({ row }) =>
      h(
        "span",
        { class: "truncate text-sm text-muted-foreground" },
        row.original.description || "-"
      ),
    header: "描述",
    size: 160,
  },
  {
    accessorKey: "domains",
    cell: ({ row }) => renderReferences(row.original.domains),
    header: "域",
    size: 140,
  },
  {
    accessorKey: "owners",
    cell: ({ row }) =>
      renderReferences(
        row.original.owners?.length
          ? row.original.owners
          : row.original.owner
            ? [row.original.owner]
            : []
      ),
    header: "负责人",
    size: 140,
  },
  {
    accessorKey: "tier",
    cell: ({ row }) => {
      const tier = row.original.tier;
      return tier
        ? h(Badge, { class: "max-w-full truncate rounded-md", variant: "outline" }, () =>
            tagDisplayName(tier)
          )
        : "-";
    },
    header: "等级",
    size: 120,
  },
  {
    accessorKey: "tags",
    cell: ({ row }) =>
      renderTags((row.original.tags ?? []).filter((tag) => tag.source !== "Glossary")),
    header: "标签",
    size: 140,
  },
  {
    cell: ({ row }) =>
      renderTags((row.original.tags ?? []).filter((tag) => tag.source === "Glossary")),
    header: "术语",
    id: "glossaryTerms",
    size: 140,
  },
];

const columnColumns: ColumnDef<ImpactRow>[] = [
  {
    accessorKey: "fromEntity",
    cell: ({ row }) => renderReferenceCell(row.original.fromEntity),
    header: "源",
    size: 160,
  },
  {
    accessorKey: "fromColumn",
    cell: ({ row }) => lastFqnPart(row.original.fromColumn),
    header: "源列",
    size: 160,
  },
  {
    accessorKey: "toEntity",
    cell: ({ row }) => renderReferenceCell(row.original.toEntity),
    header: "受影响的",
    size: 160,
  },
  {
    accessorKey: "toColumn",
    cell: ({ row }) => lastFqnPart(row.original.toColumn),
    header: "受影响的列",
    size: 160,
  },
  {
    accessorKey: "nodeDepth",
    cell: ({ row }) => String(Math.abs(Number(row.original.nodeDepth ?? 0))),
    header: "节点深度",
    size: 96,
  },
  {
    accessorKey: "owners",
    cell: ({ row }) =>
      renderReferences(
        row.original.owners?.length
          ? row.original.owners
          : row.original.owner
            ? [row.original.owner]
            : []
      ),
    header: "所有者",
    size: 140,
  },
];

const tableImpactTable = useDataTable<ImpactRow>({
  columns: tableColumns,
  enabled: () => false,
  initialState: {
    pagination: {
      pageIndex: 0,
      pageSize: 25,
    },
  },
  remoteFetchFn: ({ page, page_size }) => fetchRows("table", page, page_size),
});

const columnImpactTable = useDataTable<ImpactRow>({
  columns: columnColumns,
  enabled: () => false,
  initialState: {
    pagination: {
      pageIndex: 0,
      pageSize: 25,
    },
  },
  remoteFetchFn: ({ page, page_size }) => fetchRows("column", page, page_size),
});

const activeImpactTable = computed(() =>
  impactLevel.value === "column" ? columnImpactTable : tableImpactTable
);

watch(
  () => direction.value,
  (value) => {
    nodeDepth.value =
      value === "downstream" ? store.config.downstreamDepth : store.config.upstreamDepth;
  }
);

watchDebounced(
  () => props.searchValue,
  (value) => {
    debouncedSearchValue.value = value;
  },
  { debounce: 300 }
);

watch(
  [
    activeEntityType,
    activeFqn,
    direction,
    impactLevel,
    debouncedSearchValue,
    nodeDepth,
    () => store.config.upstreamDepth,
    () => store.config.downstreamDepth,
    () => store.config.nodesPerLayer,
  ],
  () => {
    void activeImpactTable.value.refresh(true);
  },
  { immediate: true }
);

async function fetchRows(
  level: ImpactLevel,
  page: number,
  pageSize: number
): Promise<SuccessExtra<ImpactRow[]>> {
  if (!activeEntityType.value || !activeFqn.value) {
    return emptyResult(page, pageSize);
  }

  try {
    if (level === "column") {
      return await fetchColumnRows(page, pageSize);
    }

    return await fetchTableRows(page, pageSize);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "影响分析加载失败");
    return emptyResult(page, pageSize);
  }
}

async function fetchTableRows(page: number, pageSize: number): Promise<SuccessExtra<ImpactRow[]>> {
  const key = JSON.stringify({
    direction: direction.value,
    downstreamDepth: store.config.downstreamDepth,
    entityType: activeEntityType.value,
    fqn: activeFqn.value,
    nodeDepth: nodeDepth.value,
    queryFilter: queryFilter.value,
    upstreamDepth: store.config.upstreamDepth,
  });
  const includePaginationInfo = paginationInfoKey.value !== key;
  const response = await metadataClient.api.lineage.getLineageByEntityCount({
    direction: direction.value,
    downstreamDepth: store.config.downstreamDepth,
    entityType: activeEntityType.value,
    fqn: activeFqn.value,
    from: (page - 1) * pageSize,
    includePaginationInfo,
    maxDepth: nodeDepth.value,
    nodeDepth: nodeDepth.value,
    queryFilter: queryFilter.value,
    size: pageSize,
    upstreamDepth: store.config.upstreamDepth,
  });

  if (includePaginationInfo) {
    pagingInfo.value = response.paginationInfo;
    paginationInfoKey.value = response.paginationInfo ? key : "";
  }

  const nodes = nodeRecord(response.nodes);
  delete nodes[activeFqn.value];
  const rows = Object.values(nodes)
    .map((item) => normalizeNodeRecord(item))
    .sort((left, right) => Math.abs(left.nodeDepth ?? 0) - Math.abs(right.nodeDepth ?? 0));

  return {
    data: rows,
    page,
    page_size: pageSize,
    total: currentDirectionCount() || rows.length,
  };
}

async function fetchColumnRows(page: number, pageSize: number): Promise<SuccessExtra<ImpactRow[]>> {
  const config: LineageConfig = {
    ...store.config,
    downstreamDepth: direction.value === "downstream" ? nodeDepth.value : 0,
    upstreamDepth: direction.value === "upstream" ? nodeDepth.value : 0,
  };
  const response = await metadataClient.api.lineage.getLineage({
    columnFilter: columnFilter.value,
    config,
    direction: direction.value,
    entityType: activeEntityType.value,
    fqn: activeFqn.value,
    queryFilter: queryFilter.value,
  });
  const nodes = nodeRecord(response.nodes);
  const upstreamRows = prepareColumnRows(edgeList(response.upstreamEdges), nodes, "upstream");
  const downstreamRows = prepareColumnRows(edgeList(response.downstreamEdges), nodes, "downstream");
  upstreamColumnRows.value = upstreamRows;
  downstreamColumnRows.value = downstreamRows;

  const allRows = direction.value === "upstream" ? upstreamRows : downstreamRows;
  const start = (page - 1) * pageSize;

  return {
    data: allRows.slice(start, start + pageSize),
    page,
    page_size: pageSize,
    total: allRows.length,
  };
}

async function exportCsv() {
  if (!activeEntityType.value || !activeFqn.value) {
    toast.warning("当前没有可导出的影响分析数据");
    return;
  }

  try {
    await metadataClient.api.lineage.exportByEntityCountAsync({
      direction: direction.value,
      entityType: activeEntityType.value,
      fqn: activeFqn.value,
      maxDepth: nodeDepth.value,
      nodeDepth: nodeDepth.value,
      queryFilter: queryFilter.value,
    });
    toast.success("影响分析 CSV 导出任务已提交");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "影响分析导出失败");
  }
}

function refresh() {
  void activeImpactTable.value.refresh();
}

function setDirection(value: LineageDirection) {
  if (direction.value === value) {
    return;
  }

  direction.value = value;
}

function setImpactLevel(value: ImpactLevel) {
  if (impactLevel.value === value) {
    return;
  }

  impactLevel.value = value;
}

function currentDirectionCount() {
  return direction.value === "upstream" ? upstreamCount.value : downstreamCount.value;
}

function countDepthEntities(
  records: Array<{ depth: number; entityCount: number }> | undefined,
  depth: number
) {
  return (records ?? []).reduce((total, record) => {
    if (record.depth === 0 || record.depth > depth) {
      return total;
    }

    return total + record.entityCount;
  }, 0);
}

function nodeRecord(nodes: LineageData["nodes"] | undefined): LineageNodeRecord {
  if (Array.isArray(nodes)) {
    return Object.fromEntries(
      nodes.map((node) => [
        node.fullyQualifiedName ?? node.id ?? node.name,
        { entity: node, nodeDepth: node.nodeDepth },
      ])
    );
  }

  return (nodes ?? {}) as LineageNodeRecord;
}

function normalizeNodeRecord(
  item: LineageNodeData | { entity?: LineageNodeData; nodeDepth?: number }
): ImpactRow {
  if ("entity" in item && item.entity) {
    return {
      ...item.entity,
      nodeDepth: item.nodeDepth ?? item.entity.nodeDepth,
    };
  }

  return item as ImpactRow;
}

function edgeList(edges: LineageData["downstreamEdges"] | undefined) {
  return Array.isArray(edges) ? edges : Object.values(edges ?? {});
}

function prepareColumnRows(
  edges: EdgeDetails[],
  nodes: LineageNodeRecord,
  rowDirection: LineageDirection
) {
  const entityKey = rowDirection === "upstream" ? "fromEntity" : "toEntity";
  const rows: ImpactRow[] = [];

  edges.forEach((edge) => {
    if (!edge.columns?.length) {
      return;
    }

    const targetFqn = endpointFqn(edge[entityKey]);
    const targetRecord = targetFqn ? nodes[targetFqn] : undefined;
    const targetNode = targetRecord ? normalizeNodeRecord(targetRecord) : undefined;
    if (!targetNode) {
      return;
    }
    const columnTagMap = buildColumnTagMap(targetNode);

    edge.columns.forEach((column) => {
      (column.fromColumns ?? []).forEach((fromColumn) => {
        const columnFqn = rowDirection === "downstream" ? column.toColumn : fromColumn;

        rows.push({
          description: targetNode.description,
          docId: `${fromColumn}->${column.toColumn}`,
          domains: targetNode.domains,
          fromColumn,
          fromEntity: endpointReference(edge.fromEntity, nodes),
          nodeDepth: targetNode.nodeDepth,
          owner: targetNode.owner,
          owners: targetNode.owners,
          tags: columnFqn ? (columnTagMap.get(columnFqn) ?? []) : [],
          tier: targetNode.tier,
          toColumn: column.toColumn,
          toEntity: endpointReference(edge.toEntity, nodes),
        });
      });
    });
  });

  return rows;
}

function buildColumnTagMap(entity: ImpactRow) {
  const map = new Map<string, TagLabel[]>();
  const visit = (items: unknown) => {
    if (!Array.isArray(items)) {
      return;
    }
    items.forEach((item) => {
      if (!item || typeof item !== "object") {
        return;
      }
      const column = item as {
        children?: unknown[];
        fullyQualifiedName?: string;
        tags?: TagLabel[];
      };
      if (column.fullyQualifiedName && column.tags) {
        map.set(column.fullyQualifiedName, column.tags);
      }
      visit(column.children);
    });
  };

  visit(entity.columns);
  visit((entity as { fields?: unknown[] }).fields);

  return map;
}

function endpointFqn(endpoint: LineageEdgeEndpoint | undefined) {
  return typeof endpoint === "string" ? endpoint : endpoint?.fullyQualifiedName;
}

function endpointReference(
  endpoint: LineageEdgeEndpoint | undefined,
  nodes: LineageNodeRecord
): LineageEntityReference | undefined {
  const fqn = endpointFqn(endpoint);
  const record = fqn ? nodes[fqn] : undefined;
  const node = record ? normalizeNodeRecord(record) : undefined;

  return {
    displayName:
      node?.displayName ||
      node?.name ||
      (typeof endpoint === "string" ? endpoint.split(".").at(-1) : endpoint?.id),
    fullyQualifiedName: fqn,
    id: typeof endpoint === "string" ? undefined : endpoint?.id,
    name: node?.name || fqn?.split(".").at(-1),
    type:
      String(node?.entityType ?? node?.type ?? "") ||
      (typeof endpoint === "string" ? undefined : endpoint?.type),
  };
}

function renderEntityCell(row: ImpactRow) {
  const label = entityDisplayName(row);
  const path = getEntityPath({
    entityType: String(row.entityType ?? row.type ?? ""),
    fullyQualifiedName: row.fullyQualifiedName,
  });

  return h("div", { class: "min-w-0" }, [
    path
      ? h(
          RouterLink,
          {
            class: "block truncate font-medium text-primary hover:underline",
            to: path,
          },
          () => label
        )
      : h("span", { class: "block truncate font-medium" }, label),
    h(
      "div",
      { class: "mt-0.5 truncate text-xs text-muted-foreground" },
      row.fullyQualifiedName || row.name || "-"
    ),
  ]);
}

function renderReferenceCell(reference?: LineageEntityReference) {
  if (!reference) {
    return "-";
  }

  const path = getEntityPath({
    entityType: reference.type,
    fullyQualifiedName: reference.fullyQualifiedName,
  });
  const label = entityReferenceDisplayName(reference);

  return path
    ? h(RouterLink, { class: "font-medium text-primary hover:underline", to: path }, () => label)
    : label;
}

function renderReferences(references: LineageEntityReference[] | undefined) {
  if (!references?.length) {
    return "-";
  }

  return h(
    "div",
    { class: "flex max-w-full flex-wrap gap-1" },
    references
      .slice(0, 3)
      .map((reference) =>
        h(Badge, { class: "max-w-[140px] truncate rounded-md", variant: "outline" }, () =>
          entityReferenceDisplayName(reference)
        )
      )
  );
}

function renderTags(tags: TagLabel[]) {
  if (!tags.length) {
    return "-";
  }

  return h(
    "div",
    { class: "flex max-w-full flex-wrap gap-1" },
    tags
      .slice(0, 3)
      .map((tag) =>
        h(Badge, { class: "max-w-[150px] truncate rounded-md", variant: "secondary" }, () =>
          tagDisplayName(tag)
        )
      )
  );
}

function entityDisplayName(entity: Partial<MetadataAsset>) {
  return entity.displayName || entity.name || entity.fullyQualifiedName?.split(".").at(-1) || "-";
}

function entityReferenceDisplayName(reference: LineageEntityReference) {
  return (
    reference.displayName ||
    reference.name ||
    reference.fullyQualifiedName?.split(".").at(-1) ||
    reference.id ||
    "-"
  );
}

function tagDisplayName(tag: TagLabel) {
  return tag.displayName || tag.name || tag.tagFQN;
}

function lastFqnPart(value: string | undefined) {
  return value?.split(".").at(-1) || "-";
}

function emptyResult(page: number, pageSize: number): SuccessExtra<ImpactRow[]> {
  return {
    data: [],
    page,
    page_size: pageSize,
    total: 0,
  };
}

defineExpose({
  exportCsv,
  refresh,
});
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-3 rounded-lg border">
    <div class="flex shrink-0 flex-col px-4 pt-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="flex min-w-0 flex-1 flex-wrap items-center gap-2">
        <div class="flex rounded-md border bg-background p-1 gap-1.5">
          <Button
            class="h-6.5 rounded-sm"
            size="sm"
            type="button"
            variant="ghost"
            :class="direction === 'upstream' ? 'bg-accent text-accent-foreground' : ''"
            @click="setDirection('upstream')">
            上游
            <Badge class="rounded-md" variant="secondary">{{ upstreamCount }}</Badge>
          </Button>
          <Button
            class="h-6.5 rounded-sm"
            size="sm"
            type="button"
            variant="ghost"
            :class="direction === 'downstream' ? 'bg-accent text-accent-foreground' : ''"
            @click="setDirection('downstream')">
            下游
            <Badge class="rounded-md" variant="secondary">{{ downstreamCount }}</Badge>
          </Button>
        </div>

        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button type="button" variant="outline">
              <component class="size-4" :is="impactLevel === 'table' ? Table2Icon : Columns3Icon" />
              影响范围：{{ impactLevel === "table" ? "资产级" : "列级" }}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            <DropdownMenuItem @click="setImpactLevel('table')">
              <Table2Icon class="mr-2 size-4" />
              资产级
            </DropdownMenuItem>
            <DropdownMenuItem @click="setImpactLevel('column')">
              <Columns3Icon class="mr-2 size-4" />
              列级
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
    <div class="px-4">
      <DataTable class="min-h-0 flex-1" fixed-layout :key="impactLevel" :data-table="activeImpactTable" />
    </div>
  </div>
</template>
