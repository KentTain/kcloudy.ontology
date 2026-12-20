<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { computed, h, nextTick, ref, shallowRef, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, Select, SmartTooltip, UniversalSelect, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import {
  type MetadataAsset,
  metadataClient,
  type SearchOption,
  type SuccessExtra,
  type TestCase,
  type TestCaseSelectionFilter,
} from "@/ontology/api/om";
import {
  generateEntityLink,
  isAbortError,
  normalizeStatus,
  statusClass,
  testCaseEntityName,
} from "../data-quality-utils";

const props = withDefaults(
  defineProps<{
    entityLink?: string;
    excludeIds: string[];
    hideSelectAllMatching?: boolean;
    hideTableFilter?: boolean;
    includeIds: string[];
    selectAll: boolean;
    selectedTestCaseMap?: Map<string, TestCase>;
    testSuiteId?: string;
  }>(),
  {
    hideSelectAllMatching: false,
    hideTableFilter: false,
  }
);

const emit = defineEmits<{
  "update:excludeIds": [value: string[]];
  "update:includeIds": [value: string[]];
  "update:selectAll": [value: boolean];
  "update:selectionFilter": [value: TestCaseSelectionFilter | undefined];
  "update:selectedTestCaseMap": [value: Map<string, TestCase>];
  "update:selectedTestCases": [value: TestCase[]];
}>();

const searchText = ref("");
const statusFilter = ref("all");
const typeFilter = ref("all");
const tableFilter = ref<SearchOption | null>(null);
const columnFilter = ref("");
const tableOptions = ref<SearchOption[]>([]);
const tableLoading = ref(false);
const currentRows = ref<TestCase[]>([]);
const internalSelectedTestCaseMap = shallowRef(new Map<string, TestCase>());
const totalCount = ref(0);
let searchTimer: ReturnType<typeof setTimeout> | undefined;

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

const columns: ColumnDef<TestCase>[] = [
  {
    cell: ({ row }) => renderSelectCell(row.original),
    header: () => renderPageSelectAll(),
    id: "select",
    size: 48,
  },
  {
    accessorKey: "name",
    cell: ({ row }) =>
      h("div", { class: "min-w-0" }, [
        renderEllipsisText(
          row.original.displayName || row.original.name,
          "truncate font-medium text-foreground"
        ),
      ]),
    header: "检查项",
    size: 160,
  },
  {
    accessorKey: "testDefinition",
    cell: ({ row }) =>
      h("div", { class: "min-w-0" }, [
        renderEllipsisText(
          row.original.testDefinition?.displayName ||
            row.original.testDefinition?.name ||
            row.original.testType ||
            "--",
          "truncate text-sm text-muted-foreground"
        ),
      ]),
    header: "测试类型",
    size: 160,
  },
  {
    accessorKey: "entityLink",
    cell: ({ row }) =>
      h("div", { class: "min-w-0" }, [
        renderEllipsisText(
          testCaseEntityName(row.original),
          "truncate text-sm text-muted-foreground"
        ),
      ]),
    header: "表 / 列",
    size: 160,
  },
  {
    accessorKey: "testCaseResult",
    cell: ({ row }) => {
      const status = normalizeStatus(row.original.testCaseResult?.testCaseStatus);
      return h(
        Badge,
        {
          class: `h-6 rounded-lg px-2 leading-5 ${statusClass(status)}`,
          variant: "outline",
        },
        () => status
      );
    },
    header: "状态",
    size: 100,
  },
];

const table = useDataTable<TestCase>({
  columns,
  remoteFetchFn: fetchRows,
});

const selectedCountText = computed(() => {
  if (props.selectAll) {
    const count = Math.max(totalCount.value - props.excludeIds.length, 0);
    return props.excludeIds.length
      ? `已选择全部匹配结果 ${count} 个，排除 ${props.excludeIds.length} 个`
      : `已选择全部匹配结果 ${totalCount.value} 个`;
  }
  return `已选择 ${props.includeIds.length} 个`;
});

const loadedIds = computed(() => currentRows.value.map(testCaseId).filter(Boolean));
const selectedTestCaseMap = computed(
  () => props.selectedTestCaseMap ?? internalSelectedTestCaseMap.value
);
const loadedSelectedCount = computed(
  () => currentRows.value.filter((item) => checked(item)).length
);
const headerChecked = computed<boolean | "indeterminate">(() => {
  if (loadedIds.value.length === 0) {
    return false;
  }
  if (loadedSelectedCount.value === 0) {
    return false;
  }
  return loadedSelectedCount.value === loadedIds.value.length ? true : "indeterminate";
});
const showSelectAllMatching = computed(
  () =>
    !props.hideSelectAllMatching &&
    !props.selectAll &&
    totalCount.value > currentRows.value.length &&
    headerChecked.value === true
);

watch([searchText, statusFilter, typeFilter, tableFilter, columnFilter], () => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => void refresh(true), 250);
});

watch(
  () => [props.selectAll, props.includeIds.length],
  () => {
    if (!props.selectAll && props.includeIds.length === 0) {
      emitSelectedTestCaseMap(new Map());
    }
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
}): Promise<SuccessExtra<TestCase[]>> {
  try {
    const effectiveEntityLink =
      props.entityLink ||
      (tableFilter.value?.value ? generateEntityLink(tableFilter.value.value) : undefined);
    const response = await metadataClient.api.dataQuality.listTestCases({
      columnName: columnFilter.value.trim() || undefined,
      entityLink: effectiveEntityLink,
      fields: ["testCaseResult", "testSuite", "testDefinition"],
      includeAllTests: true,
      page,
      q: searchText.value.trim() ? `*${searchText.value.trim()}*` : undefined,
      signal,
      size: page_size,
      testCaseStatus: statusFilter.value === "all" ? undefined : statusFilter.value,
      testCaseType: typeFilter.value === "all" ? undefined : typeFilter.value,
      testSuiteId: props.testSuiteId,
    });
    currentRows.value = response.items;
    totalCount.value = response.total;
    return {
      data: response.items,
      page: response.page,
      page_size: response.size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "检查项候选列表加载失败");
    }
    throw error;
  }
}

async function searchTables(query: string) {
  tableLoading.value = true;
  try {
    const response = await metadataClient.api.explore.search<MetadataAsset>({
      fetchSource: true,
      index: "table",
      query: query ? `*${query}*` : "*",
      size: 20,
    });
    tableOptions.value = response.hits.hits.map((hit) => ({
      data: hit._source,
      label: hit._source.fullyQualifiedName || hit._source.displayName || hit._source.name,
      value: hit._source.fullyQualifiedName || hit._source.name,
    }));
  } catch {
    tableOptions.value = [];
  } finally {
    tableLoading.value = false;
  }
}

async function refresh(firstPage = false) {
  await nextTick();
  await table.refresh(firstPage);
}

function testCaseId(testCase: TestCase) {
  return testCase.id ?? testCase.fullyQualifiedName ?? testCase.name;
}

function checked(testCase: TestCase) {
  const id = testCaseId(testCase);
  return props.selectAll ? !props.excludeIds.includes(id) : props.includeIds.includes(id);
}

function toggle(testCase: TestCase, value: boolean) {
  const id = testCaseId(testCase);
  if (props.selectAll) {
    const next = value
      ? props.excludeIds.filter((item) => item !== id)
      : [...new Set([...props.excludeIds, id])];
    emit("update:excludeIds", next);
    return;
  }

  const next = value
    ? [...new Set([...props.includeIds, id])]
    : props.includeIds.filter((item) => item !== id);
  const nextSelected = new Map(selectedTestCaseMap.value);
  if (value) {
    nextSelected.set(id, testCase);
  } else {
    nextSelected.delete(id);
  }
  emit("update:includeIds", next);
  emitSelectedTestCaseMap(nextSelected);
}

function toggleLoaded(value: boolean | "indeterminate") {
  const checked = value === true;
  if (props.selectAll) {
    const loadedSet = new Set(loadedIds.value);
    emit(
      "update:excludeIds",
      checked
        ? props.excludeIds.filter((id) => !loadedSet.has(id))
        : [...new Set([...props.excludeIds, ...loadedIds.value])]
    );
    return;
  }

  const nextSelected = new Map(selectedTestCaseMap.value);
  for (const row of currentRows.value) {
    const id = testCaseId(row);
    if (checked) {
      nextSelected.set(id, row);
    } else {
      nextSelected.delete(id);
    }
  }
  emit("update:includeIds", [...nextSelected.keys()]);
  emitSelectedTestCaseMap(nextSelected);
}

function selectAllMatching() {
  emitSelectedTestCaseMap(new Map());
  emit("update:selectionFilter", currentSelectionFilter());
  emit("update:selectAll", true);
  emit("update:includeIds", []);
  emit("update:excludeIds", []);
}

function currentSelectionFilter(): TestCaseSelectionFilter | undefined {
  // testCaseStatus 为执行态过滤：挂载集合不支持该维度（后端登记忽略），
  // 全选匹配携带会造成「所见非所选」，selectAll 链路剔除状态条件
  const filter: TestCaseSelectionFilter = {};
  if (searchText.value.trim()) {
    filter.q = searchText.value.trim();
  }
  if (typeFilter.value !== "all") {
    filter.testCaseType = typeFilter.value;
  }
  if (tableFilter.value?.value) {
    filter.entityLink = generateEntityLink(tableFilter.value.value);
  }
  if (columnFilter.value.trim()) {
    filter.columnName = columnFilter.value.trim();
  }
  return Object.keys(filter).length ? filter : undefined;
}

function clearAll() {
  emitSelectedTestCaseMap(new Map());
  emit("update:selectionFilter", undefined);
  emit("update:selectAll", false);
  emit("update:includeIds", []);
  emit("update:excludeIds", []);
}

function renderSelectCell(testCase: TestCase) {
  return renderCheckboxCell(
    h(Checkbox, {
      "aria-label": `选择检查项 ${rowDisplayName(testCase)}`,
      modelValue: checked(testCase),
      "onUpdate:modelValue": (value: boolean | "indeterminate") => toggle(testCase, value === true),
    })
  );
}

function renderPageSelectAll() {
  return renderCheckboxCell(
    h(Checkbox, {
      "aria-label": "选择当前页检查项",
      disabled: loadedIds.value.length === 0,
      modelValue: headerChecked.value,
      "onUpdate:modelValue": toggleLoaded,
    })
  );
}

function renderCheckboxCell(checkbox: ReturnType<typeof h>) {
  return h("div", { class: "flex w-full items-center justify-center" }, [checkbox]);
}

function emitSelectedTestCaseMap(next: Map<string, TestCase>) {
  if (!props.selectedTestCaseMap) {
    internalSelectedTestCaseMap.value = next;
  }
  emit("update:selectedTestCaseMap", next);
  emit("update:selectedTestCases", [...next.values()]);
}

function rowDisplayName(testCase: TestCase) {
  return testCase.displayName || testCase.name || testCase.fullyQualifiedName || "-";
}

function renderEllipsisText(text: string, className: string) {
  const value = text.trim() || "--";
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 overflow-hidden text-ellipsis whitespace-nowrap ${className}`,
      content: escapeTooltipContent(value),
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () => value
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
</script>

<template>
  <div class="grid gap-3">
    <div class="flex flex-col gap-3">
      <div class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-sm font-medium">{{ selectedCountText }}</span>
          <Button class="h-auto p-0" type="button" variant="link" v-if="showSelectAllMatching" @click="selectAllMatching">
            选择全部 {{ totalCount }} 个匹配结果
          </Button>
          <Button size="sm" type="button" variant="ghost" v-if="selectAll || includeIds.length || excludeIds.length" @click="clearAll"> 清空选择 </Button>
        </div>
        <Input class="w-full md:w-64" placeholder="搜索检查项" v-model="searchText" />
      </div>

      <div class="grid gap-2 md:grid-cols-4">
        <Select trigger-class="h-9 w-full" v-model="statusFilter" :options="statusOptions" :searchable="false" />
        <Select trigger-class="h-9 w-full" v-model="typeFilter" :options="typeOptions" :searchable="false" />
        <UniversalSelect
          clearable
          placeholder="搜索表"
          v-if="!hideTableFilter && !entityLink"
          v-model="tableFilter"
          :loading="tableLoading"
          :options="tableOptions"
          @search="searchTables" />
        <Input placeholder="过滤列名" v-model="columnFilter" />
      </div>
    </div>

    <div class="min-h-105">
      <DataTable fixed-layout :data-table="table" />
    </div>
  </div>
</template>
