<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { SearchIcon, SheetIcon, SquarePenIcon } from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  type DatabaseSchemaEntity,
  metadataClient,
  type SuccessExtra,
  type TableDetailEntity,
  type TableEntity,
} from "@/ontology/api/om";
import { useInlineTagsCell } from "@/ontology/components/om/common/tags-inline-cell";
import type { DatabaseSchemaDetailPermissions } from "../../database-service/database-schema-details/database-schema-detail-types";
import {
  buildDatabaseSchemaAssetQueryFilter,
  databaseSchemaDisplayName,
  getCertificationTag,
  getTierTag,
  isAbortError,
  searchTotal,
  stripHtml,
  tableDetailPath,
  tagLabel,
} from "../../database-service/database-schema-details/database-schema-detail-types";
import DatabaseTableEditDialog from "../../database-service/database-table-details/DatabaseTableEditDialog.vue";
import {
  type DatabaseTableDetailPermissions,
  normalizeTableTagLabel,
} from "../../database-service/database-table-details/database-table-detail-types";

const props = defineProps<{
  databaseSchema: DatabaseSchemaEntity;
  permissions: DatabaseSchemaDetailPermissions;
  /** 嵌入交互形态（连接库右内容区）：行名点击不跳整页，改发 rowActivate 供树内选中 */
  interactive?: boolean;
}>();

const emit = defineEmits<{
  countChange: [count: number];
  rowActivate: [fqn: string];
}>();

const TABLE_FIELDS = "owners,tags,domains,dataProducts,databaseSchema,certification";

const searchTerm = ref("");
const debouncedSearchTerm = ref("");
const showDeleted = ref(false);
const editOpen = ref(false);
const activeTable = ref<TableDetailEntity>();
const cursorsByPage = new Map<number, { after?: string; before?: string }>();
let debounceTimer: ReturnType<typeof setTimeout> | undefined;

const tableEditPermissions = computed<DatabaseTableDetailPermissions>(() => ({
  Delete: props.permissions.Delete,
  EditAll: props.permissions.EditAll,
  EditCertification: props.permissions.EditCertification,
  EditCustomFields: props.permissions.EditCustomFields,
  EditDescription: props.permissions.EditDescription,
  EditDisplayName: props.permissions.EditDisplayName,
  EditDomain: props.permissions.EditDomain,
  EditGlossaryTerms: props.permissions.EditGlossaryTerms,
  EditLineage: props.permissions.EditAll,
  EditOwners: props.permissions.EditOwners || props.permissions.EditOwner,
  EditSampleData: props.permissions.EditAll,
  EditTags: props.permissions.EditTags,
  EditTier: props.permissions.EditTier,
  Follow: props.permissions.ViewAll,
  knowledgeGraph: props.permissions.ViewAll,
  Restore: props.permissions.Restore,
  ViewAll: props.permissions.ViewAll,
  ViewBasic: props.permissions.ViewBasic,
  ViewCustomFields: props.permissions.ViewCustomFields,
  ViewDataProfile: props.permissions.ViewAll,
  ViewQueries: props.permissions.ViewAll,
  ViewSampleData: props.permissions.ViewAll,
  ViewTests: props.permissions.ViewAll,
  ViewUsage: props.permissions.ViewUsage,
}));

const canEditTableDetails = computed(
  () =>
    tableEditPermissions.value.EditDisplayName ||
    tableEditPermissions.value.EditDescription ||
    tableEditPermissions.value.EditOwners ||
    tableEditPermissions.value.EditTags ||
    tableEditPermissions.value.EditGlossaryTerms ||
    tableEditPermissions.value.EditTier ||
    tableEditPermissions.value.EditCertification ||
    tableEditPermissions.value.EditDomain
);

const columns: ColumnDef<TableEntity>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 140,
  },
  {
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    id: "description",
    size: 160,
  },
  {
    cell: ({ row }) => renderOwnersCell(row.original),
    header: "所有者",
    id: "owners",
    size: 120,
  },
  {
    cell: ({ row }) => renderTagsCell(row.original),
    header: "标签",
    id: "tags",
    size: 200,
  },
  {
    cell: ({ row }) => renderTierCell(row.original),
    header: "分级",
    id: "tier",
    size: 100,
  },
  {
    cell: ({ row }) => renderCertificationCell(row.original),
    header: "认证",
    id: "certification",
    size: 100,
  },
  {
    cell: ({ row }) => renderGlossaryTermsCell(row.original),
    header: "术语",
    id: "glossaryTerms",
    size: 200,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    enableSorting: false,
    header: "操作",
    id: "actions",
    size: 86,
  },
];

const tablesTable = useDataTable<TableEntity>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: fetchRows,
});

watch(searchTerm, (value) => {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
  debounceTimer = setTimeout(() => {
    debouncedSearchTerm.value = value;
  }, 500);
});

watch([debouncedSearchTerm, showDeleted, () => props.databaseSchema.fullyQualifiedName], () => {
  cursorsByPage.clear();
  void tablesTable.refresh(true);
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<TableEntity[]>> {
  const schemaFqn = props.databaseSchema.fullyQualifiedName || props.databaseSchema.name;
  try {
    if (debouncedSearchTerm.value.trim()) {
      const response = await metadataClient.api.database.searchTables({
        deleted: showDeleted.value,
        from: (page - 1) * page_size,
        limit: page_size,
        query: "",
        queryFilter: buildDatabaseSchemaAssetQueryFilter(schemaFqn, debouncedSearchTerm.value),
        signal,
        trackTotalHits: true,
      });
      const total = searchTotal(response.hits.total);
      emit("countChange", total);
      return {
        data: response.hits.hits.map((hit) => hit._source),
        page,
        page_size,
        total,
      };
    }

    const cursor = cursorsByPage.get(page);
    const response = await metadataClient.api.database.listTables({
      after: page > 1 ? cursor?.after : undefined,
      databaseSchema: schemaFqn,
      fields: TABLE_FIELDS,
      include: showDeleted.value ? "deleted" : "non-deleted",
      limit: page_size,
      signal,
    });
    cursorsByPage.set(page + 1, {
      after: response.paging?.after,
      before: response.paging?.before,
    });
    const total =
      response.paging?.total ??
      (page - 1) * page_size + response.data.length + (response.paging?.after ? page_size : 0);
    emit("countChange", total);
    return {
      data: response.data,
      page,
      page_size,
      total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "数据表列表加载失败");
    }
    throw error;
  }
}

function renderNameCell(table: TableEntity) {
  const name = databaseSchemaDisplayName(table);
  const fqn = table.fullyQualifiedName || table.name;
  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "span",
      {
        class:
          "flex size-7 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [h(SheetIcon, { class: "size-3.5" })]
    ),
    h("div", { class: "min-w-0 flex-1 space-y-0.5" }, [
      // 原生元素 children 不能传函数（不会作为插槽调用，文本会渲染为空）——
      // button 传字符串、RouterLink（组件）传插槽函数
      props.interactive
        ? h(
            "button",
            {
              class:
                "block max-w-full truncate text-left font-medium group-hover:text-primary hover:underline",
              title: name,
              type: "button",
              onClick: () => emit("rowActivate", fqn),
            },
            name
          )
        : h(
            RouterLink,
            {
              class:
                "block truncate text-left font-medium group-hover:text-primary hover:underline",
              title: name,
              to: tableDetailPath(table),
            },
            () => name
          ),
      table.name !== name
        ? h("p", { class: "truncate text-xs text-muted-foreground", title: fqn }, table.name)
        : undefined,
    ]),
  ]);
}

function renderDescriptionCell(description?: string) {
  const text = stripHtml(description);
  return h(
    "span",
    {
      class: text ? "line-clamp-2 text-sm text-muted-foreground" : "text-sm text-muted-foreground",
      title: text,
    },
    text || "暂无描述"
  );
}

function renderOwnersCell(table: TableEntity) {
  return renderCompactBadgeList(
    (table.owners ?? []).map((owner) => {
      const label = databaseSchemaDisplayName(owner);
      return {
        key: owner.id || owner.fullyQualifiedName || owner.name || label,
        label,
        variant: "secondary" as const,
      };
    })
  );
}

function renderTagsCell(table: TableEntity) {
  return tagsCell.cell(table, "tags");
}

function renderGlossaryTermsCell(table: TableEntity) {
  return tagsCell.cell(table, "glossary");
}

const tagsCell = useInlineTagsCell({
  canEdit: (kind) =>
    kind === "tags" ? props.permissions.EditTags : props.permissions.EditGlossaryTerms,
  collection: "tables",
  refresh: () => tablesTable.refresh(),
});

function renderCompactBadgeList(
  items: Array<{
    key: string;
    label: string;
    variant: "outline" | "secondary";
  }>
) {
  if (!items.length) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }

  const [firstItem, ...restItems] = items;
  if (!firstItem) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }
  const tooltipContent = escapeTooltipContent(items.map((item) => item.label).join("、"));

  return h("div", { class: "flex min-w-0 items-center gap-1" }, [
    h(
      Badge,
      {
        class: "h-6 max-w-28 justify-start truncate rounded-lg px-2 leading-5",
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
            content: tooltipContent,
            contentClass: "max-w-sm",
            contentSide: "top",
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

function renderTierCell(table: TableEntity) {
  const tag = getTierTag(table.tags);
  return tag
    ? h(Badge, { class: "h-6 rounded-lg px-2 leading-5", variant: "outline" }, () => tagLabel(tag))
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

function renderCertificationCell(table: TableEntity) {
  const tag = getTableListCertificationTag(table);
  return tag
    ? h(
        Badge,
        {
          class: "h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white",
          variant: "outline",
        },
        () => tagLabel(tag)
      )
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

function getTableListCertificationTag(table: TableEntity) {
  const certification = table.certification as
    | TableEntity["certification"]
    | TableDetailEntity["certification"];
  if (certification && "tagLabel" in certification) {
    return normalizeTableTagLabel(certification.tagLabel);
  }
  const directCertification = certification as TableEntity["certification"];
  return (
    normalizeTableTagLabel(directCertification) ??
    normalizeTableTagLabel(getCertificationTag(table.tags)) ??
    normalizeTableTagLabel(findLooseCertificationTag(table.tags))
  );
}

function findLooseCertificationTag(tags?: TableEntity["tags"]) {
  return (tags ?? []).find((tag) => {
    const source = tag.source?.toLowerCase();
    if (source === "certification") {
      return true;
    }
    const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();
    return candidate.startsWith("certification.");
  });
}

function renderActionsCell(table: TableEntity) {
  return h(
    "div",
    { class: "flex" },
    h(
      Button,
      {
        class: "p-0",
        disabled: !canEditTableDetails.value || table.deleted,
        onClick: () => openEdit(table),
        variant: "link",
      },
      () => "编辑"
    )
  );
}

function openEdit(table: TableEntity) {
  if (!canEditTableDetails.value || table.deleted) {
    toast.error("当前用户没有编辑数据表详情的权限");
    return;
  }
  activeTable.value = toEditableTable(table);
  editOpen.value = true;
}

function toEditableTable(table: TableEntity): TableDetailEntity {
  const certification = getTableListCertificationTag(table);
  return {
    ...(table as unknown as TableDetailEntity),
    certification: certification ? { tagLabel: certification } : undefined,
  };
}

async function handleTableSaved(table: TableDetailEntity) {
  activeTable.value = table;
  await tablesTable.refresh();
}

function escapeTooltipContent(text: string) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function handleBulkEdit() {
  toast.info("数据表批量编辑页尚未接入");
}

defineExpose({
  refresh: tablesTable.refresh,
});
</script>

<template>
  <section class="flex h-full min-h-0 flex-col gap-4 overflow-hidden">
    <div class="flex shrink-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="relative w-full lg:max-w-sm">
        <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input class="pl-9" placeholder="搜索数据表" v-model="searchTerm" />
      </div>
      <div class="flex shrink-0 flex-wrap items-center gap-3">
        <label class="flex items-center gap-2 text-sm text-muted-foreground cursor-pointer">
          <Switch :disabled="!permissions.ViewAll" :model-value="showDeleted" @update:model-value="(checked) => showDeleted = checked === true" />
          显示已删除
        </label>
        <Button type="button" variant="outline" :disabled="!permissions.EditAll || databaseSchema.deleted" @click="handleBulkEdit">
          <SquarePenIcon class="size-4" />
          批量编辑
        </Button>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden -mb-4">
      <DataTable class="min-h-0 flex-1" fixed-layout :data-table="tablesTable" />
    </div>

    <DatabaseTableEditDialog v-model:open="editOpen" :permissions="tableEditPermissions" :table="activeTable" @saved="handleTableSaved" />
  </section>
</template>
