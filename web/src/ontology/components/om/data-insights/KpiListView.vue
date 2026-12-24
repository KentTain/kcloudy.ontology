<template>
  <div class="space-y-4">
    <KpiTrendCard :date-range="dateRange" :kpis="kpis" :refresh-key="refreshKey" @add="openAddKpi" @refresh="refreshAll" />
    <!-- fixed-layout  -->
    <DataTable fixed-layout :data-table="tableState" />

    <AddKpiDialog v-model:open="editOpen" :kpi="editingKpi" :kpis="kpis" @saved="handleSaved" />
  </div>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import { h, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { type Kpi, KpiTargetType, metadataClient, type SuccessExtra } from "@/ontology/api/om";
import type { InsightDateRange } from "@/ontology/composables/use-data-insights";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import AddKpiDialog from "./AddKpiDialog.vue";
import { formatDate, formatNumber, formatPercent, kpiDisplayName } from "./data-insights-utils";
import KpiTrendCard from "./KpiTrendCard.vue";

const props = defineProps<{
  dateRange: InsightDateRange;
  kpis: Kpi[];
  openAddKpi: () => void;
  refreshAll: () => Promise<void>;
  refreshKey: number;
}>();

const messageBox = useMessageBox();
const editingKpi = ref<Kpi>();
const editOpen = ref(false);
const afterCursorByPage = ref<Record<number, string | undefined>>({});

function targetValue(kpi: Kpi) {
  return kpi.metricType === KpiTargetType.Percentage
    ? formatPercent(kpi.targetValue)
    : formatNumber(kpi.targetValue);
}

function openEdit(kpi: Kpi) {
  editingKpi.value = kpi;
  editOpen.value = true;
}

const columns: ColumnDef<Kpi>[] = [
  {
    cell: ({ row }) =>
      h("div", { class: "min-w-0" }, [
        h(
          "button",
          {
            class: "block max-w-full truncate text-left font-medium text-primary hover:underline",
            onClick: () => openEdit(row.original),
            type: "button",
          },
          kpiDisplayName(row.original)
        ),
        h("div", { class: "mt-0.5 truncate text-xs text-muted-foreground" }, row.original.name),
      ]),
    header: "名称",
    id: "name",
    size: 220,
  },
  {
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    id: "description",
    size: 260,
  },
  {
    cell: ({ row }) => formatDate(row.original.startDate),
    header: "开始日期",
    id: "startDate",
    size: 120,
  },
  {
    cell: ({ row }) => formatDate(row.original.endDate),
    header: "结束日期",
    id: "endDate",
    size: 120,
  },
  {
    cell: ({ row }) => targetValue(row.original),
    header: "目标",
    id: "targetValue",
    size: 100,
  },
  {
    cell: ({ row }) => h(Badge, { variant: "secondary" }, () => row.original.metricType ?? "--"),
    header: "指标类型",
    id: "metricType",
    size: 120,
  },
  {
    cell: ({ row }) =>
      h("div", { class: "flex items-center gap-2" }, [
        h(
          Button,
          {
            onClick: () => openEdit(row.original),
            size: "sm",
            type: "button",
            variant: "outline",
          },
          () => "编辑"
        ),
        h(
          Button,
          {
            onClick: () => openDeleteConfirm(row.original),
            size: "sm",
            type: "button",
            variant: "destructive",
          },
          () => "删除"
        ),
      ]),
    header: "操作",
    id: "actions",
    size: 140,
  },
];

const tableState = useDataTable<Kpi>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  enabled: () => false,
  remoteFetchFn: fetchRows,
});

async function fetchRows({
  page,
  page_size,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<Kpi[]>> {
  try {
    const response = await metadataClient.api.kpi.list({
      after: page > 1 ? afterCursorByPage.value[page] : undefined,
      limit: page_size,
    });
    const rows = response.data ?? [];
    if (response.paging?.after) {
      afterCursorByPage.value = {
        ...afterCursorByPage.value,
        [page + 1]: response.paging.after,
      };
    }

    return {
      data: rows,
      page,
      page_size,
      total: response.paging?.total ?? rows.length,
    };
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "治理目标列表加载失败");
    throw error;
  }
}

async function refreshTable(firstPage = false) {
  if (firstPage) {
    afterCursorByPage.value = {};
  }
  await tableState.refresh(firstPage);
}

async function handleSaved() {
  await props.refreshAll();
  await refreshTable(true);
}

function renderDescriptionCell(description?: string) {
  if (!description?.trim()) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return h(
    SmartTooltip,
    {
      class: "block w-full max-w-full min-w-0 truncate text-sm text-muted-foreground",
      content: escapeHtml(description),
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () => description
  );
}

function openDeleteConfirm(kpi: Kpi) {
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void deleteKpi(kpi).finally(done);
    },
    confirmText: "删除",
    content: `确认删除治理目标「${escapeHtml(kpiDisplayName(kpi))}」？删除后需要重新创建才能恢复。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteKpi(kpi: Kpi) {
  try {
    await metadataClient.api.kpi.delete(kpi.id);
    toast.success("治理目标已删除");
    await handleSaved();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "治理目标删除失败");
  }
}

function escapeHtml(text: string) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

watch(
  () => props.refreshKey,
  () => refreshTable(true),
  { immediate: true }
);
</script>
