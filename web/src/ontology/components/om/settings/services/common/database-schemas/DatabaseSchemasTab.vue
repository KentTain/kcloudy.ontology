<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { GitBranchIcon, SearchIcon, SquarePenIcon } from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  type DatabaseEntity,
  type DatabaseSchemaEntity,
  metadataClient,
  type SettingsEntityReference,
  type SuccessExtra,
} from "@/ontology/api/om";
import { useInlineTagsCell } from "@/ontology/components/om/common/tags-inline-cell";
import type { DatabaseDetailPermissions } from "../../database-service/database-details/database-detail-types";
import {
  buildSchemaQueryFilter,
  databaseDisplayName,
  getTierTag,
  isAbortError,
  searchTotal,
  stripHtml,
  tagLabel,
} from "../../database-service/database-details/database-detail-types";
import DatabaseSchemaEditDialog from "../../database-service/database-schema-details/DatabaseSchemaEditDialog.vue";
import type { DatabaseSchemaDetailPermissions } from "../../database-service/database-schema-details/database-schema-detail-types";
import { getDatabaseSchemaCertificationTag } from "../../database-service/database-schema-details/database-schema-detail-types";

const props = defineProps<{
  database: DatabaseEntity;
  permissions: DatabaseDetailPermissions;
  /** 嵌入交互形态（连接库右内容区）：行名点击不跳整页，改发 rowActivate 供树内选中 */
  interactive?: boolean;
}>();

const emit = defineEmits<{
  countChange: [count: number];
  rowActivate: [fqn: string];
}>();

const DATABASE_SCHEMA_FIELDS = "owners,tags,domains,dataProducts,certification,usageSummary";
const DATABASE_SCHEMA_FIELDS_WITHOUT_USAGE = "owners,tags,domains,dataProducts,certification";

const searchTerm = ref("");
const debouncedSearchTerm = ref("");
const showDeleted = ref(false);
const editOpen = ref(false);
const editingSchema = ref<DatabaseSchemaEntity>();
const cursorsByPage = new Map<number, { after?: string; before?: string }>();
let debounceTimer: ReturnType<typeof setTimeout> | undefined;

const columns: ColumnDef<DatabaseSchemaEntity>[] = [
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
    cell: ({ row }) =>
      renderOverflowBadgeCell(referenceBadgeItems(row.original.owners), "暂无所有者"),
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
    cell: ({ row }) => renderGlossaryTermsCell(row.original),
    header: "术语",
    id: "glossaryTerms",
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
    cell: ({ row }) => renderUsageCell(row.original),
    header: "使用率",
    id: "usage",
    size: 100,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 90,
  },
];

const schemasTable = useDataTable<DatabaseSchemaEntity>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  columnVisibility: () => ({
    usage: props.permissions.ViewUsage,
  }),
  remoteFetchFn: fetchRows,
});

const schemaEditPermissions = computed<DatabaseSchemaDetailPermissions>(() => ({
  Delete: props.permissions.Delete,
  EditAll: props.permissions.EditAll,
  EditCertification: props.permissions.EditCertification,
  EditLineage: props.permissions.EditLineage,
  EditCustomFields: props.permissions.EditCustomFields,
  EditDescription: props.permissions.EditDescription,
  EditDisplayName: props.permissions.EditDisplayName,
  EditDomain: props.permissions.EditDomain,
  EditGlossaryTerms: props.permissions.EditGlossaryTerms,
  EditOwner: props.permissions.EditOwner,
  EditOwners: props.permissions.EditOwners,
  EditTags: props.permissions.EditTags,
  EditTier: props.permissions.EditTier,
  Restore: props.permissions.Restore,
  ViewAll: props.permissions.ViewAll,
  ViewBasic: props.permissions.ViewBasic,
  ViewCustomFields: props.permissions.ViewCustomFields,
  ViewUsage: props.permissions.ViewUsage,
}));

const canEditSchemaDetails = computed(
  () =>
    props.permissions.EditDisplayName ||
    props.permissions.EditDescription ||
    props.permissions.EditOwners ||
    props.permissions.EditTags ||
    props.permissions.EditGlossaryTerms ||
    props.permissions.EditTier ||
    props.permissions.EditCertification ||
    props.permissions.EditDomain
);

watch(searchTerm, (value) => {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
  debounceTimer = setTimeout(() => {
    debouncedSearchTerm.value = value;
  }, 500);
});

watch(
  [
    debouncedSearchTerm,
    showDeleted,
    () => props.database.fullyQualifiedName,
    () => props.permissions.ViewUsage,
  ],
  () => {
    cursorsByPage.clear();
    void schemasTable.refresh(true);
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
}): Promise<SuccessExtra<DatabaseSchemaEntity[]>> {
  const databaseFqn = props.database.fullyQualifiedName || props.database.name;
  try {
    if (debouncedSearchTerm.value.trim()) {
      const response = await metadataClient.api.database.searchDatabaseSchemas({
        deleted: showDeleted.value,
        from: (page - 1) * page_size,
        limit: page_size,
        query: "",
        queryFilter: buildSchemaQueryFilter(databaseFqn, debouncedSearchTerm.value),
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
    const response = await metadataClient.api.database.listDatabaseSchemas({
      after: page > 1 ? cursor?.after : undefined,
      database: databaseFqn,
      fields: props.permissions.ViewUsage
        ? DATABASE_SCHEMA_FIELDS
        : DATABASE_SCHEMA_FIELDS_WITHOUT_USAGE,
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
      toast.error(error instanceof Error ? error.message : "数据库结构列表加载失败");
    }
    throw error;
  }
}

function renderNameCell(schema: DatabaseSchemaEntity) {
  const name = databaseDisplayName(schema);
  const fqn = schema.fullyQualifiedName || schema.name;
  const to = `/ontology/database-schema/${encodeURIComponent(fqn)}`;
  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "span",
      {
        class:
          "flex size-7 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [h(GitBranchIcon, { class: "size-3.5" })]
    ),
    h("div", { class: "min-w-0 flex-1 space-y-0.5" }, [
      // 原生元素 children 不能传函数（不会作为插槽调用，文本会渲染为空）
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
              to,
            },
            () => name
          ),
      schema.name !== name
        ? h("p", { class: "truncate text-xs text-muted-foreground" }, schema.name)
        : undefined,
    ]),
  ]);
}

function renderDescriptionCell(description?: string) {
  const text = stripHtml(description);
  if (!text) {
    return h("span", { class: "text-sm text-muted-foreground" }, "暂无描述");
  }

  return renderEllipsisText(text, "truncate text-sm text-muted-foreground");
}

function renderTagsCell(schema: DatabaseSchemaEntity) {
  return tagsCell.cell(schema, "tags");
}

function renderGlossaryTermsCell(schema: DatabaseSchemaEntity) {
  return tagsCell.cell(schema, "glossary");
}

const tagsCell = useInlineTagsCell({
  canEdit: (kind) =>
    kind === "tags" ? props.permissions.EditTags : props.permissions.EditGlossaryTerms,
  collection: "databaseSchemas",
  refresh: () => schemasTable.refresh(),
});

function renderTierCell(schema: DatabaseSchemaEntity) {
  const tag = getTierTag(schema.tags);
  return tag
    ? h(Badge, { class: "h-6 rounded-lg px-2 leading-5", variant: "outline" }, () => tagLabel(tag))
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

function renderCertificationCell(schema: DatabaseSchemaEntity) {
  const tag = getDatabaseSchemaCertificationTag(schema);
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

function renderUsageCell(schema: DatabaseSchemaEntity) {
  const rank = schema.usageSummary?.weeklyStats?.percentileRank;
  return h("span", { class: "text-sm" }, typeof rank === "number" ? `${Math.round(rank)}%` : "-");
}

function renderActionsCell(schema: DatabaseSchemaEntity) {
  return h(
    Button,
    {
      class: "h-8 p-0",
      disabled: !canEditSchemaDetails.value || schema.deleted,
      onClick: () => openEditSchema(schema),
      size: "sm",
      variant: "link",
    },
    () => ["编辑"]
  );
}

function renderOverflowBadgeCell(items: BadgeItem[], emptyText: string) {
  if (!items.length) {
    return h("span", { class: "text-sm text-muted-foreground" }, emptyText);
  }

  const firstItem = items[0];
  if (!firstItem) {
    return h("span", { class: "text-sm text-muted-foreground" }, emptyText);
  }
  const restItems = items.slice(1);
  const tooltipContent = escapeTooltipContent(items.map((item) => item.label).join("、"));

  return h("div", { class: "flex min-w-0 items-center gap-1" }, [
    h(
      Badge,
      {
        class: "h-6 max-w-28 justify-start truncate rounded-lg px-2 leading-5",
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

interface BadgeItem {
  key: string;
  label: string;
  variant: "default" | "destructive" | "outline" | "secondary";
}

function referenceBadgeItems(references?: SettingsEntityReference[]): BadgeItem[] {
  return (references ?? []).map((reference) => ({
    key:
      reference.id ||
      reference.fullyQualifiedName ||
      reference.name ||
      databaseDisplayName(reference),
    label: databaseDisplayName(reference),
    variant: "secondary",
  }));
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

function openEditSchema(schema: DatabaseSchemaEntity) {
  if (!canEditSchemaDetails.value || schema.deleted) {
    return;
  }
  editingSchema.value = schema;
  editOpen.value = true;
}

function onSchemaSaved() {
  void schemasTable.refresh();
}

function handleBulkEdit() {
  toast.info("数据库结构批量编辑页尚未接入");
}

defineExpose({
  refresh: schemasTable.refresh,
});
</script>

<template>
  <section class="flex h-full min-h-0 flex-col gap-4 overflow-hidden">
    <div class="flex shrink-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="relative w-full lg:max-w-sm">
        <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input class="pl-9" placeholder="搜索数据库结构" v-model="searchTerm" />
      </div>
      <div class="flex shrink-0 flex-wrap items-center gap-3">
        <label class="flex items-center gap-2 text-sm text-muted-foreground cursor-pointer">
          <Switch :disabled="!permissions.ViewAll" :model-value="showDeleted" @update:model-value="(checked) => showDeleted = checked === true" />
          显示已删除
        </label>
        <Button type="button" variant="outline" :disabled="!permissions.EditAll || database.deleted" @click="handleBulkEdit">
          <SquarePenIcon class="size-4" />
          批量编辑
        </Button>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden -mb-4">
      <DataTable class="min-h-0 flex-1" fixed-layout :data-table="schemasTable" />
    </div>

    <DatabaseSchemaEditDialog v-model:open="editOpen" :database-schema="editingSchema" :permissions="schemaEditPermissions" @saved="onSchemaSaved" />
  </section>
</template>
