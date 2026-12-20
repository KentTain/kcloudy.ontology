<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { BracesIcon, SearchIcon } from "lucide-vue-next";
import { h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, useDataTable } from "@/components";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  type DatabaseSchemaEntity,
  metadataClient,
  type StoredProcedureEntity,
  type SuccessExtra,
} from "@/ontology/api/om";
import { useInlineTagsCell } from "@/ontology/components/om/common/tags-inline-cell";
import type { DatabaseSchemaDetailPermissions } from "../../database-service/database-schema-details/database-schema-detail-types";
import {
  buildDatabaseSchemaAssetQueryFilter,
  databaseSchemaDisplayName,
  isAbortError,
  searchTotal,
  storedProcedureDetailPath,
  stripHtml,
} from "../../database-service/database-schema-details/database-schema-detail-types";

const props = defineProps<{
  databaseSchema: DatabaseSchemaEntity;
  permissions: DatabaseSchemaDetailPermissions;
}>();

const emit = defineEmits<{
  countChange: [count: number];
}>();

const STORED_PROCEDURE_FIELDS = "databaseSchema,tags";

const searchTerm = ref("");
const debouncedSearchTerm = ref("");
const showDeleted = ref(false);
const cursorsByPage = new Map<number, { after?: string; before?: string }>();
let debounceTimer: ReturnType<typeof setTimeout> | undefined;

const columns: ColumnDef<StoredProcedureEntity>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 220,
  },
  {
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    id: "description",
    size: 340,
  },
  {
    cell: ({ row }) => tagsCell.cell(row.original, "tags"),
    header: "标签",
    id: "tags",
    size: 200,
  },
  {
    cell: ({ row }) => tagsCell.cell(row.original, "glossary"),
    header: "术语",
    id: "glossaryTerms",
    size: 200,
  },
];

const tagsCell = useInlineTagsCell({
  canEdit: (kind) =>
    kind === "tags" ? props.permissions.EditTags : props.permissions.EditGlossaryTerms,
  collection: "storedProcedures",
  refresh: () => storedProceduresTable.refresh(),
});

const storedProceduresTable = useDataTable<StoredProcedureEntity>({
  columns,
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
  void storedProceduresTable.refresh(true);
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<StoredProcedureEntity[]>> {
  const schemaFqn = props.databaseSchema.fullyQualifiedName || props.databaseSchema.name;
  try {
    if (debouncedSearchTerm.value.trim()) {
      const response = await metadataClient.api.database.searchStoredProcedures({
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
    const response = await metadataClient.api.database.listStoredProcedures({
      after: page > 1 ? cursor?.after : undefined,
      databaseSchema: schemaFqn,
      fields: STORED_PROCEDURE_FIELDS,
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
      toast.error(error instanceof Error ? error.message : "存储过程列表加载失败");
    }
    throw error;
  }
}

function renderNameCell(procedure: StoredProcedureEntity) {
  const name = databaseSchemaDisplayName(procedure);
  const fqn = procedure.fullyQualifiedName || procedure.name;
  return h("div", { class: "flex min-h-8 min-w-0 items-center gap-3" }, [
    h(
      "span",
      {
        class:
          "flex size-8 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [h(BracesIcon, { class: "size-4" })]
    ),
    h("div", { class: "min-w-0 flex-1 space-y-0.5" }, [
      h(
        RouterLink,
        {
          class: "block truncate text-left font-medium group-hover:text-primary hover:underline",
          title: name,
          to: storedProcedureDetailPath(fqn),
        },
        () => name
      ),
      procedure.name !== name
        ? h("p", { class: "truncate text-xs text-muted-foreground", title: fqn }, procedure.name)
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

defineExpose({
  refresh: storedProceduresTable.refresh,
});
</script>

<template>
  <section class="flex h-full min-h-0 flex-col gap-4 overflow-hidden">
    <div class="flex shrink-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="relative w-full lg:max-w-sm">
        <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input class="pl-9" placeholder="搜索存储过程" v-model="searchTerm" />
      </div>
      <label class="flex shrink-0 items-center gap-2 text-sm text-muted-foreground cursor-pointer">
        <Switch :disabled="!permissions.ViewAll" :model-value="showDeleted" @update:model-value="(checked) => showDeleted = checked === true" />
        显示已删除
      </label>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden -mb-4">
      <DataTable class="min-h-0 flex-1" fixed-layout :data-table="storedProceduresTable" />
    </div>
  </section>
</template>
