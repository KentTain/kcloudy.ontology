<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { RefreshCwIcon, SearchIcon, XIcon } from "lucide-vue-next";
import { computed, h, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, Select, SmartTooltip, UniversalSelect, useDataTable } from "@/components";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { usePermission } from "@/framework/composables/usePermission";
import {
  type IncidentOption,
  metadataClient,
  type SuccessExtra,
  type TestCaseResolutionStatus,
  type TestCaseResolutionStatusType,
} from "@/ontology/api/om";
import IncidentAssigneeSelect from "@/ontology/components/om/observability/incident-manager/IncidentAssigneeSelect.vue";
import IncidentSeveritySelect from "@/ontology/components/om/observability/incident-manager/IncidentSeveritySelect.vue";
import IncidentStatusBadge from "@/ontology/components/om/observability/incident-manager/IncidentStatusBadge.vue";
import IncidentStatusSelect from "@/ontology/components/om/observability/incident-manager/IncidentStatusSelect.vue";
import {
  createTestCaseOption,
  type DateRangeKey,
  dateRangeOptions,
  formatIncidentTime,
  getDateRangeTimestamps,
  getEntityName,
  getTableFqn,
  getTableName,
  incidentStatusOptions,
} from "@/ontology/components/om/observability/incident-manager/incident-manager-utils";

defineOptions({
  name: "IncidentManagerPage",
});

// 事件管理写判权（OM 2.0.7 EditStatus 语义 → ontology:incident:write）：
// 无写权限者状态流转/指派控件只读展示
const { hasPermission } = usePermission();
const canManageIncidents = computed(() => hasPermission("ontology:incident:write"));

type StatusFilterValue = "all" | TestCaseResolutionStatusType;

const route = useRoute();
const router = useRouter();

const selectedTestCase = ref<IncidentOption | null>(
  typeof route.query.testCaseFQN === "string" ? createTestCaseOption(route.query.testCaseFQN) : null
);
const testCaseOptions = ref<IncidentOption[]>(
  selectedTestCase.value ? [selectedTestCase.value] : []
);
const testCaseLoading = ref(false);
const assignee = ref(queryStringValue(route.query.assignee));
const statusFilter = ref<StatusFilterValue>(
  isIncidentStatus(route.query.testCaseResolutionStatusType)
    ? route.query.testCaseResolutionStatusType
    : "all"
);
const dateRange = ref<DateRangeKey>(
  isDateRangeKey(route.query.dateRange) ? route.query.dateRange : "all"
);

let testCaseSearchTimer: ReturnType<typeof setTimeout> | undefined;
let testCaseSearchController: AbortController | undefined;
let assigneeTimer: ReturnType<typeof setTimeout> | undefined;
let suppressFilterWatch = false;

const statusFilterOptions = [{ label: "全部状态", value: "all" }, ...incidentStatusOptions];

const columns: ColumnDef<TestCaseResolutionStatus>[] = [
  {
    accessorKey: "testCaseReference",
    cell: ({ row }) => renderTestCaseCell(row.original),
    header: "检查项",
    size: 300,
  },
  {
    accessorKey: "table",
    cell: ({ row }) => renderTableCell(row.original),
    header: "表",
    size: 180,
  },
  {
    accessorKey: "timestamp",
    cell: ({ row }) =>
      renderEllipsisText(
        formatIncidentTime(row.original.timestamp ?? row.original.updatedAt),
        "truncate text-sm text-muted-foreground"
      ),
    header: "最后更新时间",
    size: 150,
  },
  {
    accessorKey: "testCaseResolutionStatusType",
    cell: ({ row }) => renderStatusCell(row.original),
    header: "状态",
    size: 150,
  },
  {
    accessorKey: "severity",
    cell: ({ row }) =>
      h(IncidentSeveritySelect, {
        incident: row.original,
        onUpdated: onIncidentUpdated,
      }),
    header: "严重程度",
    size: 180,
  },
  {
    accessorKey: "testCaseResolutionStatusDetails",
    cell: ({ row }) =>
      h(IncidentAssigneeSelect, {
        incident: row.original,
        onUpdated: onIncidentUpdated,
      }),
    header: "受理人",
    size: 190,
  },
];

const incidentTable = useDataTable<TestCaseResolutionStatus>({
  columns,
  remoteFetchFn: fetchRows,
});

watch(selectedTestCase, () => {
  if (suppressFilterWatch) {
    return;
  }
  updateQueryAndRefresh();
});

watch([statusFilter, dateRange], () => {
  if (suppressFilterWatch) {
    return;
  }
  updateQueryAndRefresh();
});

watch(assignee, () => {
  if (suppressFilterWatch) {
    return;
  }
  if (assigneeTimer) {
    clearTimeout(assigneeTimer);
  }
  assigneeTimer = setTimeout(updateQueryAndRefresh, 300);
});

onMounted(() => {
  void searchTestCases("");
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<TestCaseResolutionStatus[]>> {
  const range = getDateRangeTimestamps(dateRange.value);

  try {
    const response = await metadataClient.api.incidentManager.listTestCaseIncidentStatuses({
      assignee: assignee.value.trim() || undefined,
      dateField: dateRange.value === "all" ? undefined : "timestamp",
      endTs: range.endTs,
      include: "non-deleted",
      latest: true,
      page,
      signal,
      size: page_size,
      startTs: range.startTs,
      testCaseFQN: selectedTestCase.value?.value,
      testCaseResolutionStatusType: statusFilter.value === "all" ? undefined : statusFilter.value,
    });

    return {
      data: response.items,
      page: response.page,
      page_size: response.size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "问题列表加载失败");
    }
    throw error;
  }
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

async function refreshTable(firstPage = false) {
  await nextTick();
  await incidentTable.refresh(firstPage);
}

function onIncidentUpdated() {
  void refreshTable(false);
}

function updateQueryAndRefresh() {
  void router.replace({
    query: buildQuery(),
  });
  void refreshTable(true);
}

function buildQuery() {
  const query: Record<string, string> = {};
  if (selectedTestCase.value?.value) {
    query.testCaseFQN = selectedTestCase.value.value;
  }
  if (assignee.value.trim()) {
    query.assignee = assignee.value.trim();
  }
  if (statusFilter.value !== "all") {
    query.testCaseResolutionStatusType = statusFilter.value;
  }
  if (dateRange.value !== "all") {
    const range = getDateRangeTimestamps(dateRange.value);
    query.dateRange = dateRange.value;
    query.dateField = "timestamp";
    if (range.startTs) {
      query.startTs = String(range.startTs);
    }
    if (range.endTs) {
      query.endTs = String(range.endTs);
    }
  }
  return query;
}

function resetFilters() {
  suppressFilterWatch = true;
  selectedTestCase.value = null;
  assignee.value = "";
  statusFilter.value = "all";
  dateRange.value = "all";
  suppressFilterWatch = false;
  updateQueryAndRefresh();
}

function hasActiveFilters() {
  return Boolean(
    selectedTestCase.value ||
      assignee.value.trim() ||
      statusFilter.value !== "all" ||
      dateRange.value !== "all"
  );
}

function onTestCaseSearch(query: string) {
  if (testCaseSearchTimer) {
    clearTimeout(testCaseSearchTimer);
  }
  testCaseSearchTimer = setTimeout(() => {
    void searchTestCases(query);
  }, 250);
}

function ensureTestCaseOptions() {
  if (testCaseOptions.value.length === 0 && !testCaseLoading.value) {
    void searchTestCases("");
  }
}

async function searchTestCases(query: string) {
  if (testCaseSearchController) {
    testCaseSearchController.abort();
  }
  testCaseSearchController = new AbortController();
  testCaseLoading.value = true;
  try {
    const options = await metadataClient.api.incidentManager.searchTestCases(query || "*", {
      signal: testCaseSearchController.signal,
    });
    const selected = selectedTestCase.value;
    testCaseOptions.value =
      selected && !options.some((option) => option.value === selected.value)
        ? [selected, ...options]
        : options;
  } catch (error) {
    if (!isAbortError(error)) {
      testCaseOptions.value = selectedTestCase.value ? [selectedTestCase.value] : [];
    }
  } finally {
    testCaseLoading.value = false;
  }
}

function renderTestCaseCell(incident: TestCaseResolutionStatus) {
  const reference = incident.testCaseReference;
  const name = getEntityName(reference) || "--";
  const fqn = reference?.fullyQualifiedName;

  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "div",
      {
        class:
          "flex size-8 shrink-0 items-center justify-center rounded-md bg-primary/10 text-xs font-semibold text-primary",
      },
      name.slice(0, 2).toUpperCase()
    ),
    h("div", { class: "min-w-0 flex-1" }, [
      renderEllipsisText(name, "truncate font-medium text-foreground"),
      fqn ? renderEllipsisText(fqn, "mt-0.5 truncate text-xs text-muted-foreground") : undefined,
    ]),
  ]);
}

function renderTableCell(incident: TestCaseResolutionStatus) {
  const fqn = getTableFqn(incident.testCaseReference?.fullyQualifiedName);
  if (!fqn) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return h("div", { class: "min-w-0" }, [
    renderEllipsisText(getTableName(fqn), "truncate text-sm font-medium"),
    renderEllipsisText(fqn, "mt-0.5 truncate text-xs text-muted-foreground"),
  ]);
}

function renderStatusCell(incident: TestCaseResolutionStatus) {
  if (incident.testCaseResolutionStatusType === "Resolved") {
    return h(IncidentStatusBadge, {
      status: incident.testCaseResolutionStatusType,
    });
  }

  return h(IncidentStatusSelect, {
    disabled: !canManageIncidents.value,
    incident,
    onUpdated: onIncidentUpdated,
  });
}

function renderEllipsisText(text: string, className: string) {
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 ${className}`,
      content: text,
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () => text
  );
}

function queryStringValue(value: unknown) {
  return typeof value === "string" ? value : "";
}

function isIncidentStatus(value: unknown): value is TestCaseResolutionStatusType {
  return (
    typeof value === "string" && incidentStatusOptions.some((option) => option.value === value)
  );
}

function isDateRangeKey(value: unknown): value is DateRangeKey {
  return typeof value === "string" && dateRangeOptions.some((option) => option.value === value);
}
</script>

<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5 md:pb-0">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div class="min-w-0 space-y-1">
          <!-- <p class="text-xs font-medium text-muted-foreground">Observability</p> -->
          <h1 class="truncate text-xl font-semibold tracking-normal">质量问题</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">跟踪质量异常、任务分派和处置进度。</p>
        </div>
        <div class="flex shrink-0 flex-wrap items-center gap-2">
          <Button aria-label="刷新问题列表" type="button" variant="outline" @click="refreshTable(false)">
            <RefreshCwIcon class="size-4" />
            刷新
          </Button>
        </div>
      </header>

      <section class="flex min-h-0 flex-1 flex-col gap-4 overflow-hidden bg-card">
        <div class="flex shrink-0 flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          <div class="w-full sm:w-80 sm:shrink-0" @focusin="ensureTestCaseOptions" @mousedown="ensureTestCaseOptions">
            <UniversalSelect
              class="w-full"
              clearable
              empty-text="未找到检查项"
              label-key="label"
              placeholder="选择检查项"
              value-key="value"
              v-model="selectedTestCase"
              :loading="testCaseLoading"
              :options="testCaseOptions"
              @search="onTestCaseSearch" />
          </div>

          <div class="flex flex-col gap-2 md:flex-row md:flex-wrap md:items-center xl:justify-end">
            <div class="relative w-full md:w-40">
              <SearchIcon class="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input class="pl-9" placeholder="受理人" v-model="assignee" />
            </div>
            <Select class="md:w-30" placeholder="状态" trigger-class="md:w-30" v-model="statusFilter" :options="statusFilterOptions" :searchable="false" />
            <Select class="md:w-34" placeholder="创建时间" trigger-class="md:w-34" v-model="dateRange" :options="dateRangeOptions" :searchable="false" />
            <Button size="sm" type="button" variant="ghost" v-if="hasActiveFilters()" @click="resetFilters">
              <XIcon class="size-4" />
              清空过滤
            </Button>
          </div>
        </div>

        <div class="flex min-h-0 flex-1 flex-col">
          <DataTable fixed-layout :data-table="incidentTable" />
        </div>
      </section>
    </div>
  </main>
</template>
