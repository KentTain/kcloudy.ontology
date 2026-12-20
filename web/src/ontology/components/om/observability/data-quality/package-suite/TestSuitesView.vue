<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { BrushCleaningIcon, RefreshCwIcon, SearchIcon } from "lucide-vue-next";
import { h, nextTick, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  INITIAL_TEST_SUMMARY,
  metadataClient,
  type SuccessExtra,
  type TestSuite,
  type TestSummary,
} from "@/ontology/api/om";
import ApiSearchFilterDropdown, {
  type ApiSearchOptionMapper,
} from "@/ontology/components/om/search/ApiSearchFilterDropdown.vue";
import type {
  SearchFilterField,
  SearchFilterOption,
} from "@/ontology/components/om/search/search-filter.types";
import DataQualitySummaryPanel from "../DataQualitySummaryPanel.vue";
import {
  buildDashboardMustFilters,
  buildReportQuery,
  entityDisplayName,
  getOwnersText,
  isAbortError,
  mergeSummary,
  TEST_SUITE_SUB_TABS,
  type TestSuiteSubTab,
  transformStatusRows,
} from "../data-quality-utils";
import PackageSuiteFormDialog from "./PackageSuiteFormDialog.vue";

const props = defineProps<{
  createOpen?: boolean;
}>();

const emit = defineEmits<{
  "update:createOpen": [value: boolean];
}>();

const route = useRoute();
const router = useRouter();
const activeSubTab = ref<TestSuiteSubTab>(
  isSubTab(route.query.subTab) ? route.query.subTab : "table-suites"
);
const initialOwner = typeof route.query.owner === "string" ? route.query.owner : "";
const owner = ref<SearchFilterOption[]>(
  initialOwner ? [{ key: initialOwner, label: initialOwner }] : []
);
const searchText = ref(typeof route.query.searchValue === "string" ? route.query.searchValue : "");
const summary = ref<TestSummary>(INITIAL_TEST_SUMMARY);
const summaryLoading = ref(false);
let searchTimer: ReturnType<typeof setTimeout> | undefined;

const ownerField: SearchFilterField = {
  key: "owner",
  label: "所有者",
  singleSelect: true,
};
const ownerQueryFilter: Record<string, unknown> = {
  query: {
    bool: {
      minimum_should_match: 1,
      should: [{ term: { isBot: "false" } }, { match: { teamType: "Group" } }],
    },
  },
};

/** 将用户和团队搜索结果转换为所有者筛选项。 */
const ownerOptionMapper: ApiSearchOptionMapper = (source) => {
  if (source.isBot === true || source.isBot === "true") {
    return null;
  }

  const key = getSourceString(source, ["name", "fullyQualifiedName", "id"]);
  if (!key) {
    return null;
  }

  return {
    description: source.entityType === "team" ? "团队" : "用户",
    key,
    label: getSourceString(source, ["displayName", "name", "fullyQualifiedName"]) ?? key,
  };
};

const createDialogOpen = ref(props.createOpen ?? false);
watch(
  () => props.createOpen,
  (value) => {
    createDialogOpen.value = value ?? false;
  }
);
watch(createDialogOpen, (value) => emit("update:createOpen", value));

const columns: ColumnDef<TestSuite>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 300,
  },
  {
    accessorKey: "summary",
    cell: ({ row }) => h("span", { class: "font-medium" }, row.original.summary?.total ?? 0),
    header: "测试数",
    size: 90,
  },
  {
    accessorKey: "success",
    cell: ({ row }) => renderSuccessCell(row.original),
    header: "成功率",
    size: 180,
  },
  {
    accessorKey: "owners",
    cell: ({ row }) =>
      h("span", { class: "text-sm text-muted-foreground" }, getOwnersText(row.original.owners)),
    header: "所有者",
    size: 120,
  },
];

const table = useDataTable<TestSuite>({
  columns,
  remoteFetchFn: fetchRows,
});

watch([activeSubTab, owner, searchText], () => {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    updateQuery();
    void refresh(true);
  }, 250);
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<TestSuite[]>> {
  try {
    const response = await metadataClient.api.dataQuality.listTestSuites({
      fields: ["owners", "summary"],
      includeEmptyTestSuites: activeSubTab.value !== "table-suites",
      owner: owner.value[0]?.key,
      page,
      q: searchText.value.trim() ? `*${searchText.value.trim()}*` : undefined,
      signal,
      size: page_size,
      sortField: "lastResultTimestamp",
      sortType: "desc",
      testSuiteType: activeSubTab.value === "table-suites" ? "basic" : "logical",
    });

    return {
      data: response.items,
      page: response.page,
      page_size: response.size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "测试集列表加载失败");
    }
    throw error;
  }
}

async function refresh(firstPage = false) {
  await nextTick();
  await table.refresh(firstPage);
}

async function refreshSummary() {
  summaryLoading.value = true;
  try {
    const must = buildDashboardMustFilters({});
    const response = await metadataClient.api.dataQuality.fetchDataQualityReport({
      aggregationQuery: "bucketName=status:aggType=terms:field=testCaseResult.testCaseStatus",
      index: "testCase",
      q: buildReportQuery(must),
    });
    const statusSummary = transformStatusRows(response.data);
    summary.value = mergeSummary(statusSummary);
  } catch {
    summary.value = INITIAL_TEST_SUMMARY;
  } finally {
    summaryLoading.value = false;
  }
}

function updateQuery() {
  const query: Record<string, string> = {
    subTab: activeSubTab.value,
    tab: "test-suites",
  };
  if (owner.value[0]?.key) query.owner = owner.value[0].key;
  if (searchText.value.trim()) query.searchValue = searchText.value.trim();
  void router.replace({ query });
}

function resetFilters() {
  owner.value = [];
  searchText.value = "";
}

/** 从搜索结果中提取首个有效字符串字段。 */
function getSourceString(source: Record<string, unknown>, keys: string[]): string | undefined {
  for (const key of keys) {
    const value = source[key];
    if (typeof value === "string" && value.trim()) {
      return value;
    }
    if (typeof value === "number") {
      return String(value);
    }
  }

  return undefined;
}

/** 构建所有者模糊搜索表达式。 */
function buildOwnerQuery(value: string) {
  return value ? `*${value}*` : "*";
}

function isSubTab(value: unknown): value is TestSuiteSubTab {
  return value === "table-suites" || value === "bundle-suites";
}

function renderNameCell(suite: TestSuite) {
  const tableFqn = suite.basic ? suite.basicEntityReference?.fullyQualifiedName : undefined;
  const label = suite.basic
    ? (tableFqn ?? entityDisplayName(suite.basicEntityReference))
    : entityDisplayName(suite);
  return h("div", { class: "min-w-0" }, [
    renderEllipsisText(
      label,
      "truncate font-medium text-foreground",
      tableFqn ? `/ontology/database-table/${encodeURIComponent(tableFqn)}` : undefined
    ),
    renderEllipsisText(
      suite.fullyQualifiedName ?? suite.name,
      "mt-0.5 truncate text-xs text-muted-foreground"
    ),
  ]);
}

function renderEllipsisText(text: string, className: string, to?: string) {
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 overflow-hidden text-ellipsis whitespace-nowrap ${className}`,
      content: escapeTooltipContent(text),
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () =>
      to
        ? h(
            RouterLink,
            { class: "block truncate hover:text-primary hover:underline", to },
            () => text
          )
        : text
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

function renderSuccessCell(suite: TestSuite) {
  const total = suite.summary?.total ?? 0;
  const success = suite.summary?.success ?? 0;
  const percent = total > 0 ? Math.round((success / total) * 100) : 0;
  return h("div", { class: " w-[90%] flex items-center gap-2" }, [
    h(Progress, { modelValue: percent }),
    h("div", { class: "flex gap-2 text-xs text-muted-foreground" }, [
      h("span", null, `${percent}%`),
      h("span", null, `(${success}/${total})`),
    ]),
  ]);
}

refreshSummary();
</script>

<template>
  <div class="grid min-w-0 gap-4">
    <div class="rounded-lg border bg-background p-4">
      <div class="mb-3 flex items-center justify-between gap-3">
        <div>
          <h2 class="text-base font-semibold">测试集过滤</h2>
          <p class="text-xs text-muted-foreground">所有者过滤会刷新表套件和包套件列表。</p>
        </div>
      </div>
      <div class="flex flex-wrap gap-2">
        <ApiSearchFilterDropdown
          show-selected-value
          single-select
          :field="ownerField"
          :index="['user', 'team']"
          :option-mapper="ownerOptionMapper"
          :query-builder="buildOwnerQuery"
          :query-filter="ownerQueryFilter"
          :selected-keys="owner"
          @update:selected-keys="(value) => (owner = value)" />
        <Button type="button" @click="resetFilters">
          <BrushCleaningIcon class="size-4" />
          重置
        </Button>
      </div>
    </div>

    <DataQualitySummaryPanel :loading="summaryLoading" :summary="summary" />

    <div class="flex min-h-140 min-w-0 flex-col bg-background">
      <div class="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <Tabs v-model="activeSubTab">
          <TabsList>
            <TabsTrigger v-for="tab in TEST_SUITE_SUB_TABS" :key="tab.value" :value="tab.value">{{ tab.label }}</TabsTrigger>
          </TabsList>
        </Tabs>
        <div class="flex gap-2">
          <div class="relative w-full md:w-80">
            <SearchIcon class="absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input class="pl-8" v-model="searchText" :placeholder="activeSubTab === 'table-suites' ? '搜索表套件' : '搜索包套件'" />
          </div>
          <Button type="button" variant="outline" @click="refresh(false)">
            <RefreshCwIcon class="size-4" />
          </Button>
        </div>
      </div>
      <div class="min-w-0 flex-1 overflow-hidden">
        <DataTable fixed-layout :data-table="table" />
      </div>
      <div
        class="mt-3 rounded-md border border-dashed p-3 text-sm text-muted-foreground"
        v-if="activeSubTab === 'bundle-suites' && !searchText && !owner.length">
        包套件为空时，可使用右上角“添加包套件”创建 Logical Test Suite。
      </div>
    </div>

    <PackageSuiteFormDialog v-model:open="createDialogOpen" @created="() => { refresh(true); refreshSummary(); }" />
  </div>
</template>
