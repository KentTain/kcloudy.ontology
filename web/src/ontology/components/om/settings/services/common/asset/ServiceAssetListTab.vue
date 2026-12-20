<template>
  <section class="flex h-full min-h-96 flex-col gap-4 overflow-hidden">
    <template v-if="searchIndex">
      <div class="flex shrink-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div class="relative w-full lg:max-w-sm">
          <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input class="pl-9" :placeholder="`搜索${assetLabel}`" v-model="searchTerm" />
        </div>
        <label class="flex shrink-0 items-center gap-2 text-sm text-muted-foreground cursor-pointer">
          <Switch :disabled="!permissions.viewDeleted" :model-value="showDeleted" @update:model-value="(checked) => showDeleted = checked === true" />
          显示已删除
        </label>
      </div>

      <div class="flex min-h-0 flex-1 flex-col overflow-hidden -mb-4">
        <DataTable class="min-h-0 flex-1" fixed-layout :data-table="assetsTable" />
      </div>
    </template>

    <div class="flex min-h-80 flex-1 items-center justify-center rounded-lg border border-dashed p-8 text-center" v-else>
      <div>
        <BoxIcon class="mx-auto size-8 text-muted-foreground" />
        <p class="mt-3 text-sm text-muted-foreground">{{ emptyText || `${assetLabel}资产面待接入` }}</p>
      </div>
    </div>
  </section>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { BoxIcon, SearchIcon } from "lucide-vue-next";
import type { Component } from "vue";
import { h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  metadataClient,
  type ServiceEntity,
  type SettingsEntityReference,
  type SettingsTagLabel,
  type SuccessExtra,
} from "@/ontology/api/om";
import { useInlineTagsCell } from "@/ontology/components/om/common/tags-inline-cell";
import { getEntityDetailConfig } from "@/ontology/config/entityDetailRegistry";
import {
  buildServiceAssetSearchQueryFilter,
  entityReferencesText,
  isAbortError,
  searchTotal,
  serviceDisplayName,
  stripHtml,
} from "../service-detail/service-detail-utils";
import type { ServiceDetailPermissions } from "../service-permissions";

interface ServiceAssetRow {
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: SettingsEntityReference[];
  fullyQualifiedName?: string;
  name: string;
  owners?: SettingsEntityReference[];
  tags?: SettingsTagLabel[];
}

const props = withDefaults(
  defineProps<{
    assetLabel: string;
    emptyText?: string;
    entityType: string;
    icon?: Component;
    permissions: ServiceDetailPermissions;
    searchIndex: string;
    service: ServiceEntity;
    /** 嵌入交互形态（连接库右内容区）：行名点击不跳整页，改发 rowActivate 供树内选中 */
    interactive?: boolean;
  }>(),
  {
    icon: undefined,
    emptyText: undefined,
  }
);

const emit = defineEmits<{
  countChange: [count: number];
  rowActivate: [fqn: string];
}>();

const searchTerm = ref("");
const debouncedSearchTerm = ref("");
const showDeleted = ref(false);
let debounceTimer: ReturnType<typeof setTimeout> | undefined;

const columns: ColumnDef<ServiceAssetRow>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 180,
  },
  {
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    id: "description",
    size: 200,
  },
  {
    cell: ({ row }) => renderBadgeListCell(referenceBadgeItems(row.original.owners), "暂无所有者"),
    header: "所有者",
    id: "owners",
    size: 140,
  },
  {
    cell: ({ row }) => h("span", { class: "text-sm" }, entityReferencesText(row.original.domains)),
    header: "域",
    id: "domains",
    size: 140,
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
  canEdit: () => props.permissions.edit,
  collection: getEntityDetailConfig(props.entityType)?.collection,
  refresh: () => assetsTable.refresh(),
});

const assetsTable = useDataTable<ServiceAssetRow>({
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
  void assetsTable.refresh(true);
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<ServiceAssetRow[]>> {
  try {
    const response =
      await metadataClient.api.settingsServices.searchSettingsEntities<ServiceAssetRow>({
        deleted: showDeleted.value,
        from: (page - 1) * page_size,
        limit: page_size,
        query: debouncedSearchTerm.value,
        queryFilter: buildServiceAssetSearchQueryFilter(
          props.service.fullyQualifiedName || props.service.name,
          debouncedSearchTerm.value
        ),
        searchIndex: props.searchIndex,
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
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : `${props.assetLabel}列表加载失败`);
    }
    throw error;
  }
}

function renderNameCell(asset: ServiceAssetRow) {
  const name = serviceDisplayName(asset);
  const to = `/ontology/entities/${props.entityType}/${encodeURIComponent(asset.fullyQualifiedName || asset.name)}`;
  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "span",
      {
        class:
          "flex size-7 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [props.icon ? h(props.icon, { class: "size-3.5" }) : null]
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
                "block truncate text-left font-medium group-hover:text-primary hover:underline",
              title: name,
              type: "button",
              onClick: () => emit("rowActivate", asset.fullyQualifiedName || asset.name),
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

interface BadgeItem {
  key: string;
  label: string;
  variant: "outline" | "secondary";
}

function renderBadgeListCell(items: BadgeItem[], emptyText: string) {
  if (!items.length) {
    return h("span", { class: "text-sm text-muted-foreground" }, emptyText);
  }

  const firstItem = items[0];
  if (!firstItem) {
    return h("span", { class: "text-sm text-muted-foreground" }, emptyText);
  }
  const restItems = items.slice(1);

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
          Badge,
          {
            class: "h-6 cursor-default rounded-lg px-2 leading-5 text-muted-foreground",
            variant: "secondary",
          },
          () => `+${restItems.length}`
        )
      : undefined,
  ]);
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

defineExpose({
  refresh: assetsTable.refresh,
});
</script>
