<template>
  <section class="flex h-full min-h-0 flex-col gap-4 overflow-hidden">
    <div class="flex shrink-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="relative w-full lg:max-w-sm">
        <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input class="pl-9" placeholder="搜索数据库" v-model="searchTerm" />
      </div>
      <div class="flex shrink-0 flex-wrap items-center gap-3">
        <label class="flex items-center gap-2 text-sm text-muted-foreground cursor-pointer">
          <Switch :disabled="!permissions.viewDeleted" :model-value="showDeleted" @update:model-value="(checked) => showDeleted = checked === true" />
          显示已删除
        </label>
        <Button type="button" variant="outline" :disabled="!canBulkEdit" @click="handleBulkEdit">
          <SquarePenIcon class="size-4" />
          批量编辑
        </Button>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden -mb-4">
      <DataTable class="min-h-0 flex-1" fixed-layout :data-table="databasesTable" />
    </div>

    <DatabaseEditDialog v-model:open="editOpen" :database="editingDatabase" :permissions="databaseEditPermissions" @saved="handleDatabaseSaved" />
  </section>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { DatabaseIcon, Loader2Icon, SearchIcon, SquarePenIcon } from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  type DatabaseAssetEntity,
  type DatabaseEntity,
  metadataClient,
  type ServiceEntity,
  type SettingsEntityReference,
  type SettingsTagLabel,
  type SuccessExtra,
} from "@/ontology/api/om";
import { useInlineTagsCell } from "@/ontology/components/om/common/tags-inline-cell";
import DatabaseEditDialog from "../../database-service/database-details/DatabaseEditDialog.vue";
import type { DatabaseDetailPermissions } from "../../database-service/database-details/database-detail-types";
import {
  buildDatabaseSearchQueryFilter,
  DATABASE_ASSET_FIELDS,
  entityReferencesText,
  getCertificationTag,
  getTierTag,
  isAbortError,
  rowKey,
  searchTotal,
  serviceDisplayName,
  stripHtml,
  tagLabel,
} from "../service-detail/service-detail-utils";
import type { ServiceDetailPermissions } from "../service-permissions";

const props = defineProps<{
  permissions: ServiceDetailPermissions;
  service: ServiceEntity;
  /** 嵌入交互形态（连接库右内容区）：行名点击不跳整页，改发 rowActivate 供树内选中 */
  interactive?: boolean;
}>();

const emit = defineEmits<{
  countChange: [count: number];
  rowActivate: [fqn: string];
}>();

const searchTerm = ref("");
const debouncedSearchTerm = ref("");
const showDeleted = ref(false);
const editOpen = ref(false);
const editingDatabase = ref<DatabaseEntity>();
const editingDatabaseKey = ref("");
const cursorsByPage = new Map<number, { after?: string; before?: string }>();
let debounceTimer: ReturnType<typeof setTimeout> | undefined;

const canBulkEdit = computed(() => props.permissions.edit && !props.service.deleted);
const databaseEditPermissions = computed<DatabaseDetailPermissions>(() => ({
  Delete: props.permissions.delete,
  EditAll: props.permissions.edit,
  EditCertification: props.permissions.edit,
  EditCustomFields: props.permissions.edit,
  EditDescription: props.permissions.edit,
  EditDisplayName: props.permissions.edit,
  EditDomain: props.permissions.edit,
  EditGlossaryTerms: props.permissions.edit,
  EditLineage: props.permissions.edit,
  EditOwner: props.permissions.edit,
  EditOwners: props.permissions.edit,
  EditTags: props.permissions.edit,
  EditTier: props.permissions.edit,
  Restore: props.permissions.restore,
  ViewAll: props.permissions.view,
  ViewBasic: props.permissions.view,
  ViewCustomFields: props.permissions.view,
  ViewUsage: props.permissions.view,
}));
const canEditDatabaseDetails = computed(
  () =>
    databaseEditPermissions.value.EditDisplayName ||
    databaseEditPermissions.value.EditDescription ||
    databaseEditPermissions.value.EditOwners ||
    databaseEditPermissions.value.EditTags ||
    databaseEditPermissions.value.EditGlossaryTerms ||
    databaseEditPermissions.value.EditTier ||
    databaseEditPermissions.value.EditCertification ||
    databaseEditPermissions.value.EditDomain
);

const columns: ColumnDef<DatabaseAssetEntity>[] = [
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
    cell: ({ row }) => h("span", { class: "text-sm" }, entityReferencesText(row.original.domains)),
    header: "域",
    id: "domains",
    size: 140,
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
    cell: ({ row }) => renderActionsCell(row.original),
    enableSorting: false,
    header: "操作",
    id: "actions",
    size: 86,
  },
];

const databasesTable = useDataTable<DatabaseAssetEntity>({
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

watch([debouncedSearchTerm, showDeleted], () => {
  cursorsByPage.clear();
  void databasesTable.refresh(true);
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<DatabaseAssetEntity[]>> {
  try {
    if (debouncedSearchTerm.value.trim()) {
      const response =
        await metadataClient.api.settingsServices.searchSettingsEntities<DatabaseAssetEntity>({
          deleted: showDeleted.value,
          from: (page - 1) * page_size,
          limit: page_size,
          query: "",
          queryFilter: buildDatabaseSearchQueryFilter(
            props.service.fullyQualifiedName || props.service.name,
            debouncedSearchTerm.value
          ),
          searchIndex: "database_search_index",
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
    const response = await metadataClient.api.settingsServices.listDatabases({
      after: page > 1 ? cursor?.after : undefined,
      fields: DATABASE_ASSET_FIELDS,
      include: showDeleted.value ? "deleted" : "non-deleted",
      limit: page_size,
      service: props.service.fullyQualifiedName || props.service.name,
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
      toast.error(error instanceof Error ? error.message : "数据库列表加载失败");
    }
    throw error;
  }
}

function renderNameCell(database: DatabaseAssetEntity) {
  const name = serviceDisplayName(database);
  const fqn = database.fullyQualifiedName || database.name;
  const to = `/ontology/database/${encodeURIComponent(fqn)}`;
  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "span",
      {
        class:
          "flex size-7 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [h(DatabaseIcon, { class: "size-3.5" })]
    ),
    h(
      "div",
      { class: "min-w-0 flex-1" },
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
          )
    ),
  ]);
}

function renderDescriptionCell(description?: string) {
  const text = stripHtml(description);
  if (!text) {
    return h("span", { class: "text-sm text-muted-foreground" }, "暂无描述");
  }

  return renderEllipsisText(text, "truncate text-sm text-muted-foreground");
}

function renderOwnersCell(database: DatabaseAssetEntity) {
  return renderCompactBadgeList(referenceBadgeItems(database.owners), "暂无所有者");
}

function renderTagsCell(database: DatabaseAssetEntity) {
  return tagsCell.cell(database, "tags");
}

function renderGlossaryTermsCell(database: DatabaseAssetEntity) {
  return tagsCell.cell(database, "glossary");
}

const tagsCell = useInlineTagsCell({
  canEdit: (kind) =>
    kind === "tags"
      ? databaseEditPermissions.value.EditTags
      : databaseEditPermissions.value.EditGlossaryTerms,
  collection: "databases",
  refresh: () => databasesTable.refresh(),
});

function renderTierCell(database: DatabaseAssetEntity) {
  const tag = getTierTag(database.tags);
  return tag
    ? h(Badge, { class: "h-6 rounded-lg px-2 leading-5", variant: "outline" }, () => tagLabel(tag))
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

function renderCertificationCell(database: DatabaseAssetEntity) {
  const tag = getDatabaseListCertificationTag(database);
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

function renderActionsCell(database: DatabaseAssetEntity) {
  const loading = editingDatabaseKey.value === databaseKey(database);
  return h(
    Button,
    {
      class: "h-8 p-0",
      disabled: loading || !canEditDatabaseDetails.value || database.deleted,
      onClick: () => openEditDatabase(database),
      size: "sm",
      variant: "link",
    },
    () => [loading ? h(Loader2Icon, { class: "size-4 animate-spin" }) : undefined, "编辑"]
  );
}

function renderCompactBadgeList(items: BadgeItem[], emptyText: string) {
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

interface BadgeItem {
  key: string;
  label: string;
  variant: "outline" | "secondary";
}

function referenceBadgeItems(references?: SettingsEntityReference[]): BadgeItem[] {
  return (references ?? []).map((reference) => {
    const label = serviceDisplayName(reference);
    return {
      key: reference.id || reference.fullyQualifiedName || reference.name || label,
      label,
      variant: "secondary",
    };
  });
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

function getDatabaseListCertificationTag(database: DatabaseAssetEntity) {
  const certification = database.certification;
  if (certification && "tagLabel" in certification) {
    return certification.tagLabel;
  }
  return (
    normalizeDatabaseTagLabel(isSettingsTagLabel(certification) ? certification : undefined) ??
    normalizeDatabaseTagLabel(getCertificationTag(database.tags)) ??
    normalizeDatabaseTagLabel(findLooseCertificationTag(database.tags))
  );
}

function isSettingsTagLabel(value: unknown): value is SettingsTagLabel {
  if (!value || typeof value !== "object") {
    return false;
  }
  const record = value as Record<string, unknown>;
  return "tagFQN" in record || "name" in record || "displayName" in record;
}

function normalizeDatabaseTagLabel(tag?: SettingsTagLabel | null) {
  if (!tag) {
    return undefined;
  }
  const tagFQN = tag.tagFQN || tag.name || tag.displayName;
  if (!tagFQN) {
    return undefined;
  }
  return {
    description: tag.description,
    displayName: tag.displayName,
    labelType: tag.labelType,
    name: tag.name,
    source: tag.source,
    state: tag.state,
    style: tag.style,
    tagFQN,
  };
}

function findLooseCertificationTag(tags?: DatabaseAssetEntity["tags"]) {
  return (tags ?? []).find((tag) => {
    const source = tag.source?.toLowerCase();
    if (source === "certification") {
      return true;
    }
    const candidate = (tag.tagFQN || tag.name || tag.displayName || "").toLowerCase();
    return candidate.startsWith("certification.");
  });
}

function databaseKey(database: DatabaseAssetEntity) {
  return database.id || database.fullyQualifiedName || database.name;
}

async function openEditDatabase(database: DatabaseAssetEntity) {
  if (!canEditDatabaseDetails.value || database.deleted) {
    toast.error("当前用户没有编辑数据库详情的权限");
    return;
  }

  const fqn = database.fullyQualifiedName || database.name;
  if (!fqn) {
    toast.error("数据库缺少 fullyQualifiedName，无法编辑");
    return;
  }

  editingDatabaseKey.value = databaseKey(database);
  try {
    editingDatabase.value = await metadataClient.api.database.getDatabaseByFqn(fqn);
    editOpen.value = true;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据库详情加载失败");
  } finally {
    editingDatabaseKey.value = "";
  }
}

async function handleDatabaseSaved(database: DatabaseEntity) {
  editingDatabase.value = database;
  await databasesTable.refresh();
}

function handleBulkEdit() {
  toast.info("数据库资产批量编辑页尚未接入");
}

defineExpose({
  refresh: databasesTable.refresh,
  rowKey,
});
</script>
