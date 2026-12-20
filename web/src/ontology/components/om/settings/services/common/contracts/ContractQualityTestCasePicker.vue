<template>
  <div class="flex min-h-0 flex-1 flex-col gap-4 overflow-hidden">
    <div class="flex flex-col gap-2 md:flex-row md:items-center">
      <Input class="w-full md:w-72" placeholder="通过名称搜索" v-model="searchText" :disabled="disabled" />
      <Select trigger-class="h-9 w-full md:w-36" v-model="typeFilter" :disabled="disabled" :options="typeOptions" :searchable="false" />
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
      <DataTable fixed-layout :data-table="testCaseTable" />
    </div>
  </div>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { watchDebounced } from "@vueuse/core";
import { computed, h, ref, shallowRef, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, Select, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { metadataClient, type SuccessExtra, type TestCase } from "@/ontology/api/om";

const props = withDefaults(
  defineProps<{
    disabled?: boolean;
    entityLink?: string;
    includeIds: string[];
    selectedTestCaseMap?: Map<string, TestCase>;
  }>(),
  {
    disabled: false,
    entityLink: "",
    selectedTestCaseMap: undefined,
  }
);

const emit = defineEmits<{
  "update:includeIds": [value: string[]];
  "update:selectedTestCaseMap": [value: Map<string, TestCase>];
}>();

const searchText = ref("");
const typeFilter = ref("all");
const currentRows = ref<TestCase[]>([]);
const internalSelectedTestCaseMap = shallowRef(new Map<string, TestCase>());

const typeOptions = [
  { label: "全部类型", value: "all" },
  { label: "表级测试", value: "Table" },
  { label: "列级测试", value: "Column" },
];

const columns: ColumnDef<TestCase>[] = [
  {
    cell: ({ row }) => renderSelectCell(row.original),
    header: () => renderHeaderSelectCell(),
    id: "select",
    size: 48,
  },
  {
    accessorKey: "name",
    cell: ({ row }) =>
      h(
        "span",
        {
          class: "block truncate text-sm font-medium",
          title: testCaseDisplayName(row.original),
        },
        testCaseDisplayName(row.original)
      ),
    header: "名称",
    size: 260,
  },
  {
    accessorKey: "testCaseResult",
    cell: ({ row }) => {
      const status = row.original.testCaseResult?.testCaseStatus;
      return h(
        Badge,
        {
          class: `h-6 rounded-lg px-2 leading-5 ${statusClass(status)}`,
          variant: statusVariant(status),
        },
        () => statusLabel(status)
      );
    },
    header: "状态",
    size: 120,
  },
];

const testCaseTable = useDataTable<TestCase>({
  columns,
  enabled: () => Boolean(props.entityLink),
  initialState: {
    pagination: {
      pageIndex: 0,
      pageSize: 15,
    },
  },
  remoteFetchFn: fetchRows,
});

const selectedTestCaseMap = computed(
  () => props.selectedTestCaseMap ?? internalSelectedTestCaseMap.value
);
const loadedIds = computed(() => currentRows.value.map(testCaseId).filter(Boolean));
const loadedSelectedCount = computed(() => currentRows.value.filter((row) => checked(row)).length);
const headerChecked = computed<boolean | "indeterminate">(() => {
  if (loadedIds.value.length === 0) {
    return false;
  }
  if (loadedSelectedCount.value === 0) {
    return false;
  }
  return loadedSelectedCount.value === loadedIds.value.length ? true : "indeterminate";
});

watchDebounced(
  searchText,
  () => {
    void testCaseTable.refresh(true);
  },
  { debounce: 300, maxWait: 800 }
);

watch(typeFilter, () => {
  void testCaseTable.refresh(true);
});

watch(
  () => props.entityLink,
  () => {
    void testCaseTable.refresh(true);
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
  if (!props.entityLink) {
    return emptyResult(page, page_size);
  }

  try {
    const response = await metadataClient.api.dataQuality.listTestCases({
      entityLink: props.entityLink,
      fields: ["testCaseResult"],
      include: "non-deleted",
      includeAllTests: true,
      page,
      q: searchText.value.trim() ? `*${searchText.value.trim()}*` : undefined,
      signal,
      size: page_size,
      sortField: "testCaseResult.timestamp",
      sortType: "desc",
      testCaseType: typeFilter.value,
    });
    currentRows.value = response.items;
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
    return emptyResult(page, page_size);
  }
}

function emptyResult(page: number, pageSize: number): SuccessExtra<TestCase[]> {
  currentRows.value = [];
  return {
    data: [],
    page,
    page_size: pageSize,
    total: 0,
  };
}

function testCaseId(testCase: TestCase) {
  return testCase.id ?? testCase.fullyQualifiedName ?? testCase.name;
}

function testCaseDisplayName(testCase: TestCase) {
  return testCase.displayName || testCase.name || testCase.fullyQualifiedName || "-";
}

function checked(testCase: TestCase) {
  return props.includeIds.includes(testCaseId(testCase));
}

function toggle(testCase: TestCase, value: boolean) {
  if (props.disabled) {
    return;
  }

  const id = testCaseId(testCase);
  const nextIds = value
    ? [...new Set([...props.includeIds, id])]
    : props.includeIds.filter((item) => item !== id);
  const nextSelected = new Map(selectedTestCaseMap.value);
  if (value) {
    nextSelected.set(id, testCase);
  } else {
    nextSelected.delete(id);
  }

  emit("update:includeIds", nextIds);
  emitSelectedTestCaseMap(nextSelected);
}

function toggleLoaded(value: boolean | "indeterminate") {
  if (props.disabled) {
    return;
  }

  const checked = value === true;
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

function renderSelectCell(testCase: TestCase) {
  return renderCheckboxCell(
    h(Checkbox, {
      "aria-label": `选择检查项 ${testCaseDisplayName(testCase)}`,
      disabled: props.disabled,
      modelValue: checked(testCase),
      "onUpdate:modelValue": (value: boolean | "indeterminate") => toggle(testCase, value === true),
    })
  );
}

function renderHeaderSelectCell() {
  return renderCheckboxCell(
    h(Checkbox, {
      "aria-label": "选择当前页检查项",
      disabled: props.disabled || loadedIds.value.length === 0,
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
}

function statusLabel(status?: string) {
  const normalized = String(status ?? "").toLowerCase();
  if (normalized === "success") {
    return "成功";
  }
  if (normalized === "failed") {
    return "失败";
  }
  if (normalized === "aborted") {
    return "已中止";
  }
  return "--";
}

function statusClass(status?: string) {
  const normalized = String(status ?? "").toLowerCase();
  if (normalized === "success") {
    return "border-transparent bg-emerald-600 text-white";
  }
  return "";
}

function statusVariant(status?: string) {
  const normalized = String(status ?? "").toLowerCase();
  if (normalized === "failed") {
    return "destructive";
  }
  if (normalized === "aborted" || !normalized) {
    return "secondary";
  }
  return "outline";
}

function isAbortError(error: unknown) {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && (error.name === "AbortError" || /aborted/i.test(error.message)))
  );
}
</script>
