<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import {
  BookMarkedIcon,
  CircleGaugeIcon,
  Columns3Icon,
  DatabaseIcon,
  GitBranchIcon,
  GlobeIcon,
  PackageIcon,
  SheetIcon,
  TagsIcon,
} from "lucide-vue-next";
import { type Component, computed, h, ref, type VNode, watch } from "vue";
import { RouterLink } from "vue-router";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Checkbox } from "@/components/ui/checkbox";
import type { SuccessExtra } from "@/ontology/api/om";
import AssetIcon from "./AssetIcon.vue";
import type { AssetPageFetcher, AssetRecord } from "./asset-manager-types";
import {
  getAssetDetailRoute,
  getAssetDisplayName,
  getAssetTypeLabel,
  getReferenceName,
} from "./asset-manager-utils";

const props = withDefaults(
  defineProps<{
    active: boolean;
    fetchAssets: AssetPageFetcher;
    iconClass?: (asset: AssetRecord) => string | undefined;
    selectedAssetMap?: Map<string, AssetRecord>;
    selectionDisabled?: boolean;
  }>(),
  {
    selectedAssetMap: () => new Map<string, AssetRecord>(),
    selectionDisabled: false,
  }
);

const emit = defineEmits<{
  loaded: [assets: AssetRecord[], total: number];
  "selection-change": [assets: AssetRecord[]];
  "update:selectedAssetMap": [value: Map<string, AssetRecord>];
}>();

const currentAssets = ref<AssetRecord[]>([]);
const selectionVersion = ref(0);

watch(
  () => props.selectedAssetMap,
  () => {
    selectionVersion.value += 1;
  }
);

const columns: ColumnDef<AssetRecord>[] = [
  {
    cell: ({ row }) => renderRowCheckbox(row.original),
    enableSorting: false,
    header: () => renderHeaderCheckbox(),
    id: "select",
    size: 48,
  },
  {
    cell: ({ row }) => renderAssetCell(row.original),
    header: "名称",
    id: "name",
    size: 240,
  },
  {
    cell: ({ row }) => renderTypeCell(row.original),
    header: "类型",
    id: "type",
    size: 150,
  },
  {
    cell: ({ row }) => renderServiceCell(row.original),
    header: "服务 / 层级",
    id: "service",
    size: 150,
  },
];

const assetAlonTable = useDataTable<AssetRecord>({
  columns,
  enabled: () => props.active,
  initialState: {
    pagination: {
      pageIndex: 0,
      pageSize: 10,
    },
  },
  remoteFetchFn: fetchRows,
});

const selectableCurrentPageAssets = computed(() =>
  currentAssets.value.filter((asset) => Boolean(asset.id))
);

const headerChecked = computed<boolean | "indeterminate">(() => {
  const selectable = selectableCurrentPageAssets.value;
  if (selectable.length === 0) {
    return false;
  }

  const selectedCount = selectable.filter((asset) => props.selectedAssetMap.has(asset.id)).length;

  if (selectedCount === 0) {
    return false;
  }

  return selectedCount === selectable.length ? true : "indeterminate";
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<AssetRecord[]>> {
  const response = await props.fetchAssets(page, page_size, signal);
  currentAssets.value = response.items;
  emit("loaded", response.items, response.total);

  return {
    data: response.items,
    page: response.page,
    page_size: response.pageSize,
    total: response.total,
  };
}

function emitSelection(nextSelection: Map<string, AssetRecord>) {
  emit("update:selectedAssetMap", nextSelection);
  emit("selection-change", [...nextSelection.values()]);
}

function toggleAsset(asset: AssetRecord, checked: boolean | "indeterminate") {
  const nextSelection = new Map(props.selectedAssetMap);
  if (checked === true) {
    nextSelection.set(asset.id, asset);
  } else {
    nextSelection.delete(asset.id);
  }
  emitSelection(nextSelection);
}

function toggleCurrentPage(checked: boolean | "indeterminate") {
  const nextSelection = new Map(props.selectedAssetMap);
  for (const asset of selectableCurrentPageAssets.value) {
    if (checked === true) {
      nextSelection.set(asset.id, asset);
    } else {
      nextSelection.delete(asset.id);
    }
  }
  emitSelection(nextSelection);
}

function renderHeaderCheckbox() {
  return renderCheckboxCell(
    h(Checkbox, {
      "aria-label": "选择当前页资产",
      disabled: props.selectionDisabled || selectableCurrentPageAssets.value.length === 0,
      modelValue: headerChecked.value,
      "onUpdate:modelValue": toggleCurrentPage,
    })
  );
}

function renderRowCheckbox(asset: AssetRecord) {
  return renderCheckboxCell(
    h(Checkbox, {
      "aria-label": `选择资产 ${getAssetDisplayName(asset)}`,
      disabled: props.selectionDisabled || !asset.id,
      modelValue: props.selectedAssetMap.has(asset.id),
      "onUpdate:modelValue": (checked: boolean | "indeterminate") => toggleAsset(asset, checked),
    })
  );
}

function renderCheckboxCell(checkbox: VNode) {
  return h("div", { class: "flex w-full items-center justify-center" }, [checkbox]);
}

function renderAssetCell(asset: AssetRecord) {
  const displayName = getAssetDisplayName(asset);
  const route = getAssetDetailRoute(asset);
  const title = route
    ? h(
        RouterLink,
        {
          class: "block truncate text-left font-medium group-hover:text-primary hover:underline",
          to: route,
        },
        () => displayName
      )
    : h("span", { class: "block truncate font-medium" }, displayName);

  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    h(AssetIcon, { asset, iconClass: props.iconClass?.(asset) }),
    h("div", { class: "min-w-0 flex-1" }, [
      h(
        SmartTooltip,
        {
          class: "block min-w-0",
          content: escapeTooltipContent(displayName),
          contentClass: "max-w-sm",
          onlyEllipsisOpen: true,
        },
        () => title
      ),
      renderEllipsisText(
        asset.fullyQualifiedName || asset.name || "-",
        "mt-0.5 truncate text-xs text-muted-foreground"
      ),
    ]),
  ]);
}

function renderTypeCell(asset: AssetRecord) {
  const Icon = assetTypeIcon(asset);

  return h("div", { class: "flex min-w-0 items-center gap-2 text-sm" }, [
    h(
      "span",
      {
        class:
          "flex size-6 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground",
      },
      [h(Icon, { class: "size-4" })]
    ),
    h("span", { class: "truncate" }, getAssetTypeLabel(asset)),
  ]);
}

function assetTypeIcon(asset: AssetRecord): Component {
  const iconMap: Partial<Record<AssetRecord["entityType"], Component>> = {
    database: DatabaseIcon,
    databaseSchema: GitBranchIcon,
    dataProduct: PackageIcon,
    domain: GlobeIcon,
    glossaryTerm: BookMarkedIcon,
    metric: CircleGaugeIcon,
    table: SheetIcon,
    tableColumn: Columns3Icon,
    tag: TagsIcon,
  };

  return iconMap[asset.entityType] ?? SheetIcon;
}

function renderServiceCell(asset: AssetRecord) {
  const serviceName = getReferenceName(asset.service) || asset.serviceType || "-";
  const hierarchy = [getReferenceName(asset.database), getReferenceName(asset.databaseSchema)]
    .filter(Boolean)
    .join(" / ");

  return h("div", { class: "min-w-0" }, [
    h("div", { class: "truncate text-sm" }, serviceName),
    h(
      "div",
      { class: "truncate text-xs text-muted-foreground" },
      hierarchy || asset.serviceType || ""
    ),
  ]);
}

function renderEllipsisText(text: string, className: string) {
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 ${className}`,
      content: escapeTooltipContent(text),
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () => text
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

function refresh(firstPage = false) {
  return assetAlonTable.refresh(firstPage);
}

defineExpose({
  refresh,
});

void [DataTable];
</script>

<template>
  <DataTable class="h-full min-h-0" fixed-layout :key="selectionVersion" :data-table="assetAlonTable" />
</template>
