<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import {
  BookMarkedIcon,
  CircleGaugeIcon,
  Columns3Icon,
  DatabaseIcon,
  GitBranchIcon,
  GlobeIcon,
  PackageIcon,
  SheetIcon,
  SquareCodeIcon,
  TagsIcon,
} from "lucide-vue-next";
import { type Component, h, type VNode } from "vue";
import { type RouteLocationRaw, RouterLink } from "vue-router";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { SuccessExtra, TagLabel } from "@/ontology/api/om";
import AssetIcon from "./AssetIcon.vue";
import { getAssetEntityIconSrc } from "./asset-icon-utils";
import type { AssetColumnVisibility, AssetPageFetcher, AssetRecord } from "./asset-manager-types";
import {
  getAssetDetailRoute,
  getAssetDisplayName,
  getAssetTypeLabel,
  getEditableClassificationTags,
  getReferenceName,
} from "./asset-manager-utils";

const props = withDefaults(
  defineProps<{
    active: boolean;
    columnVisibility?: AssetColumnVisibility;
    fetchAssets: AssetPageFetcher;
    iconClass?: (asset: AssetRecord) => string | undefined;
    readonly?: boolean;
    showDetailAction?: boolean;
    showEditAction?: boolean;
    showRemoveAction?: boolean;
  }>(),
  {
    columnVisibility: () => ({}),
    readonly: false,
    showDetailAction: true,
    showEditAction: true,
    showRemoveAction: false,
  }
);

const emit = defineEmits<{
  detail: [asset: AssetRecord];
  edit: [asset: AssetRecord];
  loaded: [assets: AssetRecord[], total: number];
  remove: [asset: AssetRecord];
}>();

const columns: ColumnDef<AssetRecord>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderAssetCell(row.original),
    header: "名称",
    size: 280,
  },
  {
    cell: ({ row }) => renderTypeCell(row.original),
    header: "类型",
    id: "type",
    size: 130,
  },
  {
    accessorKey: "description",
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    size: 220,
  },
  {
    cell: ({ row }) => renderServiceCell(row.original),
    header: "服务 / 层级",
    id: "service",
    size: 170,
  },
  {
    cell: ({ row }) => renderOwnerCell(row.original),
    header: "所有者",
    id: "owners",
    size: 130,
  },
  {
    cell: ({ row }) => renderDomainsCell(row.original),
    header: "域",
    id: "domains",
    size: 130,
  },
  {
    cell: ({ row }) => renderGlossaryTermsCell(row.original),
    header: "术语",
    id: "glossaryTerms",
    size: 130,
  },
  {
    cell: ({ row }) => renderTagsCell(row.original),
    header: "标签",
    id: "tags",
    size: 130,
  },
  {
    cell: ({ row }) => renderCertificationCell(row.original),
    header: "认证",
    id: "certification",
    size: 110,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 110,
  },
];

const assetAlonTable = useDataTable<AssetRecord>({
  columns,
  columnVisibility: () => props.columnVisibility,
  enabled: () => props.active,
  initialState: {
    pagination: {
      pageIndex: 0,
      pageSize: 10,
    },
    columnPinning: { start: [], end: ["actions"] },
  },
  remoteFetchFn: fetchRows,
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
  emit("loaded", response.items, response.total);

  return {
    data: response.items,
    page: response.page,
    page_size: response.pageSize,
    total: response.total,
  };
}

function renderAssetCell(asset: AssetRecord) {
  const route = getAssetDetailRoute(asset);
  const titleClass =
    "block max-w-full truncate text-left font-medium group-hover:text-primary hover:underline";
  const title = route
    ? renderEllipsisLink(getAssetDisplayName(asset), titleClass, route)
    : renderEllipsisButton(getAssetDisplayName(asset), titleClass, () => emit("detail", asset));

  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    h(AssetIcon, { asset, iconClass: props.iconClass?.(asset) }),
    h("div", { class: "min-w-0 flex-1" }, [
      title,
      renderEllipsisText(
        asset.fullyQualifiedName || asset.name || "-",
        "mt-0.5 truncate text-xs text-muted-foreground"
      ),
    ]),
  ]);
}

function renderTypeCell(asset: AssetRecord) {
  const iconSrc = getAssetEntityIconSrc(asset.entityType);
  const Icon = assetTypeIcon(asset);

  return h("div", { class: "flex min-w-0 items-center gap-2 text-sm" }, [
    h(
      "span",
      {
        class:
          "flex size-6 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground",
      },
      [
        iconSrc
          ? h("img", {
              alt: `${asset.entityType} icon`,
              class: "size-4 object-contain",
              src: iconSrc,
            })
          : h(Icon, { class: "size-4" }),
      ]
    ),
    h("span", { class: "truncate" }, getAssetTypeLabel(asset)),
  ]);
}

function renderDescriptionCell(description?: string) {
  const text = stripHtml(description);
  if (!text) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }

  return renderEllipsisText(text, "truncate text-sm text-muted-foreground");
}

function assetTypeIcon(asset: AssetRecord): Component {
  const iconMap: Partial<Record<AssetRecord["entityType"], Component>> = {
    database: DatabaseIcon,
    databaseSchema: GitBranchIcon,
    dataProduct: PackageIcon,
    domain: GlobeIcon,
    glossaryTerm: BookMarkedIcon,
    metric: CircleGaugeIcon,
    query: SquareCodeIcon,
    table: SheetIcon,
    tableColumn: Columns3Icon,
    tag: TagsIcon,
  };

  return iconMap[asset.entityType] ?? SheetIcon;
}

function renderServiceCell(asset: AssetRecord) {
  const serviceName = getReferenceName(asset.service) || asset.serviceType || "-";
  const path = [getReferenceName(asset.database), getReferenceName(asset.databaseSchema)]
    .filter(Boolean)
    .join(" / ");

  return h("div", { class: "min-w-0" }, [
    h("div", { class: "truncate text-sm" }, serviceName),
    h("div", { class: "truncate text-xs text-muted-foreground" }, path || asset.serviceType || ""),
  ]);
}

function renderOwnerCell(asset: AssetRecord) {
  return renderOverflowBadgeCell(
    asset.owners.map((owner) => ({
      key: owner.id || owner.fullyQualifiedName || owner.name || getReferenceName(owner),
      label: getReferenceName(owner),
      variant: "secondary",
    })),
    "-"
  );
}

function renderDomainsCell(asset: AssetRecord) {
  return renderOverflowBadgeCell(
    (asset.domains ?? []).map((domain) => ({
      key: domain.id || domain.fullyQualifiedName || domain.name || getReferenceName(domain),
      label: getReferenceName(domain),
      variant: "secondary",
    })),
    "-"
  );
}

function renderGlossaryTermsCell(asset: AssetRecord) {
  return renderOverflowBadgeCell(tagBadgeItems(asset.glossaryTerms, "secondary"), "-");
}

function renderTagsCell(asset: AssetRecord) {
  return renderOverflowBadgeCell(
    tagBadgeItems(getEditableClassificationTags(asset), "outline"),
    "-"
  );
}

function renderCertificationCell(asset: AssetRecord) {
  const certification = getAssetCertificationTag(asset);
  return certification
    ? h(
        Badge,
        {
          class:
            "h-6 max-w-28 justify-start truncate rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white",
          variant: "outline",
        },
        () => tagLabel(certification)
      )
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

interface BadgeItem {
  key: string;
  label: string;
  variant: "default" | "destructive" | "outline" | "secondary";
}

function renderOverflowBadgeCell(items: BadgeItem[], emptyText: string) {
  const normalizedItems = items.filter((item) => item.label);
  if (!normalizedItems.length) {
    return h("span", { class: "text-sm text-muted-foreground" }, emptyText);
  }

  const firstItem = normalizedItems[0];
  if (!firstItem) {
    return h("span", { class: "text-sm text-muted-foreground" }, emptyText);
  }

  const restItems = normalizedItems.slice(1);
  const tooltipContent = escapeTooltipContent(normalizedItems.map((item) => item.label).join("、"));

  return h("div", { class: "flex min-w-0 items-center gap-1" }, [
    h(
      Badge,
      {
        class: "h-6 max-w-24 justify-start truncate rounded-lg px-2 leading-5",
        variant: firstItem.variant,
      },
      () => firstItem.label
    ),
    restItems.length
      ? h(
          SmartTooltip,
          {
            class: "shrink-0",
            content: tooltipContent,
            contentClass: "max-w-sm",
          },
          () =>
            h(
              Badge,
              {
                class: "h-6 cursor-default rounded-lg px-2 leading-5 text-muted-foreground",
                variant: "secondary",
              },
              () => `+${restItems.length}`
            )
        )
      : undefined,
  ]);
}

function tagBadgeItems(tags: TagLabel[], variant: BadgeItem["variant"]): BadgeItem[] {
  return tags.map((tag) => ({
    key: tag.tagFQN || tag.name || tag.displayName || tagLabel(tag),
    label: tagLabel(tag),
    variant,
  }));
}

function tagLabel(tag?: TagLabel) {
  if (!tag) {
    return "-";
  }
  return tag.displayName || tag.name || tag.tagFQN || "-";
}

function getAssetCertificationTag(asset: AssetRecord) {
  const certification = (
    asset.raw as AssetRecord["raw"] & {
      certification?: { tagLabel?: TagLabel } | TagLabel;
    }
  ).certification;

  if (certification && typeof certification === "object") {
    if ("tagLabel" in certification) {
      return certification.tagLabel;
    }
    if ("tagFQN" in certification) {
      return certification;
    }
  }

  return asset.tags.find(isCertificationTag);
}

function isCertificationTag(tag: TagLabel) {
  const source = tag.source?.toLowerCase();
  const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();

  return source === "certification" || candidate.startsWith("certification.");
}

function stripHtml(value?: string) {
  return (
    value
      ?.replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim() ?? ""
  );
}

function renderEllipsisLink(text: string, className: string, to: RouteLocationRaw) {
  return renderEllipsisContent(text, className, () => h(RouterLink, { to }, () => text));
}

function renderEllipsisButton(text: string, className: string, onClick: () => void) {
  return renderEllipsisContent(text, className, () =>
    h("button", { onClick, type: "button" }, text)
  );
}

function renderEllipsisText(text: string, className: string) {
  return renderEllipsisContent(text, className, () => text);
}

function renderEllipsisContent(text: string, className: string, content: () => VNode | string) {
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 ${className}`,
      content: escapeTooltipContent(text),
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    content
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

function renderActionsCell(asset: AssetRecord) {
  const actions: VNode[] = [];

  if (!props.readonly && props.showEditAction) {
    actions.push(
      h(
        Button,
        {
          class: "h-8 p-0",
          onClick: () => emit("edit", asset),
          size: "sm",
          type: "button",
          variant: "link",
        },
        () => ["编辑"]
      )
    );
  }

  if (!props.readonly && props.showRemoveAction) {
    actions.push(
      h(
        Button,
        {
          class: "h-8 p-0 text-destructive hover:text-destructive",
          onClick: () => emit("remove", asset),
          size: "sm",
          type: "button",
          variant: "link",
        },
        () => ["移除"]
      )
    );
  }

  if (!actions.length) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }

  return h("div", { class: "flex items-center gap-3 whitespace-nowrap" }, actions);
}

function refresh(firstPage = false) {
  return assetAlonTable.refresh(firstPage);
}

function updateAsset(asset: AssetRecord) {
  assetAlonTable.setData((current) => current.map((item) => (item.id === asset.id ? asset : item)));
}

defineExpose({
  refresh,
  updateAsset,
});
</script>

<template>
  <DataTable fixed-layout :data-table="assetAlonTable" />
</template>
