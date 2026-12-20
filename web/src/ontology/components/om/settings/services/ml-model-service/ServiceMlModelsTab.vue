<template>
  <section class="flex h-full min-h-96 flex-col gap-4 overflow-hidden">
    <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
      <DataTable class="min-h-0 flex-1" :data-table="mlmodelsTable" :fixed-layout="true" />
    </div>
  </section>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import {
  metadataClient,
  type ServiceEntity,
  type SuccessExtra,
} from "@/ontology/api/om";
import {
  buildServiceAssetSearchQueryFilter,
  searchTotal,
  serviceDisplayName,
  stripHtml,
} from "../common/service-detail/service-detail-utils";
import type { ServiceDetailPermissions } from "../common/service-permissions";

interface MlModelRow {
  algorithm?: string;
  deleted?: boolean;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  name: string;
}

const props = withDefaults(
  defineProps<{
    /** 嵌入交互形态（连接库右内容区）：行名点击不跳整页，改发 rowActivate 供树内选中 */
    interactive?: boolean;
    permissions: ServiceDetailPermissions;
    searchIndex: string;
    service: ServiceEntity;
  }>(),
  {
    interactive: false,
  }
);

const emit = defineEmits<{
  countChange: [count: number];
  rowActivate: [fqn: string];
}>();

const serviceFqn = () => props.service.fullyQualifiedName || props.service.name;

function renderNameCell(model: MlModelRow) {
  const name = serviceDisplayName(model);
  const fqn = model.fullyQualifiedName || model.name;
  return props.interactive
    ? h(
        "button",
        {
          class: "block max-w-full truncate text-left font-medium hover:underline",
          title: name,
          type: "button",
          onClick: () => {
            if (fqn) {
              emit("rowActivate", fqn);
            }
          },
        },
        name
      )
    : fqn
      ? h(
          RouterLink,
          {
            class: "block max-w-full truncate font-medium hover:underline",
            title: name,
            to: `/ontology/mlmodels/${encodeURIComponent(fqn)}`,
          },
          () => name
        )
      : h("span", { class: "truncate font-medium" }, name);
}

const columns: ColumnDef<MlModelRow>[] = [
  {
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    id: "name",
    size: 220,
  },
  {
    cell: ({ row }) =>
      h(
        "span",
        { class: "truncate text-sm text-muted-foreground" },
        row.original.algorithm || "-"
      ),
    header: "算法",
    id: "algorithm",
    size: 140,
  },
  {
    cell: ({ row }) =>
      h(SmartTooltip, { content: stripHtml(row.original.description) }, () =>
        h("span", { class: "truncate text-sm text-muted-foreground" }, stripHtml(row.original.description) || "-")
      ),
    header: "描述",
    id: "description",
    size: 300,
  },
];

const mlmodelsTable = useDataTable<MlModelRow>({
  columns,
  remoteFetchFn: fetchRows,
});

watch(
  serviceFqn,
  () => {
    void mlmodelsTable.refresh(true);
  },
  { immediate: true }
);

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<MlModelRow[]>> {
  const response = await metadataClient.api.settingsServices.searchSettingsEntities<MlModelRow>({
    deleted: false,
    from: (page - 1) * page_size,
    limit: page_size,
    query: "",
    queryFilter: buildServiceAssetSearchQueryFilter(serviceFqn(), ""),
    searchIndex: props.searchIndex,
    signal,
    trackTotalHits: true,
  });
  const rows = response.hits.hits.map((hit) => hit._source as MlModelRow);
  emit("countChange", searchTotal(response.hits.total));
  return {
    data: rows,
    page,
    page_size,
    total: searchTotal(response.hits.total),
  };
}
</script>
