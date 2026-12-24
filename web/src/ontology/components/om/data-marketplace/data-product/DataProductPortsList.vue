<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { MoreHorizontalIcon, Trash2Icon } from "lucide-vue-next";
import { h, ref, watch } from "vue";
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
import { type DataProductPort, metadataClient, type SuccessExtra } from "@/ontology/api/om";
import AssetIcon from "@/ontology/components/om/asset-manager/AssetIcon.vue";
import type { AssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-types";
import {
  assetToEntityReference,
  getAssetDetailRoute,
  getAssetDisplayName,
  getAssetTypeLabel,
  normalizeAssetRecord,
} from "@/ontology/components/om/asset-manager/asset-manager-utils";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { referenceDisplayName } from "./data-product-detail-types";

const props = defineProps<{
  canEdit: boolean;
  dataProductFqn: string;
  portType: "input" | "output";
  refreshKey?: number;
}>();

const emit = defineEmits<{
  loaded: [total: number];
  removed: [];
}>();

const messageBox = useMessageBox();
const loadingPortId = ref<string>();

const columns: ColumnDef<DataProductPort>[] = [
  {
    cell: ({ row }) => renderPortCell(row.original),
    header: "端口",
    id: "name",
    size: 280,
  },
  {
    cell: ({ row }) => renderTypeCell(row.original),
    header: "类型",
    id: "type",
    size: 140,
  },
  {
    cell: ({ row }) => renderReferencesCell(row.original.owners),
    header: "所有者",
    id: "owners",
    size: 160,
  },
  {
    cell: ({ row }) => renderReferencesCell(row.original.domains),
    header: "域",
    id: "domains",
    size: 160,
  },
  {
    cell: ({ row }) => renderTagsCell(row.original),
    header: "标签",
    id: "tags",
    size: 200,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 88,
  },
];

const table = useDataTable<DataProductPort>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: fetchRows,
});

watch(
  () => [props.dataProductFqn, props.portType, props.refreshKey] as const,
  () => {
    void table.refresh(true);
  },
  { immediate: true }
);

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<DataProductPort[]>> {
  const offset = (page - 1) * page_size;
  const response =
    props.portType === "input"
      ? await metadataClient.api.dataProduct.getDataProductInputPorts(props.dataProductFqn, {
          fields: "owners,tags,domains,extension",
          limit: page_size,
          offset,
          signal,
        })
      : await metadataClient.api.dataProduct.getDataProductOutputPorts(props.dataProductFqn, {
          fields: "owners,tags,domains,extension",
          limit: page_size,
          offset,
          signal,
        });

  const total = response.paging?.total ?? response.data.length;
  emit("loaded", total);
  return {
    data: response.data,
    page,
    page_size,
    total,
  };
}

function renderPortCell(port: DataProductPort) {
  const asset = portAsAssetRecord(port);
  const route = getAssetDetailRoute(asset);
  const label = getAssetDisplayName(asset);
  const title = route
    ? h(
        RouterLink,
        {
          class: "block truncate font-medium group-hover:text-primary hover:underline",
          to: route,
        },
        () => label
      )
    : h("span", { class: "block truncate font-medium" }, label);

  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    h(AssetIcon, { asset }),
    h("div", { class: "min-w-0 flex-1" }, [
      title,
      h(
        "div",
        {
          class: "truncate text-xs text-muted-foreground",
          title: port.fullyQualifiedName || port.name,
        },
        port.fullyQualifiedName || port.name || "-"
      ),
    ]),
  ]);
}

function renderTypeCell(port: DataProductPort) {
  const asset = portAsAssetRecord(port);
  return h(Badge, { class: "rounded-lg", variant: "outline" }, () => getAssetTypeLabel(asset));
}

function renderReferencesCell(references?: DataProductPort["owners"]) {
  const labels = (references ?? []).map(referenceDisplayName);
  return labels.length
    ? h(
        "div",
        {
          class: "truncate text-sm",
          title: labels.join("、"),
        },
        labels.join("、")
      )
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

function renderTagsCell(port: DataProductPort) {
  const tags = port.tags ?? [];
  if (!tags.length) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }
  return h(
    "div",
    { class: "flex min-w-0 gap-1 overflow-hidden" },
    tags.slice(0, 2).map((tag) =>
      h(
        Badge,
        {
          class: "max-w-28 truncate rounded-lg",
          key: tag.tagFQN,
          variant: tag.source === "Glossary" ? "secondary" : "outline",
        },
        () => tag.displayName || tag.name || tag.tagFQN
      )
    )
  );
}

function renderActionsCell(port: DataProductPort) {
  const id = port.id || port.fullyQualifiedName || port.name || "";
  return h(DropdownMenu, null, () => [
    h(DropdownMenuTrigger, { asChild: true }, () =>
      h(
        Button,
        {
          "aria-label": `更多端口操作 ${getAssetDisplayName(portAsAssetRecord(port))}`,
          class: "size-8 p-0",
          disabled: !props.canEdit || Boolean(loadingPortId.value),
          type: "button",
          variant: "ghost",
        },
        () =>
          loadingPortId.value === id
            ? h("span", {
                class:
                  "size-4 animate-spin rounded-full border-2 border-current border-t-transparent",
              })
            : h(MoreHorizontalIcon, { class: "size-4" })
      )
    ),
    h(DropdownMenuContent, { align: "end" }, () => [
      h(
        DropdownMenuItem,
        {
          disabled: !props.canEdit || !id,
          onClick: () => confirmRemove(port),
          variant: "destructive",
        },
        () => [h(Trash2Icon, { class: "size-4" }), "移除端口"]
      ),
    ]),
  ]);
}

function confirmRemove(port: DataProductPort) {
  const name = getAssetDisplayName(portAsAssetRecord(port));
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void removePort(port).finally(done);
    },
    confirmText: "移除",
    content: `确定从数据产品中移除端口「${name}」吗？不会删除资产本身。`,
    title: "移除端口",
    type: "warning",
  });
}

async function removePort(port: DataProductPort) {
  const id = port.id || port.fullyQualifiedName || port.name;
  if (!id || !props.dataProductFqn) {
    toast.error("端口缺少有效标识，无法移除");
    return;
  }

  loadingPortId.value = id;
  try {
    const payload = {
      assets: [assetToEntityReference(portAsAssetRecord(port))],
    };
    if (props.portType === "input") {
      await metadataClient.api.dataProduct.removeInputPortsFromDataProduct(
        props.dataProductFqn,
        payload
      );
    } else {
      await metadataClient.api.dataProduct.removeOutputPortsFromDataProduct(
        props.dataProductFqn,
        payload
      );
    }
    toast.success("端口已移除");
    await table.refresh();
    emit("removed");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "移除端口失败");
  } finally {
    loadingPortId.value = undefined;
  }
}

function portAsAssetRecord(port: DataProductPort): AssetRecord {
  const entityType = port.entityType || port.type || "table";
  const name = port.name || port.displayName || port.fullyQualifiedName || port.id || "";
  return normalizeAssetRecord({
    ...port,
    entityType,
    fullyQualifiedName: port.fullyQualifiedName || name,
    id: port.id || port.fullyQualifiedName || name,
    name,
    owners: port.owners,
    tags: port.tags,
  } as never);
}

defineExpose({
  refresh: (firstPage = false) => table.refresh(firstPage),
});

void [
  DataTable,
  AssetIcon,
  Badge,
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  RouterLink,
  emit,
];
</script>

<template>
  <div class="min-h-0 flex-1 overflow-hidden">
    <DataTable fixed-layout :data-table="table" />
  </div>
</template>
