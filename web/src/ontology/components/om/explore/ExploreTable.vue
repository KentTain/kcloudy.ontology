<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { h } from "vue";
import { toast } from "vue-sonner";
import { DataTable, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { metadataClient, type SuccessExtra } from "@/ontology/api/om";
import { metadataAssetLabels } from "@/ontology/api/om/models/metadata-asset";
import type { ExploreTreeNode, MetadataAsset } from "@/ontology/api/om/schemas";

const props = defineProps<{
  searchKeyword: string;
  selectedNode?: ExploreTreeNode;
  showDeleted: boolean;
  sortField: string;
  sortOrder: "asc" | "desc";
}>();

const emit = defineEmits<{
  detail: [asset: MetadataAsset];
  edit: [asset: MetadataAsset];
}>();

const columns: ColumnDef<MetadataAsset>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 200,
  },
  {
    cell: ({ row }) => renderTypeCell(row.original),
    header: "类型",
    id: "type",
    size: 80,
  },
  {
    cell: ({ row }) => renderServiceCell(row.original),
    header: "服务 / 层级",
    id: "service",
    size: 120,
  },
  {
    cell: ({ row }) => renderActions(row.original),
    header: "操作",
    id: "actions",
    size: 100,
  },
];

const assetAlonTable = useDataTable<MetadataAsset>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  enabled: () => false,
  remoteFetchFn: fetchRows,
});

async function fetchRows({
  page,
  page_size,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<MetadataAsset[]>> {
  try {
    const response = await metadataClient.api.explore.listAssets({
      deleted: props.showDeleted,
      node: props.selectedNode,
      page,
      query: props.searchKeyword.trim(),
      size: page_size,
      sortField: props.sortField,
      sortOrder: props.sortOrder,
    });

    return {
      data: response.items,
      page: response.page,
      page_size: response.size,
      total: response.total,
    };
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据列表加载失败");
    throw error;
  }
}

function displayName(asset: MetadataAsset) {
  return asset.displayName || asset.name || asset.fullyQualifiedName || "-";
}

function typeLabel(asset: MetadataAsset) {
  const type = String(asset.entityType ?? asset.type ?? "");
  return type in metadataAssetLabels
    ? metadataAssetLabels[type as keyof typeof metadataAssetLabels]
    : type || "-";
}

function renderTypeCell(asset: MetadataAsset) {
  return h(Badge, { class: "h-6 px-2 leading-5 rounded-lg", variant: "secondary" }, () =>
    typeLabel(asset)
  );
}

function renderNameCell(asset: MetadataAsset) {
  return h("div", { class: "min-w-0" }, [
    h(
      "button",
      {
        class: "block max-w-full truncate text-left font-medium text-primary hover:underline",
        onClick: () => emit("detail", asset),
        type: "button",
      },
      displayName(asset)
    ),
    h(
      "div",
      { class: "mt-0.5 truncate text-xs text-muted-foreground" },
      asset.fullyQualifiedName || asset.name
    ),
  ]);
}

function renderServiceCell(asset: MetadataAsset) {
  return h("div", { class: "min-w-0" }, [
    h(
      "div",
      { class: "truncate" },
      asset.service?.displayName || asset.service?.name || asset.serviceType || "-"
    ),
    h(
      "div",
      { class: "truncate text-xs text-muted-foreground" },
      asset.databaseSchema?.displayName ||
        asset.databaseSchema?.name ||
        asset.database?.displayName ||
        asset.database?.name ||
        ""
    ),
  ]);
}

function renderActions(asset: MetadataAsset) {
  return h("div", { class: "flex justify-start gap-2" }, [
    h(
      Button,
      {
        "aria-label": "编辑显示名称",
        class: "px-2",
        onClick: () => emit("edit", asset),
        size: "sm",
        type: "button",
        variant: "default",
      },
      () => "编辑"
    ),
    h(
      Button,
      {
        "aria-label": "查看详情",
        class: "px-2",
        onClick: () => emit("detail", asset),
        size: "sm",
        type: "button",
        variant: "outline",
      },
      () => "详情"
    ),
  ]);
}

defineExpose({
  refresh: assetAlonTable.refresh,
});
</script>

<template>
  <DataTable fixed-layout :data-table="assetAlonTable" />
</template>
