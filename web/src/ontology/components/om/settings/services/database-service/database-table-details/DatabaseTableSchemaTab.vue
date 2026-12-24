<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { ChevronDownIcon, ChevronRightIcon, RefreshCwIcon, SearchIcon } from "lucide-vue-next";
import { h, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, useDataTable } from "@/components";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  metadataClient,
  type SuccessExtra,
  type TableColumn,
  type TableDetailEntity,
} from "@/ontology/api/om";
import { useInlineTagsCell } from "@/ontology/components/om/common/tags-inline-cell";
import DatabaseTableColumnDetailPanel from "./DatabaseTableColumnDetailPanel.vue";
import DatabaseTableColumnEditDialog from "./DatabaseTableColumnEditDialog.vue";
import { type DatabaseTableDetailPermissions, isAbortError } from "./database-table-detail-types";
import {
  columnConstraintLabel,
  columnDescription,
  columnDisplayName,
  columnTypeLabel,
  type FlattenedTableColumn,
  flattenTableColumns,
} from "./database-table-schema-utils";

const props = defineProps<{
  permissions: DatabaseTableDetailPermissions;
  table: TableDetailEntity;
}>();

const emit = defineEmits<{
  countChange: [count: number];
}>();

const searchTerm = ref("");
const debouncedSearchTerm = ref("");
const sortBy = ref<"name" | "ordinalPosition">("name");
const sortOrder = ref<"asc" | "desc">("asc");
const selectedColumn = ref<TableColumn>();
const detailOpen = ref(false);
const editOpen = ref(false);
let debounceTimer: ReturnType<typeof setTimeout> | undefined;

const columns: ColumnDef<FlattenedTableColumn>[] = [
  {
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    id: "name",
    size: 160,
  },
  {
    cell: ({ row }) => {
      const typeLabel = columnTypeLabel(row.original);
      return h(
        "span",
        { class: "block max-w-full truncate text-sm text-muted-foreground", title: typeLabel },
        typeLabel
      );
    },
    header: "数据类型",
    id: "dataType",
    size: 120,
  },
  {
    cell: ({ row }) => renderDescriptionCell(row.original),
    header: "描述",
    id: "description",
    size: 160,
  },
  {
    cell: ({ row }) => renderTagsCell(row.original),
    header: "标签",
    id: "tags",
    size: 200,
  },
  {
    cell: ({ row }) => renderGlossaryTermsCell(row.original),
    header: "术语",
    id: "glossaryTerms",
    size: 200,
  },
  {
    cell: ({ row }) =>
      h(
        "span",
        { class: "text-sm text-muted-foreground" },
        columnConstraintLabel(row.original.constraint)
      ),
    header: "约束类型",
    id: "constraint",
    size: 120,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    enableSorting: false,
    header: "操作",
    id: "actions",
    size: 120,
  },
];

const schemaTable = useDataTable<FlattenedTableColumn>({
  columns,
  initialState: {
    pagination: {
      pageIndex: 0,
      pageSize: 50,
    },
    columnPinning: { start: [], end: ["actions"] },
  },
  remoteFetchFn: fetchRows,
});

watch(searchTerm, (value) => {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
  debounceTimer = setTimeout(() => {
    debouncedSearchTerm.value = value;
  }, 300);
});

watch(
  [
    debouncedSearchTerm,
    sortBy,
    sortOrder,
    () => props.table.id,
    () => props.table.fullyQualifiedName,
  ],
  () => {
    void schemaTable.refresh(true);
  }
);

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<FlattenedTableColumn[]>> {
  const tableId = props.table.id;
  const tableFqn = props.table.fullyQualifiedName || props.table.name;
  if (!tableId && !tableFqn) {
    return { data: [], page, page_size, total: 0 };
  }

  try {
    const offset = (page - 1) * page_size;
    const fields = "tags,customMetrics,extension";
    const params = {
      fields,
      include: "all" as const,
      limit: page_size,
      offset,
      q: debouncedSearchTerm.value.trim() || "*",
      sortBy: sortBy.value,
      sortOrder: sortOrder.value,
      tableFqn,
      tableId,
    };
    const response = debouncedSearchTerm.value.trim()
      ? await metadataClient.api.table.searchColumns({
          ...params,
          signal,
          tableFqn,
          tableId,
        })
      : await metadataClient.api.table.listColumnsPaged({
          fields,
          include: "all",
          limit: page_size,
          offset,
          signal,
          sortBy: sortBy.value,
          sortOrder: sortOrder.value,
          tableFqn,
          tableId,
        });
    const flattened = flattenTableColumns(response.data);
    emit("countChange", response.total);
    return {
      data: flattened,
      page,
      page_size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "列加载失败");
    }
    throw error;
  }
}

function renderNameCell(column: FlattenedTableColumn) {
  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    column.hasChildren
      ? h(
          Button,
          {
            class: "size-7 shrink-0 p-0",
            onClick: () => toggleColumn(column),
            variant: "ghost",
          },
          () => h(column.expanded ? ChevronDownIcon : ChevronRightIcon, { class: "size-4" })
        )
      : h("span", { class: "shrink-0" }),
    h(
      "div",
      {
        class: "min-w-0 flex-1",
        style: { paddingLeft: `${Math.max(column.depth - 1, 0) * 14}px` },
      },
      [
        h(
          Button,
          {
            class:
              "block h-auto max-w-full truncate p-0 text-left font-medium text-foreground group-hover:text-primary",
            title: columnDisplayName(column),
            onClick: () => openColumn(column),
            variant: "link",
          },
          () => columnDisplayName(column)
        ),
      ]
    ),
  ]);
}

function renderDescriptionCell(column: FlattenedTableColumn) {
  const text = columnDescription(column);
  return h(
    "span",
    {
      class: text ? "line-clamp-2 text-sm text-muted-foreground" : "text-sm text-muted-foreground",
      title: text,
    },
    text || "暂无描述"
  );
}

function renderTagsCell(column: FlattenedTableColumn) {
  return tagsCell.cell(column, "tags");
}

function renderGlossaryTermsCell(column: FlattenedTableColumn) {
  return tagsCell.cell(column, "glossary");
}

const tagsCell = useInlineTagsCell({
  canEdit: () => !props.table.deleted && props.permissions.EditAll,
  // 列为 PUT 平铺通道（columnNamePath + entityType=table），非通用 JSON Patch
  refresh: () => schemaTable.refresh(),
  saveTags: (row, _kind, nextTags) => {
    const fqn = row.fullyQualifiedName || row.name;
    if (!fqn) {
      return Promise.reject(new Error("列缺少 fullyQualifiedName，无法保存"));
    }
    return metadataClient.api.table.patchColumn(fqn, { tags: nextTags });
  },
});

function renderActionsCell(column: FlattenedTableColumn) {
  return h("div", { class: "flex items-center gap-3" }, [
    h(
      Button,
      {
        class: "p-0 h-7",
        disabled: !props.permissions.EditAll || props.table.deleted,
        onClick: () => openEdit(column),
        variant: "link",
      },
      () => ["编辑"]
    ),
    h(
      Button,
      {
        class: "p-0 h-7 text-foreground/80",
        onClick: () => openColumn(column),
        variant: "link",
      },
      () => "详情"
    ),
  ]);
}

function toggleColumn(column: FlattenedTableColumn) {
  column.expanded = !column.expanded;
  void schemaTable.refresh();
}

function openColumn(column: FlattenedTableColumn) {
  selectedColumn.value = column;
  detailOpen.value = true;
}

function openEdit(column: FlattenedTableColumn) {
  selectedColumn.value = column;
  editOpen.value = true;
}

defineExpose({
  refresh: schemaTable.refresh,
});
</script>

<template>
  <section class="flex h-full min-h-96 flex-col gap-4 overflow-hidden">
    <div class="flex shrink-0 gap-3 flex-row items-center justify-between">
      <div class="relative w-80">
        <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input class="pl-9" placeholder="搜索列" v-model="searchTerm" />
      </div>
      <div class="flex shrink-0 flex-wrap items-center gap-3">
        <Select v-model="sortBy">
          <SelectTrigger class="w-36">
            <SelectValue placeholder="排序字段" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="ordinalPosition">序号</SelectItem>
            <SelectItem value="name">名称</SelectItem>
          </SelectContent>
        </Select>
        <Select v-model="sortOrder">
          <SelectTrigger class="w-28">
            <SelectValue placeholder="顺序" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="asc">升序</SelectItem>
            <SelectItem value="desc">降序</SelectItem>
          </SelectContent>
        </Select>
        <Button type="button" variant="outline" @click="schemaTable.refresh(true)">
          <RefreshCwIcon class="size-4" />
          刷新
        </Button>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden -mb-4">
      <DataTable class="min-h-0 flex-1" fixed-layout :data-table="schemaTable" />
    </div>

    <DatabaseTableColumnDetailPanel v-model:open="detailOpen" :column="selectedColumn" />

    <DatabaseTableColumnEditDialog v-model:open="editOpen" :column="selectedColumn" @saved="schemaTable.refresh()" />
  </section>
</template>
