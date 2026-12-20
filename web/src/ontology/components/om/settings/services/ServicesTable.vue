<template>
  <section class="flex min-h-0 flex-1 flex-col gap-4 overflow-hidden">
    <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-start md:justify-between">
      <div class="min-w-0">
        <!-- <h2 class="text-sm font-semibold">{{ category.title }}</h2> -->
        <p class="mt-1 max-w-3xl text-sm text-muted-foreground">{{ category.description }}</p>
      </div>
    </header>

    <div class="flex shrink-0 flex-col gap-3 bg-muted/10 lg:flex-row lg:items-center lg:justify-between">
      <div class="flex min-w-0 flex-1 flex-col gap-3 md:flex-row md:items-center">
        <div class="relative w-full md:max-w-sm">
          <SearchIcon class="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input class="pl-9" placeholder="搜索名称或显示名称" v-model="searchTerm" />
        </div>
      </div>
      <label class="flex shrink-0 items-center gap-2 text-sm text-muted-foreground cursor-pointer">
        <Switch :disabled="!permissions.viewDeleted" :model-value="showDeleted" @update:model-value="(checked) => showDeleted = checked === true" />
        显示已删除
      </label>
      <Button type="button" v-if="permissions.create" @click="addDialogOpen = true">
        <PlusIcon class="size-4" />
        添加新服务
      </Button>
    </div>

    <div class="flex min-h-0 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-if="!permissions.view">
      <div>
        <ShieldAlertIcon class="mx-auto size-8 text-muted-foreground" />
        <h3 class="mt-3 text-sm font-medium">无查看权限</h3>
        <p class="mt-1 text-sm text-muted-foreground">当前用户没有查看该服务类别的权限。</p>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden" v-else>
      <DataTable class="min-h-0 flex-1" fixed-layout :data-table="servicesTable" />
    </div>

    <AddServiceDialog
      v-if="category.serviceCategory"
      v-model:open="addDialogOpen"
      :current-service-category="category.serviceCategory"
      @success="refresh(true)" />
  </section>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { type LucideIcon, PlusIcon, SearchIcon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  metadataClient,
  type ServiceCategory,
  type ServiceEntity,
  type SuccessExtra,
} from "@/ontology/api/om";
import ConnectorStatusBadge from "@/ontology/components/catalog/ConnectorStatusBadge.vue";
import { useInlineTagsCell } from "@/ontology/components/om/common/tags-inline-cell";
import { getServiceIconSrc } from "@/ontology/components/om/service-icon-utils";
import AddServiceDialog from "./AddServiceDialog.vue";
import {
  buildServiceQueryFilter,
  ownerNames,
  type ServiceCategoryOption,
  type ServicePermissions,
  serviceDisplayName,
  serviceSubtitle,
  serviceTypeOptions,
} from "./services-options";
import { connectorNameForServiceType, useConnectorLedger } from "./use-connector-ledger";

const props = defineProps<{
  category: ServiceCategoryOption & { serviceCategory: ServiceCategory };
  permissions: ServicePermissions;
}>();

const { connectors: ledgerConnectors } = useConnectorLedger();

interface SelectOption {
  label: string;
  value: string;
}

const searchTerm = ref("");
const selectedServiceTypes = ref<string[]>([]);
const showDeleted = ref(false);
const addDialogOpen = ref(false);
const cursorsByPage = new Map<number, { after?: string; before?: string }>();

computed<SelectOption[]>(() =>
  serviceTypeOptions(props.category.serviceCategory).map((option) => ({
    label: option.label,
    value: option.value,
  }))
);

const columns: ColumnDef<ServiceEntity>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original, props.category),
    header: "名称",
    size: 160,
  },
  {
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    id: "description",
    size: 200,
  },
  {
    cell: ({ row }) => renderServiceTypeCell(row.original.serviceType),
    header: "类型",
    id: "serviceType",
    size: 120,
  },
  {
    cell: ({ row }) => h("span", { class: "text-sm" }, ownerNames(row.original.owners) || "-"),
    header: "负责人",
    id: "owners",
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
];

const servicesTable = useDataTable<ServiceEntity>({
  columns,
  enabled: () => props.permissions.view,
  remoteFetchFn: fetchRows,
});

watch(
  [() => props.category.serviceCategory, searchTerm, selectedServiceTypes, showDeleted],
  () => {
    cursorsByPage.clear();
    void servicesTable.refresh(true);
  },
  { deep: true }
);

defineExpose({
  refresh,
});

async function refresh(firstPage = false) {
  await servicesTable.refresh(firstPage);
}

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<ServiceEntity[]>> {
  const queryFilter = buildServiceQueryFilter(searchTerm.value, selectedServiceTypes.value);

  try {
    if (queryFilter) {
      const response = await metadataClient.api.settingsServices.searchServices({
        deleted: showDeleted.value,
        from: (page - 1) * page_size,
        limit: page_size,
        queryFilter,
        searchIndex: props.category.searchIndex,
        signal,
      });
      const total = searchTotal(response.hits.total);
      return {
        data: response.hits.hits.map((hit) => hit._source),
        page,
        page_size,
        total,
      };
    }

    const cursor = cursorsByPage.get(page);
    const response = await metadataClient.api.settingsServices.listServices({
      after: page > 1 ? cursor?.after : undefined,
      fields: "owners,tags",
      include: showDeleted.value ? "deleted" : "non-deleted",
      limit: page_size,
      serviceCategory: props.category.serviceCategory,
      signal,
    });

    cursorsByPage.set(page + 1, {
      after: response.paging?.after,
      before: response.paging?.before,
    });

    return {
      data: filterInternalServices(response.data),
      page,
      page_size,
      total:
        response.paging?.total ??
        (page - 1) * page_size + response.data.length + (response.paging?.after ? page_size : 0),
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "服务列表加载失败");
    }
    throw error;
  }
}

function filterInternalServices(services: ServiceEntity[]) {
  if (props.category.serviceCategory !== "metadataServices") {
    return services;
  }

  return services.filter((service) => service.fullyQualifiedName !== "OpenMetadata");
}

function searchTotal(total: number | { value?: number } | undefined) {
  if (typeof total === "number") {
    return total;
  }

  return total?.value ?? 0;
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

function renderNameCell(
  service: ServiceEntity,
  category: ServiceCategoryOption & { serviceCategory: ServiceCategory }
) {
  const name = serviceDisplayName(service);
  serviceSubtitle(service);
  const iconSrc = getServiceIconSrc(service.serviceType);
  const to = `/ontology/connections?type=${encodeURIComponent(category.tab)}&node=${encodeURIComponent(`service::${service.fullyQualifiedName || service.name}`)}`;

  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    iconSrc
      ? h("img", { alt: "", class: "size-5 shrink-0 rounded", src: iconSrc })
      : h(category.icon as LucideIcon, {
          class: "size-7 shrink-0 rounded bg-muted p-1.5 text-muted-foreground",
        }),
    h("div", { class: "min-w-0" }, [
      h(
        RouterLink,
        {
          class: "block truncate font-medium hover:underline",
          title: name,
          to,
        },
        () => name
      ),
    ]),
  ]);
}

function renderDescriptionCell(description?: string) {
  const text = description?.trim();

  if (!text) {
    return h("span", { class: "text-sm text-muted-foreground" }, "暂无描述");
  }

  return h(
    SmartTooltip,
    {
      class: "block w-full max-w-full min-w-0 truncate text-sm text-muted-foreground",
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

function renderServiceTypeCell(serviceType?: string) {
  return serviceType
    ? h("div", { class: "flex min-w-0 items-center gap-1.5" }, [
        h(
          Badge,
          { class: "h-6 px-2 leading-5 rounded-lg", variant: "secondary" },
          () => serviceType
        ),
        serviceType.startsWith("Custom")
          ? undefined
          : h(ConnectorStatusBadge, {
              connector: connectorNameForServiceType(serviceType),
              connectors: ledgerConnectors.value,
            }),
      ])
    : h("span", { class: "text-sm text-muted-foreground" }, "-");
}

function renderTagsCell(service: ServiceEntity) {
  return tagsCell.cell(service, "tags");
}

function renderGlossaryTermsCell(service: ServiceEntity) {
  return tagsCell.cell(service, "glossary");
}

const tagsCell = useInlineTagsCell({
  canEdit: () => props.permissions.edit,
  // 服务走 /services/{category}/{id} PATCH 专用通道，非资产工厂 JSON Patch
  refresh: () => servicesTable.refresh(),
  saveTags: (row, _kind, nextTags) => {
    if (!row.id) {
      return Promise.reject(new Error("服务缺少 id，无法保存"));
    }
    return metadataClient.api.settingsServices.patchService(
      props.category.serviceCategory,
      row.id,
      [{ op: "add", path: "/tags", value: nextTags }]
    );
  },
});
</script>
