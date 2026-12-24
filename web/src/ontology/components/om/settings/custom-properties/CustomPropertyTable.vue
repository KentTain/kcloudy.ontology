<template>
  <DataTable fixed-layout :data-table="customPropertyAlonTable" />
</template>

<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
import type { ColumnDef } from "@/components";
import { ArrowDownAZIcon, ArrowUpAZIcon, ArrowUpDownIcon } from "lucide-vue-next";
import { h, nextTick, ref, watch } from "vue";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import type { CustomProperty, SuccessExtra } from "@/ontology/api/om";
import {
  customPropertyDisplayName,
  escapeTooltipContent,
  formatCustomPropertyConfig,
  propertyTypeDisplayName,
} from "./custom-property-utils";

const props = defineProps<{
  canEdit: boolean;
  customProperties: CustomProperty[];
}>();

const emit = defineEmits<{
  delete: [property: CustomProperty];
  edit: [property: CustomProperty];
}>();

type SortDirection = "asc" | "desc";

const nameSort = ref<SortDirection>("asc");

const columns: ColumnDef<CustomProperty>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: () => renderNameHeader(),
    size: 160,
  },
  {
    accessorKey: "propertyType",
    cell: ({ row }) => renderTypeCell(row.original),
    header: "类型",
    size: 160,
  },
  {
    accessorKey: "customPropertyConfig",
    cell: ({ row }) => renderConfigCell(row.original),
    header: "配置",
    size: 200,
  },
  {
    accessorKey: "description",
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    size: 200,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 120,
  },
];

const customPropertyAlonTable = useDataTable<CustomProperty>({
  columns,
  initialState: {
    pagination: {
      pageIndex: 0,
      pageSize: 1000,
    },
    columnPinning: { start: [], end: ["actions"] },
  },
  remoteFetchFn: fetchRows,
});

watch(
  () => props.customProperties,
  () => {
    void refreshTable(true);
  },
  { deep: true }
);

async function fetchRows({
  page,
  page_size,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<CustomProperty[]>> {
  const sorted = [...props.customProperties].sort((left, right) => {
    const result = customPropertyDisplayName(left).localeCompare(
      customPropertyDisplayName(right),
      "zh-Hans-CN"
    );
    return nameSort.value === "asc" ? result : -result;
  });
  const start = (page - 1) * page_size;
  const data = sorted.slice(start, start + page_size);

  return {
    data,
    page,
    page_size,
    total: sorted.length,
  };
}

async function refreshTable(firstPage = false) {
  await nextTick();
  await customPropertyAlonTable.refresh(firstPage, true);
}

function toggleNameSort() {
  nameSort.value = nameSort.value === "asc" ? "desc" : "asc";
  void refreshTable(true);
}

function renderNameHeader() {
  const Icon = nameSort.value === "asc" ? ArrowDownAZIcon : ArrowUpAZIcon;

  return h(
    Button,
    {
      class: "-ml-3 h-8 px-2",
      onClick: toggleNameSort,
      type: "button",
      variant: "ghost",
    },
    () => [
      "名称",
      h(Icon || ArrowUpDownIcon, {
        class: "ml-1 size-4 text-muted-foreground",
      }),
    ]
  );
}

function renderNameCell(property: CustomProperty) {
  const name = customPropertyDisplayName(property);
  const subtitle = property.name !== name ? property.name : "";

  return h("div", { class: "min-w-0 space-y-0.5" }, [
    renderEllipsisText(name, "truncate font-medium text-foreground"),
    subtitle ? renderEllipsisText(subtitle, "truncate text-xs text-muted-foreground") : undefined,
  ]);
}

function renderTypeCell(property: CustomProperty) {
  const typeName = property.propertyType.name ?? property.propertyType.displayName;

  return h(
    Badge,
    {
      class: "max-w-full justify-start rounded-md font-normal",
      variant: "outline",
    },
    () => propertyTypeDisplayName(typeName)
  );
}

function renderConfigCell(property: CustomProperty) {
  const text = formatCustomPropertyConfig(property.customPropertyConfig);
  if (text === "--") {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return renderEllipsisText(text, "line-clamp-2 whitespace-pre-line text-sm text-muted-foreground");
}

function renderDescriptionCell(description?: string) {
  if (!description?.trim()) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return renderEllipsisText(description, "line-clamp-2 text-sm text-muted-foreground");
}

function renderActionsCell(property: CustomProperty) {
  const noPermissionText = "没有执行该操作的权限";

  return h("div", { class: "flex items-center gap-3" }, [
    renderActionButton({
      disabledText: noPermissionText,
      label: "编辑",
      onClick: () => emit("edit", property),
      title: "编辑属性",
    }),
    renderActionButton({
      class: "text-destructive hover:text-destructive",
      disabledText: noPermissionText,
      label: "删除",
      onClick: () => emit("delete", property),
      title: "删除属性",
    }),
  ]);
}

function renderActionButton({
  class: className,
  disabledText,
  label,
  onClick,
  title,
}: {
  class?: string;
  disabledText: string;
  label: string;
  onClick: () => void;
  title: string;
}) {
  return h(TooltipProvider, null, () =>
    h(Tooltip, null, () => [
      h(TooltipTrigger, { asChild: true }, () =>
        h("span", { class: "inline-flex" }, [
          h(
            Button,
            {
              class: `h-8 px-0 ${className ?? ""}`,
              disabled: !props.canEdit,
              onClick,
              type: "button",
              variant: "link",
            },
            () => label
          ),
        ])
      ),
      h(TooltipContent, null, () => (props.canEdit ? title : disabledText)),
    ])
  );
}

function renderEllipsisText(text: string, className: string) {
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 ${className}`,
      content: escapeTooltipContent(text),
      contentClass: "max-w-sm whitespace-pre-line",
      onlyEllipsisOpen: true,
    },
    () => text
  );
}
</script>
