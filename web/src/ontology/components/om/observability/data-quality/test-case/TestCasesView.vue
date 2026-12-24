<script lang="ts" setup>
import { parseDate } from "@internationalized/date";
import type { ColumnDef } from "@/components";
import {
  BrushCleaningIcon,
  CalendarDaysIcon,
  MoreHorizontalIcon,
  RefreshCwIcon,
  SearchIcon,
  Trash2Icon,
  XIcon,
} from "lucide-vue-next";
import type { DateValue } from "reka-ui";
import { computed, h, nextTick, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, Select, SmartTooltip, UniversalSelect, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  INITIAL_TEST_SUMMARY,
  metadataClient,
  type SuccessExtra,
  type TestCase,
  type TestCaseStatus,
  type TestSummary,
} from "@/ontology/api/om";
import { testPlatformOptions } from "@/ontology/components/om/observability/test-library/test-library-options";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import DataQualitySummaryPanel from "../DataQualitySummaryPanel.vue";
import {
  buildDashboardMustFilters,
  buildReportQuery,
  generateEntityLink,
  isAbortError,
  mergeSummary,
  normalizeStatus,
  statusClass,
  transformStatusRows,
} from "../data-quality-utils";
import TestCaseFormDialog from "./TestCaseFormDialog.vue";

const props = defineProps<{
  createOpen?: boolean;
}>();

const emit = defineEmits<{
  "update:createOpen": [value: boolean];
}>();

const route = useRoute();
const router = useRouter();
const messageBox = useMessageBox();
const searchText = ref(queryValue("searchValue"));
const tableFqn = ref(queryValue("tableFqn"));
const statusFilter = ref<string | null>(queryValue("testCaseStatus") || null);
const typeFilter = ref<string | null>(queryValue("testCaseType") || null);
const dimensionFilter = ref(queryValue("dataQualityDimension"));
const startTimestamp = ref(queryValue("startTimestamp"));
const endTimestamp = ref(queryValue("endTimestamp"));

/** 数据表搜索下拉框选项。 */
interface TableOption {
  label: string;
  name: string;
  value: string;
}

const tableOptions = ref<TableOption[]>([]);
const tableOption = ref<TableOption | null>(null);
const platformOptions = testPlatformOptions;
const selectedPlatforms = ref<Array<{ label: string; value: string }>>(
  optionsFromQueryValues(queryListValue("testPlatforms"), platformOptions)
);
const tableLoading = ref(false);
const startCalendarOpen = ref(false);
const endCalendarOpen = ref(false);
const summary = ref<TestSummary>(INITIAL_TEST_SUMMARY);
const summaryLoading = ref(false);
const createDialogOpen = computed({
  get: () => props.createOpen ?? false,
  set: (value) => emit("update:createOpen", value),
});
let searchTimer: ReturnType<typeof setTimeout> | undefined;

const startDateValue = computed(() => timestampToDateValue(startTimestamp.value));
const endDateValue = computed(() => timestampToDateValue(endTimestamp.value));
const activeLastRunRange = computed(() => {
  const startTs = timestampNumber(startTimestamp.value);
  const endTs = timestampNumber(endTimestamp.value);
  return startTs && endTs ? { endTs, startTs } : undefined;
});
const lastRunRangeWatchKey = computed(() => {
  const startTs = timestampNumber(startTimestamp.value);
  const endTs = timestampNumber(endTimestamp.value);
  if ((startTs && !endTs) || (!startTs && endTs)) {
    return "pending";
  }
  return startTs && endTs ? `${startTs}:${endTs}` : "";
});
const typeSelectValue = computed({
  get: () => typeFilter.value ?? "all",
  set: (value: string | number | null) => {
    typeFilter.value = value && value !== "all" ? String(value) : null;
  },
});
const statusSelectValue = computed({
  get: () => statusFilter.value ?? "all",
  set: (value: string | number | null) => {
    statusFilter.value = value && value !== "all" ? String(value) : null;
  },
});

const statusOptions = [
  { label: "全部状态", value: "all" },
  { label: "成功", value: "Success" },
  { label: "失败", value: "Failed" },
  { label: "已中止", value: "Aborted" },
];
const typeOptions = [
  { label: "全部类型", value: "all" },
  { label: "表级测试", value: "Table" },
  { label: "列级测试", value: "Column" },
];
const TEST_CASE_STATUS_LABELS: Record<string, string> = {
  Aborted: "已中止",
  aborted: "已中止",
  Failed: "失败",
  failed: "失败",
  Success: "成功",
  success: "成功",
};

const columns: ColumnDef<TestCase>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 140,
  },
  {
    accessorKey: "testCaseResult",
    cell: ({ row }) => renderStatusCell(row.original),
    header: "状态",
    size: 100,
  },
  {
    accessorKey: "testCaseResult",
    cell: ({ row }) => renderFailureReasonCell(row.original),
    header: "失败/中止原因",
    id: "reason",
    size: 200,
  },
  {
    accessorKey: "testCaseResult",
    cell: ({ row }) => renderLastRunCell(row.original),
    header: "最近运行",
    id: "lastRun",
    size: 120,
  },
  {
    accessorKey: "entityLink",
    cell: ({ row }) => renderTableCell(row.original),
    header: "数据表",
    size: 200,
  },
  {
    accessorKey: "entityLink",
    cell: ({ row }) => renderColumnCell(row.original),
    header: "列",
    id: "column",
    size: 120,
  },
  {
    accessorKey: "incidentId",
    cell: ({ row }) => renderIncidentCell(row.original),
    header: "问题",
    size: 100,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 80,
  },
];

const table = useDataTable<TestCase>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: fetchRows,
});

watch([searchText, tableFqn, statusFilter, typeFilter, dimensionFilter, selectedPlatforms], () => {
  scheduleRefresh();
});

watch(lastRunRangeWatchKey, (key) => {
  if (key === "pending") {
    if (searchTimer) clearTimeout(searchTimer);
    updateQuery();
    return;
  }
  scheduleRefresh();
});

watch(tableOption, (option) => {
  tableFqn.value = option?.value ?? "";
});

onMounted(() => {
  if (tableFqn.value) {
    tableOption.value = {
      label: tableFqn.value,
      name: tableFqn.value.split(".").at(-1) || tableFqn.value,
      value: tableFqn.value,
    };
  }
  void searchTables("");
  void refreshSummary();
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<TestCase[]>> {
  try {
    const lastRunRange = activeLastRunRange.value;
    const response = await metadataClient.api.dataQuality.listTestCases({
      dataQualityDimension: dimensionFilter.value || undefined,
      endTimestamp: lastRunRange?.endTs,
      entityLink: tableFqn.value ? generateEntityLink(tableFqn.value) : undefined,
      fields: ["testCaseResult", "testSuite", "incidentId"],
      includeAllTests: true,
      page,
      q: searchText.value.trim() ? `*${searchText.value.trim()}*` : undefined,
      signal,
      size: page_size,
      sortField: "testCaseResult.timestamp",
      sortType: "desc",
      startTimestamp: lastRunRange?.startTs,
      testCaseStatus: statusFilter.value ?? undefined,
      testCaseType: typeFilter.value ?? undefined,
      testPlatforms: selectedPlatforms.value.map((item) => item.value),
    });

    return {
      data: response.items,
      page: response.page,
      page_size: response.size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "检查项列表加载失败");
    }
    throw error;
  }
}

async function refresh(firstPage = false) {
  await nextTick();
  await table.refresh(firstPage);
}

function scheduleRefresh() {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    updateQuery();
    void refresh(true);
    void refreshSummary();
  }, 250);
}

async function refreshSummary() {
  summaryLoading.value = true;
  try {
    const lastRunRange = activeLastRunRange.value;
    const must = buildDashboardMustFilters({
      dataQualityDimension: dimensionFilter.value || undefined,
      endTs: lastRunRange?.endTs,
      entityFQN: tableFqn.value || undefined,
      startTs: lastRunRange?.startTs,
      testCaseStatus: statusFilter.value ?? undefined,
      testCaseType: typeFilter.value ?? undefined,
      testPlatforms: selectedPlatforms.value.map((item) => item.value),
    });
    const [statusRows, unhealthyRows, coveredRows, entityRows] = await Promise.all([
      metadataClient.api.dataQuality.fetchDataQualityReport({
        aggregationQuery: "bucketName=status:aggType=terms:field=testCaseResult.testCaseStatus",
        index: "testCase",
        q: buildReportQuery(must),
      }),
      metadataClient.api.dataQuality.fetchDataQualityReport({
        aggregationQuery: "bucketName=entityWithTests:aggType=cardinality:field=originEntityFQN",
        index: "testCase",
        q: buildReportQuery(
          buildDashboardMustFilters({ entityFQN: tableFqn.value || undefined }, { unhealthy: true })
        ),
      }),
      metadataClient.api.dataQuality.fetchDataQualityReport({
        aggregationQuery: "bucketName=entityWithTests:aggType=cardinality:field=originEntityFQN",
        index: "testCase",
        q: buildReportQuery(must),
      }),
      metadataClient.api.dataQuality.fetchDataQualityReport({
        aggregationQuery: "bucketName=count:aggType=cardinality:field=fullyQualifiedName",
        index: "table",
        q: buildReportQuery(
          buildDashboardMustFilters(
            { entityFQN: tableFqn.value || undefined },
            { isTableIndex: true }
          )
        ),
      }),
    ]);
    const statusSummary = transformStatusRows(statusRows.data);
    const unhealthy = Number(unhealthyRows.data?.[0]?.originEntityFQN ?? 0);
    const covered = Number(coveredRows.data?.[0]?.originEntityFQN ?? 0);
    const totalEntityCount = Math.max(
      Number(entityRows.data?.[0]?.fullyQualifiedName ?? 0),
      covered
    );
    summary.value = mergeSummary({
      ...statusSummary,
      healthy: Math.max(covered - unhealthy, 0),
      totalDQEntities: covered,
      totalEntityCount,
      unhealthy,
    });
  } catch {
    summary.value = INITIAL_TEST_SUMMARY;
  } finally {
    summaryLoading.value = false;
  }
}

async function searchTables(query: string) {
  tableLoading.value = true;
  try {
    const response = await metadataClient.api.explore.search({
      fetchSource: true,
      index: "table",
      query: query ? `*${query}*` : "*",
      size: 20,
    });
    tableOptions.value = response.hits.hits.map((hit) => {
      const fullyQualifiedName = hit._source.fullyQualifiedName || hit._source.name;
      return {
        label: fullyQualifiedName,
        name: hit._source.name || fullyQualifiedName,
        value: fullyQualifiedName,
      };
    });
  } catch {
    tableOptions.value = [];
  } finally {
    tableLoading.value = false;
  }
}

function queryValue(key: string) {
  const value = route.query[key];
  return typeof value === "string" ? value : "";
}

function queryListValue(key: string) {
  const value = route.query[key];
  if (Array.isArray(value)) {
    return value.filter((item): item is string => typeof item === "string");
  }
  if (typeof value !== "string" || !value) {
    return [];
  }
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function optionsFromQueryValues<T extends { label: string; value: string }>(
  values: string[],
  options: T[]
) {
  return values.map((value) => {
    const option = options.find((item) => item.value === value);
    return option ?? { label: value, value };
  });
}

function timestampNumber(value: string) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : undefined;
}

function timestampToDateValue(value: string) {
  const timestamp = timestampNumber(value);
  if (!timestamp) {
    return undefined;
  }
  try {
    return parseDate(toDateInputValue(new Date(timestamp)));
  } catch {
    return undefined;
  }
}

function toDateInputValue(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function dateValueToStartTimestamp(value: DateValue) {
  const date = new Date(value.toString());
  date.setHours(0, 0, 0, 0);
  return String(date.getTime());
}

function dateValueToEndTimestamp(value: DateValue) {
  const date = new Date(value.toString());
  date.setHours(23, 59, 59, 999);
  return String(date.getTime());
}

function updateStartDate(value: DateValue | undefined) {
  if (!value) {
    return;
  }
  startTimestamp.value = dateValueToStartTimestamp(value);
  startCalendarOpen.value = false;
}

function updateEndDate(value: DateValue | undefined) {
  if (!value) {
    return;
  }
  endTimestamp.value = dateValueToEndTimestamp(value);
  endCalendarOpen.value = false;
}

function clearLastRunRange() {
  startTimestamp.value = "";
  endTimestamp.value = "";
}

function formatDateTimestamp(value: string, fallback: string) {
  const timestamp = timestampNumber(value);
  return timestamp ? toDateInputValue(new Date(timestamp)) : fallback;
}

function updateQuery() {
  const query: Record<string, string> = { tab: "test-cases" };
  for (const [key, value] of Object.entries({
    dataQualityDimension: dimensionFilter.value,
    endTimestamp: endTimestamp.value,
    searchValue: searchText.value.trim(),
    startTimestamp: startTimestamp.value,
    tableFqn: tableFqn.value,
    testCaseStatus: statusFilter.value ?? "",
    testCaseType: typeFilter.value ?? "",
    testPlatforms: selectedPlatforms.value.map((item) => item.value).join(","),
  })) {
    if (value) query[key] = value;
  }
  void router.replace({ query });
}

function resetFilters() {
  searchText.value = "";
  tableFqn.value = "";
  tableOption.value = null;
  selectedPlatforms.value = [];
  statusFilter.value = null;
  typeFilter.value = null;
  dimensionFilter.value = "";
  startTimestamp.value = "";
  endTimestamp.value = "";
}

async function confirmDelete(testCase: TestCase) {
  if (!testCase.fullyQualifiedName) {
    toast.error("检查项缺少路径，无法删除");
    return;
  }

  messageBox.value.open({
    beforeClose: async (action, done) => {
      if (action !== "confirm") {
        done();
        return;
      }
      try {
        await metadataClient.api.dataQuality.deleteTestCaseByFqn(testCase.fullyQualifiedName ?? "");
        toast.success("检查项已删除");
        done();
        void refresh(false);
        void refreshSummary();
      } catch (error) {
        toast.error(error instanceof Error ? error.message : "检查项删除失败");
        done();
      }
    },
    confirmText: "删除",
    content: `确认删除检查项「${testCase.displayName || testCase.name}」？删除后无法恢复。`,
    title: "删除检查项",
    type: "warning",
  });
}

function renderNameCell(testCase: TestCase) {
  return renderEllipsisText(
    testCase.displayName || testCase.name,
    "truncate text-sm font-medium text-foreground"
  );
}

function renderStatusCell(testCase: TestCase) {
  const rawStatus = testCase.testCaseResult?.testCaseStatus;
  if (!rawStatus?.trim()) {
    return renderEmptyCell();
  }

  const status = normalizeStatus(rawStatus);
  return h(Badge, { class: `rounded-md border ${statusClass(status)}`, variant: "outline" }, () =>
    getStatusLabel(status)
  );
}

function renderFailureReasonCell(testCase: TestCase) {
  const result = testCase.testCaseResult;
  const status = normalizeStatus(result?.testCaseStatus);
  const reason = result?.result?.trim();

  if (!reason || status === "Success") {
    return renderEmptyCell();
  }

  return renderEllipsisText(reason, "truncate text-sm text-muted-foreground");
}

function renderLastRunCell(testCase: TestCase) {
  const timestamp = testCase.testCaseResult?.timestamp;
  if (!timestamp) {
    return renderEmptyCell();
  }

  return renderEllipsisText(
    new Date(timestamp).toLocaleString(),
    "truncate text-sm text-muted-foreground"
  );
}

function renderTableCell(testCase: TestCase) {
  const tableFqn = getTableFqnFromEntityLink(testCase.entityLink) || testCase.entityFQN || "--";
  if (tableFqn === "--") {
    return renderEmptyCell();
  }

  return h(
    SmartTooltip,
    {
      class:
        "block w-full max-w-full min-w-0 overflow-hidden text-ellipsis whitespace-nowrap text-sm text-muted-foreground",
      content: escapeTooltipContent(tableFqn),
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () =>
      h(
        RouterLink,
        {
          class: "block truncate cursor-pointer hover:text-primary hover:underline",
          to: `/ontology/database-table/${encodeURIComponent(tableFqn)}`,
        },
        () => tableFqn
      )
  );
}

function renderColumnCell(testCase: TestCase) {
  const column = getColumnNameFromEntityLink(testCase.entityLink);
  if (!column) {
    return renderEmptyCell();
  }

  return renderEllipsisText(column, "truncate text-sm text-muted-foreground");
}

function renderIncidentCell(testCase: TestCase) {
  if (!testCase.incidentId) {
    return renderEmptyCell();
  }

  return h(
    Button,
    {
      class: "h-7 px-2 text-xs",
      onClick: () => {
        void router.push({
          path: "/ontology/observability/incident-manager",
          query: { testCaseFQN: testCase.fullyQualifiedName ?? testCase.name },
        });
      },
      size: "sm",
      type: "button",
      variant: "outline",
    },
    () => "查看"
  );
}

function renderEmptyCell() {
  return h("span", { class: "text-sm text-muted-foreground" }, "--");
}

function renderEllipsisText(text: string, className: string) {
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 overflow-hidden text-ellipsis whitespace-nowrap ${className}`,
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

function getStatusLabel(status?: TestCaseStatus | string) {
  return TEST_CASE_STATUS_LABELS[String(status ?? "")] ?? "--";
}

function getTableFqnFromEntityLink(entityLink?: string) {
  const parsed = parseEntityLink(entityLink);
  return parsed.tableFqn;
}

function getColumnNameFromEntityLink(entityLink?: string) {
  const parsed = parseEntityLink(entityLink);
  return parsed.columnName;
}

function parseEntityLink(entityLink?: string) {
  const value = entityLink?.trim();
  if (!value) {
    return { columnName: "", tableFqn: "" };
  }

  const normalized = value.replace(/^<#E::table::/, "").replace(/>$/, "");
  const [tableFqn = "", columnName = ""] = normalized.split("::columns::");

  return {
    columnName: columnName.replaceAll("+", " "),
    tableFqn,
  };
}

function renderActionsCell(testCase: TestCase) {
  return h(DropdownMenu, null, {
    default: () => [
      h(DropdownMenuTrigger, { asChild: true }, () =>
        h(Button, { size: "icon", variant: "ghost" }, () =>
          h(MoreHorizontalIcon, { class: "size-4" })
        )
      ),
      h(DropdownMenuContent, { align: "end" }, () => [
        h(
          DropdownMenuItem,
          {
            class: "text-destructive",
            onClick: () => void confirmDelete(testCase),
          },
          () => [h(Trash2Icon, { class: "mr-2 size-4" }), "删除"]
        ),
      ]),
    ],
  });
}
</script>

<template>
  <div class="grid min-w-0 gap-4">
    <div class="rounded-lg border bg-background p-4">
      <div class="mb-3 flex items-center justify-between gap-3">
        <div>
          <h2 class="text-base font-semibold">高级筛选</h2>
          <p class="text-xs text-muted-foreground">筛选会同步到 URL query，并刷新检查项列表与统计。</p>
        </div>
      </div>
      <div class="flex flex-wrap gap-2">
        <UniversalSelect
          class="w-full md:w-68"
          clearable
          placeholder="全部数据表"
          v-model="tableOption"
          :loading="tableLoading"
          :options="tableOptions"
          @search="searchTables">
          <template #option="{ option }">
            <div class="grid min-w-0 gap-1">
              <span class="truncate text-xs text-muted-foreground">{{ option.label }}</span>
              <span class="truncate text-sm font-normal text-foreground">{{ option.name }}</span>
            </div>
          </template>
        </UniversalSelect>
        <Select placeholder="全部类型" v-model="typeSelectValue" :options="typeOptions" :searchable="false" />
        <Select placeholder="全部状态" v-model="statusSelectValue" :options="statusOptions" :searchable="false" />
        <div class="flex min-w-0 items-center gap-1 rounded-md border bg-background px-2 py-0.75 shadow-xs">
          <CalendarDaysIcon class="size-4 shrink-0 text-muted-foreground" />
          <Popover v-model:open="startCalendarOpen">
            <PopoverTrigger as-child>
              <Button class="h-7 min-w-0 px-2 font-normal" size="sm" type="button" variant="ghost">
                {{ formatDateTimestamp(startTimestamp, "开始") }}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" class="w-auto p-0">
              <Calendar
                layout="month-and-year"
                :default-placeholder="startDateValue"
                :max-value="endDateValue"
                :model-value="startDateValue"
                @update:model-value="updateStartDate" />
            </PopoverContent>
          </Popover>
          <span class="text-muted-foreground">-</span>
          <Popover v-model:open="endCalendarOpen">
            <PopoverTrigger as-child>
              <Button class="h-7 min-w-0 px-2 font-normal" size="sm" type="button" variant="ghost">
                {{ formatDateTimestamp(endTimestamp, "结束") }}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" class="w-auto p-0">
              <Calendar
                layout="month-and-year"
                :default-placeholder="endDateValue"
                :min-value="startDateValue"
                :model-value="endDateValue"
                @update:model-value="updateEndDate" />
            </PopoverContent>
          </Popover>
          <Button class="ml-auto size-7" size="icon-sm" type="button" variant="ghost" v-if="startTimestamp || endTimestamp" @click="clearLastRunRange">
            <XIcon class="size-3.5" />
          </Button>
        </div>
        <Button type="button" @click="resetFilters">
          <BrushCleaningIcon class="size-4" />
          重置
        </Button>
      </div>
    </div>

    <DataQualitySummaryPanel :loading="summaryLoading" :summary="summary" />

    <div class="flex min-h-140 min-w-0 flex-col bg-background">
      <div class="mb-3 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div class="pl-1">
          <h2 class="text-base font-semibold">检查项洞察</h2>
          <p class="mt-1 text-sm text-muted-foreground">基于配置的测试验证，访问数据集健康状况的集中视图。</p>
        </div>
        <div class="flex gap-2">
          <div class="relative w-full md:w-72">
            <SearchIcon class="absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input class="pl-8" placeholder="搜索检查项" v-model="searchText" />
          </div>
          <Button type="button" variant="outline" @click="refresh(false)">
            <RefreshCwIcon class="size-4" />
          </Button>
        </div>
      </div>
      <div class="min-w-0 flex-1 overflow-hidden">
        <DataTable fixed-layout :data-table="table" />
      </div>
    </div>

    <TestCaseFormDialog v-model:open="createDialogOpen" @created="() => { refresh(true); refreshSummary(); }" />
  </div>
</template>
