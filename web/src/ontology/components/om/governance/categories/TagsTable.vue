<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { MoreHorizontalIcon, PowerIcon, TagIcon, Trash2Icon } from "lucide-vue-next";
import { computed, h, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  type Classification,
  metadataClient,
  type SuccessExtra,
  type Tag,
} from "@/ontology/api/om";
import { tagDetailPath } from "@/ontology/components/om/governance/tag-details/tag-detail-types";
import CategoryStatusBadge from "./CategoryStatusBadge.vue";
import { categoryDisplayName, isSystemProvider, normalizeFqn } from "./category-utils";

const props = defineProps<{
  classification?: Classification;
}>();

const emit = defineEmits<{
  delete: [tag: Tag];
  edit: [tag: Tag];
  toggleDisabled: [tag: Tag];
}>();

const currentClassificationFqn = computed(() =>
  props.classification ? normalizeFqn(props.classification) : ""
);
const classificationDisabled = computed(() => props.classification?.disabled === true);

const columns: ColumnDef<Tag>[] = [
  {
    cell: ({ row }) => renderTagCell(row.original),
    header: "标签",
    id: "tag",
    size: 200,
  },
  {
    cell: ({ row }) => h(CategoryStatusBadge, { disabled: row.original.disabled, short: true }),
    header: "状态",
    id: "status",
    size: 80,
  },
  {
    cell: ({ row }) => renderTextCell(row.original.displayName),
    header: "显示名称",
    id: "displayName",
    size: 160,
  },
  {
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    id: "description",
    size: 200,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 120,
  },
];

const tagsTable = useDataTable<Tag>({
  columns,
  enabled: () => Boolean(currentClassificationFqn.value),
  initialState: {
    columnPinning: {
      start: [],
      end: ["actions"],
    },
  },
  remoteFetchFn: fetchTags,
});

watch(currentClassificationFqn, () => {
  if (currentClassificationFqn.value) {
    void tagsTable.refresh(true);
  }
});

async function fetchTags({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<Tag[]>> {
  if (!currentClassificationFqn.value) {
    return {
      data: [],
      page,
      page_size,
      total: 0,
    };
  }

  try {
    return await metadataClient.api.categories.listTags({
      fields: ["usageCount", "owners", "domains"],
      limit: page_size,
      page,
      parent: currentClassificationFqn.value,
      signal,
    });
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "标签列表加载失败");
    }
    throw error;
  }
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

function renderTagCell(tag: Tag) {
  const name = categoryDisplayName(tag);
  const color = tag.style?.color || "";

  return h("div", { class: "flex min-w-0 items-center gap-2" }, [
    h(
      "div",
      {
        class:
          "flex size-7.5 shrink-0 items-center justify-center rounded-md border text-xs font-semibold",
        style: {
          backgroundColor: `${color}18`,
          borderColor: `${color}55`,
          color,
        },
      },
      tag.style?.iconURL
        ? h(
            "span",
            { class: "max-w-5 truncate", title: tag.style.iconURL },
            tag.style.iconURL.slice(0, 2)
          )
        : h(TagIcon, { class: "size-4" })
    ),
    h("div", { class: "min-w-0" }, [
      h(
        RouterLink,
        {
          class:
            "block max-w-44 truncate text-left font-medium group-hover:text-primary hover:underline",
          title: name,
          to: tagDetailPath(tag),
        },
        () => name
      ),
      tag.fullyQualifiedName && tag.fullyQualifiedName !== tag.name
        ? h(
            "div",
            {
              class: "mt-0.5 truncate text-xs text-muted-foreground",
              title: tag.fullyQualifiedName,
            },
            tag.fullyQualifiedName
          )
        : undefined,
    ]),
  ]);
}

function renderDescriptionCell(value?: string) {
  if (!value?.trim()) {
    return renderTextCell("-");
  }

  return renderEllipsisText(value, "truncate text-sm text-muted-foreground");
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

function renderTextCell(value?: string) {
  return h(
    "span",
    {
      class: value && value !== "-" ? "truncate text-sm" : "text-sm text-muted-foreground",
      title: value,
    },
    value || "-"
  );
}

function renderActionsCell(tag: Tag) {
  const disabledByClassification = classificationDisabled.value;
  const deleteDisabled = disabledByClassification || isSystemProvider(tag) || !tag.id;
  const editDisabled = disabledByClassification;
  const toggleDisabled = disabledByClassification || !tag.id;

  return h("div", { class: "flex items-center gap-1" }, [
    h(
      Button,
      {
        class: "h-8 px-1.5",
        disabled: editDisabled,
        onClick: () => emit("edit", tag),
        size: "sm",
        type: "button",
        variant: "link",
      },
      () => "编辑"
    ),
    h(DropdownMenu, null, {
      default: () => [
        h(DropdownMenuTrigger, { asChild: true }, () =>
          h(
            Button,
            {
              "aria-label": `标签 ${categoryDisplayName(tag)} 更多操作`,
              size: "icon-sm",
              type: "button",
              variant: "ghost",
            },
            () => h(MoreHorizontalIcon, { class: "size-4" })
          )
        ),
        h(DropdownMenuContent, { align: "end" }, () => [
          h(
            DropdownMenuItem,
            {
              disabled: toggleDisabled,
              onClick: () => emit("toggleDisabled", tag),
            },
            () => [h(PowerIcon, { class: "size-4" }), tag.disabled ? "启用标签" : "禁用标签"]
          ),
          h(DropdownMenuSeparator),
          h(
            DropdownMenuItem,
            {
              disabled: deleteDisabled,
              onClick: () => emit("delete", tag),
              variant: "destructive",
            },
            () => [h(Trash2Icon, { class: "size-4" }), "删除标签"]
          ),
        ]),
      ],
    }),
  ]);
}

defineExpose({
  refresh: tagsTable.refresh,
});
</script>

<template>
  <section class="flex min-h-0 flex-1 flex-col overflow-hidden bg-background p-4 pt-0">
    <div class="flex flex-1 items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground" v-if="!classification">
      暂无可展示的标签
    </div>
    <DataTable fixed-layout v-else :data-table="tagsTable" />
  </section>
</template>
