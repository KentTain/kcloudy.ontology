<script setup lang="ts">
/**
 * 列定义 tab（table 专属，C2 4.1）：列列表自 TableDetailPage 迁移，
 * 数据为实体 payload 内嵌 columns（OM 行为：columns 不建独立实体）。
 * C8 6.2：批量编辑入口（描述/tags 统一编辑），成功后向上 emit refreshed。
 */
import type { ColumnDef } from "@tanstack/vue-table";
import { h, ref } from "vue";

import { Badge, Button, DataTable, useDataTable } from "@/components";
import EntityColumnBulkEditDialog from "@/ontology/components/detail/EntityColumnBulkEditDialog.vue";

export interface EntityColumn {
  name: string;
  dataType?: string;
  constraint?: string;
  description?: string;
  [key: string]: unknown;
}

const props = defineProps<{
  columns: EntityColumn[];
  collection?: string;
  tableId?: string;
}>();

const emit = defineEmits<{ refreshed: [] }>();

const bulkEditOpen = ref(false);

const columnTableColumns: ColumnDef<EntityColumn>[] = [
  {
    accessorKey: "name",
    header: "列名",
    size: 180,
    cell: ({ row }) => h("span", { class: "font-medium" }, row.original.name),
  },
  {
    accessorKey: "dataType",
    header: "类型",
    size: 140,
    cell: ({ row }) => row.original.dataType || "-",
  },
  {
    accessorKey: "constraint",
    header: "约束",
    size: 140,
    cell: ({ row }) =>
      row.original.constraint
        ? h(
            Badge,
            { variant: "secondary", class: "h-6 px-2 leading-5 rounded-lg" },
            () => row.original.constraint
          )
        : "-",
  },
  {
    accessorKey: "description",
    header: "描述",
    size: 280,
    cell: ({ row }) => row.original.description || "-",
  },
];

const columnDataTable = useDataTable<EntityColumn>({
  columns: columnTableColumns,
  remoteFetchFn: async ({ page, page_size }) => {
    const start = (page - 1) * page_size;
    return {
      data: props.columns.slice(start, start + page_size),
      total: props.columns.length,
    };
  },
});
</script>

<template>
  <div
    class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm"
    data-testid="columns-tab"
  >
    <div
      v-if="collection && tableId"
      class="flex shrink-0 items-center justify-end border-b px-5 py-3"
    >
      <Button size="sm" variant="outline" data-testid="columns-bulk-edit" @click="bulkEditOpen = true">
        批量编辑
      </Button>
    </div>
    <div class="flex min-h-0 flex-1 flex-col px-5 pt-4">
      <DataTable :data-table="columnDataTable" :fixed-layout="true" />
    </div>

    <EntityColumnBulkEditDialog
      v-if="collection && tableId"
      :open="bulkEditOpen"
      :collection="collection"
      :table-id="tableId"
      :columns="columns"
      @update:open="(value) => (bulkEditOpen = value)"
      @refreshed="emit('refreshed')"
    />
  </div>
</template>
