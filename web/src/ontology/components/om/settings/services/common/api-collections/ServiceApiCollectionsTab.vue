<template>
  <section class="flex h-full min-h-96 flex-col gap-4 overflow-hidden">
    <div class="flex shrink-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="relative w-full lg:max-w-sm">
        <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input class="pl-9" placeholder="搜索 API Collection" v-model="searchTerm" />
      </div>
      <div class="flex shrink-0 flex-wrap items-center gap-3">
        <label class="flex cursor-pointer items-center gap-2 text-sm text-muted-foreground">
          <Switch :disabled="!permissions.viewDeleted" :model-value="showDeleted" @update:model-value="(checked) => showDeleted = checked === true" />
          显示已删除
        </label>
        <Button type="button" variant="outline" :disabled="refreshing" @click="refresh(true)">
          <Loader2Icon class="size-4 animate-spin" v-if="refreshing" />
          <RefreshCwIcon class="size-4" v-else />
          刷新
        </Button>
      </div>
    </div>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-if="listError">
      <div>
        <AlertTriangleIcon class="mx-auto size-8 text-amber-500" />
        <p class="mt-3 text-sm text-destructive">{{ listError }}</p>
        <Button class="mt-4" type="button" variant="outline" :disabled="refreshing" @click="refresh(true)">
          <Loader2Icon class="size-4 animate-spin" v-if="refreshing" />
          <RefreshCwIcon class="size-4" v-else />
          重试
        </Button>
      </div>
    </div>
    <div class="flex min-h-0 flex-1 flex-col overflow-hidden -mb-4" v-else>
      <DataTable class="min-h-0 flex-1" fixed-layout :data-table="collectionsTable" />
    </div>
  </section>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import {
  AlertTriangleIcon,
  CodeXmlIcon,
  Loader2Icon,
  RefreshCwIcon,
  SearchIcon,
} from "lucide-vue-next";
import { h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  type ApiCollectionEntity,
  metadataClient,
  type ServiceEntity,
  type SettingsEntityReference,
  type SuccessExtra,
} from "@/ontology/api/om";
import { useInlineTagsCell } from "@/ontology/components/om/common/tags-inline-cell";
import {
  API_COLLECTION_FIELDS,
  isAbortError,
  searchTotal,
  serviceDisplayName,
  stripHtml,
  tagLabel,
} from "../service-detail/service-detail-utils";
import type { ServiceDetailPermissions } from "../service-permissions";
import {
  API_COLLECTION_SEARCH_INDEX,
  apiCollectionCertificationTag,
  apiCollectionDisplayName,
  apiCollectionPageTotal,
  apiCollectionRoute,
  apiCollectionSearchFilter,
  apiCollectionTierLabel,
} from "./api-collection-utils";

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
const refreshing = ref(false);
const listError = ref("");
const cursorsByPage = new Map<number, { after?: string; before?: string }>();
let debounceTimer: ReturnType<typeof setTimeout> | undefined;

const columns: ColumnDef<ApiCollectionEntity>[] = [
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
    size: 220,
  },
  {
    cell: ({ row }) => renderReferenceCell(row.original.owners, "暂无所有者"),
    header: "所有者",
    id: "owners",
    size: 150,
  },
  {
    cell: ({ row }) => renderReferenceCell(row.original.domains, "-"),
    header: "域",
    id: "domains",
    size: 150,
  },
  {
    cell: ({ row }) => renderReferenceCell(row.original.dataProducts, "-"),
    header: "数据产品",
    id: "dataProducts",
    size: 160,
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
    cell: ({ row }) =>
      h(Badge, { class: "h-6 rounded-lg px-2 leading-5", variant: "outline" }, () =>
        apiCollectionTierLabel(row.original)
      ),
    header: "分级",
    id: "tier",
    size: 100,
  },
  {
    cell: ({ row }) => renderCertificationCell(row.original),
    header: "认证",
    id: "certification",
    size: 110,
  },
];

const collectionsTable = useDataTable<ApiCollectionEntity>({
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

watch([debouncedSearchTerm, showDeleted], () => {
  cursorsByPage.clear();
  void collectionsTable.refresh(true);
});

async function refresh(firstPage = false) {
  refreshing.value = true;
  try {
    if (firstPage) {
      cursorsByPage.clear();
    }
    await collectionsTable.refresh(firstPage);
  } finally {
    refreshing.value = false;
  }
}

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<ApiCollectionEntity[]>> {
  const serviceFqn = props.service.fullyQualifiedName || props.service.name;
  listError.value = "";

  try {
    if (debouncedSearchTerm.value.trim()) {
      const response =
        await metadataClient.api.settingsServices.searchSettingsEntities<ApiCollectionEntity>({
          deleted: showDeleted.value,
          from: (page - 1) * page_size,
          limit: page_size,
          query: "",
          queryFilter: apiCollectionSearchFilter(serviceFqn, debouncedSearchTerm.value),
          searchIndex: API_COLLECTION_SEARCH_INDEX,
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
    const response = await metadataClient.api.settingsServices.listApiCollections({
      after: page > 1 ? cursor?.after : undefined,
      fields: API_COLLECTION_FIELDS,
      include: showDeleted.value ? "deleted" : "non-deleted",
      limit: page_size,
      service: serviceFqn,
      signal,
    });
    cursorsByPage.set(page + 1, {
      after: response.paging?.after,
      before: response.paging?.before,
    });
    const total = apiCollectionPageTotal(response, page, page_size);
    emit("countChange", total);
    return {
      data: response.data,
      page,
      page_size,
      total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      listError.value = error instanceof Error ? error.message : "API Collection 列表加载失败";
      toast.error(listError.value);
    }
    throw error;
  }
}

function renderNameCell(collection: ApiCollectionEntity) {
  const name = apiCollectionDisplayName(collection);
  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "span",
      {
        class:
          "flex size-7 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [h(CodeXmlIcon, { class: "size-4" })]
    ),
    h("div", { class: "min-w-0 flex-1" }, [
      // 原生元素 children 不能传函数（不会作为插槽调用，文本会渲染为空）
      props.interactive
        ? h(
            "button",
            {
              class:
                "block truncate text-left font-medium group-hover:text-primary hover:underline",
              title: name,
              type: "button",
              onClick: () => emit("rowActivate", collection.fullyQualifiedName || collection.name),
            },
            name
          )
        : h(
            RouterLink,
            {
              class:
                "block truncate text-left font-medium group-hover:text-primary hover:underline",
              title: name,
              to: apiCollectionRoute(collection),
            },
            () => name
          ),
      collection.deleted
        ? h(
            Badge,
            {
              class: "mt-1 h-5 rounded-md px-1.5 text-[11px]",
              variant: "secondary",
            },
            () => "已删除"
          )
        : null,
    ]),
  ]);
}

function renderDescriptionCell(description?: string) {
  const text = stripHtml(description);
  if (!text) {
    return h("span", { class: "text-sm text-muted-foreground" }, "暂无描述");
  }
  return h(
    SmartTooltip,
    {
      class: "block w-full max-w-full min-w-0 truncate text-sm text-muted-foreground",
      content: text,
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () => text
  );
}

function renderReferenceCell(references: SettingsEntityReference[] | undefined, emptyText: string) {
  const items = (references ?? []).map((reference) => ({
    key:
      reference.id ||
      reference.fullyQualifiedName ||
      reference.name ||
      serviceDisplayName(reference),
    label: serviceDisplayName(reference),
  }));
  if (!items.length) {
    return h("span", { class: "text-sm text-muted-foreground" }, emptyText);
  }
  return renderCompactList(items);
}

function renderTagsCell(collection: ApiCollectionEntity) {
  return tagsCell.cell(collection, "tags");
}

function renderGlossaryTermsCell(collection: ApiCollectionEntity) {
  return tagsCell.cell(collection, "glossary");
}

const tagsCell = useInlineTagsCell({
  canEdit: () => props.permissions.edit,
  collection: "apiCollections",
  refresh: () => collectionsTable.refresh(),
});

function renderCertificationCell(collection: ApiCollectionEntity) {
  const certification = apiCollectionCertificationTag(collection);
  return certification
    ? h(
        Badge,
        {
          class: "h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white",
          variant: "outline",
        },
        () => tagLabel(certification)
      )
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

function renderCompactList(items: Array<{ key: string; label: string }>) {
  const first = items[0];
  if (!first) {
    return h("span", { class: "text-sm text-muted-foreground" }, "-");
  }
  const rest = items.slice(1);
  return h("div", { class: "flex min-w-0 items-center gap-1" }, [
    h(
      Badge,
      {
        class: "max-w-32 justify-start truncate rounded-lg px-2 leading-5",
        variant: "secondary",
      },
      () => first.label
    ),
    rest.length
      ? h(
          Badge,
          {
            class: "h-6 shrink-0 rounded-lg px-2 leading-5 text-muted-foreground",
            variant: "outline",
          },
          () => `+${rest.length}`
        )
      : null,
  ]);
}

void [
  AlertTriangleIcon,
  DataTable,
  SmartTooltip,
  Button,
  Input,
  listError,
  Loader2Icon,
  RefreshCwIcon,
  SearchIcon,
  Switch,
  refresh,
];
</script>
