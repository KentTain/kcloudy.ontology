<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4  md:p-5 pb-0 md:pb-0">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div class="min-w-0 space-y-1">
          <h1 class="truncate text-xl font-semibold tracking-normal">测试库</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">维护可复用的数据质量测试定义，按实体类型和测试平台筛选并管理启用状态。</p>
        </div>
      </header>

      <div class="flex min-h-0 flex-1 flex-col gap-4 overflow-hidden">
        <div class="flex shrink-0 flex-wrap items-center justify-between gap-2">
          <div class="flex flex-1 flex-wrap items-center gap-2">
            <Select
              class="w-full sm:w-44"
              placeholder="实体类型"
              trigger-class="w-full sm:w-44"
              v-model="entityTypeFilter"
              :options="entityTypeFilterOptions"
              :searchable="false" />
            <Select
              class="w-full sm:w-56"
              placeholder="测试平台"
              trigger-class="w-full sm:w-56"
              v-model="testPlatformFilter"
              :options="testPlatformFilterOptions"
              :searchable="false" />
            <Button size="sm" type="button" variant="ghost" v-if="hasActiveFilters" @click="resetFilters">清空过滤</Button>
          </div>

          <Button type="button" @click="openCreateDialog">
            <PlusIcon class="size-4" />
            添加测试定义
          </Button>
          <Button aria-label="刷新测试定义列表" type="button" variant="outline" @click="refreshTable(false)">
            <RefreshCwIcon class="size-4" />
            刷新
          </Button>
        </div>
        <DataTable fixed-layout :data-table="testDefinitionAlonTable" />
      </div>

      <TestDefinitionDialog ref="dialogRef" @saved="onDialogSaved" />
    </div>
  </main>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import {
  CirclePowerIcon,
  FlaskConicalIcon,
  MoreHorizontalIcon,
  PlusIcon,
  RefreshCwIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, h, nextTick, ref, shallowRef, watch } from "vue";
import { toast } from "vue-sonner";
import { DataTable, Select, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  metadataClient,
  type SuccessExtra,
  type TestDefinition,
  type TestEntityType,
  type TestPlatform,
} from "@/ontology/api/om";
import TestDefinitionDialog from "@/ontology/components/om/observability/test-library/TestDefinitionDialog.vue";
import {
  canDeleteTestDefinition,
  canEditTestDefinition,
  canToggleTestDefinition,
  entityTypeOptions,
  getDataQualityDimensionLabel,
  getEntityTypeLabel,
  getTestPlatformLabel,
  isTestDefinitionEnabled,
  type TestLibraryOption,
  testDefinitionDisplayName,
  testPlatformOptions,
} from "@/ontology/components/om/observability/test-library/test-library-options";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({
  name: "TestLibraryPage",
});

type AllFilterValue = "all";

const entityTypeFilterOptions: TestLibraryOption<AllFilterValue | TestEntityType>[] = [
  { label: "全部实体", value: "all" },
  ...entityTypeOptions,
];
const testPlatformFilterOptions: TestLibraryOption<AllFilterValue | TestPlatform>[] = [
  { label: "全部平台", value: "all" },
  ...testPlatformOptions,
];

const messageBox = useMessageBox();
const dialogRef = ref<InstanceType<typeof TestDefinitionDialog>>();
const dialogMode = ref<"create" | "edit">("create");
const entityTypeFilter = ref<AllFilterValue | TestEntityType>("all");
const testPlatformFilter = ref<AllFilterValue | TestPlatform>("all");
const operatingIds = shallowRef(new Set<string>());
const cursorsByPage = new Map<number, { after?: string; before?: string }>();
let lastFetchedPage = 1;

const hasActiveFilters = computed(
  () => entityTypeFilter.value !== "all" || testPlatformFilter.value !== "all"
);

const columns: ColumnDef<TestDefinition>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 200,
  },
  {
    accessorKey: "description",
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    size: 200,
  },
  {
    accessorKey: "entityType",
    cell: ({ row }) =>
      h(Badge, { class: "h-6 rounded-md px-2", variant: "outline" }, () =>
        getEntityTypeLabel(row.original.entityType)
      ),
    header: "实体类型",
    size: 90,
  },
  {
    accessorKey: "testPlatforms",
    cell: ({ row }) => renderPlatformsCell(row.original.testPlatforms),
    header: "测试平台",
    size: 160,
  },
  {
    accessorKey: "dataQualityDimension",
    cell: ({ row }) =>
      h(
        "span",
        {
          class: row.original.dataQualityDimension ? "" : "text-muted-foreground",
        },
        getDataQualityDimensionLabel(row.original.dataQualityDimension)
      ),
    header: "质量维度",
    size: 120,
  },
  {
    accessorKey: "enabled",
    cell: ({ row }) => renderEnabledCell(row.original),
    header: "启用状态",
    size: 100,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 120,
  },
];

const testDefinitionAlonTable = useDataTable<TestDefinition>({
  columns,
  initialState: {
    pagination: {
      pageIndex: 0,
      pageSize: 10,
    },
    columnPinning: { start: [], end: ["actions"] },
  },
  remoteFetchFn: fetchRows,
});

watch([entityTypeFilter, testPlatformFilter], () => {
  resetPaginationCursors();
  void refreshTable(true);
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<TestDefinition[]>> {
  try {
    const response = await fetchCursorPage(page, page_size, signal);

    return {
      data: response.items,
      page: response.page,
      page_size: response.size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "测试定义列表加载失败");
    }
    throw error;
  }
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

async function refreshTable(firstPage = false) {
  await nextTick();
  await testDefinitionAlonTable.refresh(firstPage);
}

function resetFilters() {
  const hadActiveFilters = hasActiveFilters.value;
  entityTypeFilter.value = "all";
  testPlatformFilter.value = "all";
  if (!hadActiveFilters) {
    resetPaginationCursors();
    void refreshTable(true);
  }
}

function resetPaginationCursors() {
  cursorsByPage.clear();
  lastFetchedPage = 1;
}

function cursorParamsForPage(page: number) {
  if (page <= 1) {
    return {};
  }

  if (page < lastFetchedPage) {
    return { before: cursorsByPage.get(page + 1)?.before };
  }

  return { after: cursorsByPage.get(page - 1)?.after };
}

function hasCursor(cursor: { after?: string; before?: string }) {
  return Boolean(cursor.after || cursor.before);
}

function nearestKnownPageBefore(page: number) {
  return [...cursorsByPage.entries()]
    .filter(([knownPage, cursor]) => knownPage < page && Boolean(cursor.after))
    .sort(([left], [right]) => right - left)[0]?.[0];
}

async function fetchCursorPage(page: number, pageSize: number, signal: AbortSignal) {
  if (page <= 1) {
    return requestTestDefinitionPage(page, pageSize, signal);
  }

  const directCursor = cursorParamsForPage(page);
  if (hasCursor(directCursor)) {
    return requestTestDefinitionPage(page, pageSize, signal, directCursor);
  }

  let currentPage = nearestKnownPageBefore(page) ?? 1;
  let response =
    currentPage === 1 && !cursorsByPage.has(1)
      ? await requestTestDefinitionPage(1, pageSize, signal)
      : undefined;

  for (let nextPage = currentPage + 1; nextPage <= page; nextPage += 1) {
    const after = cursorsByPage.get(nextPage - 1)?.after;
    if (!after) {
      break;
    }
    response = await requestTestDefinitionPage(nextPage, pageSize, signal, {
      after,
    });
    currentPage = nextPage;
  }

  return response ?? requestTestDefinitionPage(currentPage, pageSize, signal);
}

async function requestTestDefinitionPage(
  page: number,
  pageSize: number,
  signal: AbortSignal,
  cursor: { after?: string; before?: string } = {}
) {
  const response = await metadataClient.api.testLibrary.listTestDefinitions({
    ...cursor,
    entityType: entityTypeFilter.value === "all" ? undefined : entityTypeFilter.value,
    page,
    signal,
    size: pageSize,
    testPlatform: testPlatformFilter.value === "all" ? undefined : testPlatformFilter.value,
  });

  cursorsByPage.set(page, response.paging ?? {});
  lastFetchedPage = page;
  return response;
}

function openCreateDialog() {
  dialogMode.value = "create";
  dialogRef.value?.openCreateDialog();
}

function openEditDialog(testDefinition: TestDefinition) {
  if (!canEditTestDefinition(testDefinition)) {
    toast.error("系统测试定义不允许编辑");
    return;
  }

  dialogMode.value = "edit";
  dialogRef.value?.openEditDialog(testDefinition);
}

function renderNameCell(testDefinition: TestDefinition) {
  const name = testDefinitionDisplayName(testDefinition);
  const subtitle =
    testDefinition.fullyQualifiedName && testDefinition.fullyQualifiedName !== name
      ? testDefinition.fullyQualifiedName
      : testDefinition.name !== name
        ? testDefinition.name
        : "";

  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "div",
      {
        class: "flex size-8 shrink-0 items-center justify-center rounded-md bg-muted",
      },
      [h(FlaskConicalIcon, { class: "size-4" })]
    ),
    h("div", { class: "min-w-0 flex-1" }, [
      renderEllipsisText(name, "truncate font-medium text-foreground"),
      subtitle
        ? renderEllipsisText(subtitle, "mt-0.5 truncate text-xs text-muted-foreground")
        : undefined,
    ]),
  ]);
}

function renderDescriptionCell(description?: string) {
  if (!description?.trim()) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return renderEllipsisText(description, "truncate text-sm text-muted-foreground");
}

function renderEllipsisText(text: string, className: string) {
  return h(
    SmartTooltip,
    {
      class: `block w-full max-w-full min-w-0 ${className}`,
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

function renderPlatformsCell(platforms: TestPlatform[] | undefined) {
  if (!platforms || platforms.length === 0) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  const [firstPlatform, ...restPlatforms] = platforms;
  if (!firstPlatform) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }
  const platformLabel = platforms.map(getTestPlatformLabel).join("、");

  return h(
    "div",
    {
      class: "flex max-w-56 min-w-0 items-center gap-1",
      title: platformLabel,
    },
    [
      h(
        Badge,
        {
          class: "max-w-40 justify-start truncate rounded-md",
          variant: firstPlatform === "OpenMetadata" ? "secondary" : "outline",
        },
        () => getTestPlatformLabel(firstPlatform)
      ),
      restPlatforms.length > 0
        ? h(
            SmartTooltip,
            {
              class: "shrink-0",
              content: escapeTooltipContent(platformLabel),
              contentClass: "max-w-sm",
            },
            () =>
              h(
                "span",
                { class: "cursor-default text-xs text-muted-foreground" },
                `+${restPlatforms.length}`
              )
          )
        : undefined,
    ]
  );
}

function renderEnabledCell(testDefinition: TestDefinition) {
  const enabled = isTestDefinitionEnabled(testDefinition);
  const className = enabled
    ? "h-6 rounded-md border-emerald-200 bg-emerald-50 px-2 text-emerald-700"
    : "h-6 rounded-md border-amber-200 bg-amber-50 px-2 text-amber-700";

  return h(Badge, { class: className, variant: "outline" }, () => (enabled ? "已启用" : "已禁用"));
}

function renderActionsCell(testDefinition: TestDefinition) {
  const operating = isOperating(testDefinition);
  const enabled = isTestDefinitionEnabled(testDefinition);
  const editDisabled = operating || !canEditTestDefinition(testDefinition);
  const toggleDisabled = operating || !canToggleTestDefinition(testDefinition);
  const deleteDisabled = operating || !canDeleteTestDefinition(testDefinition);

  return h("div", { class: "flex items-center gap-1" }, [
    h(
      Button,
      {
        class: "h-8 px-0",
        disabled: editDisabled,
        onClick: () => openEditDialog(testDefinition),
        type: "button",
        variant: "link",
      },
      () => "编辑"
    ),
    h(DropdownMenu, null, () => [
      h(DropdownMenuTrigger, { asChild: true }, () =>
        h(
          Button,
          {
            "aria-label": `更多操作 ${testDefinitionDisplayName(testDefinition)}`,
            class: "size-8 p-0",
            disabled: operating,
            type: "button",
            variant: "ghost",
          },
          () => h(MoreHorizontalIcon, { class: "size-4" })
        )
      ),
      h(DropdownMenuContent, { align: "end" }, () => [
        h(
          DropdownMenuItem,
          {
            disabled: toggleDisabled,
            onClick: () => toggleEnabled(testDefinition),
          },
          () => [h(CirclePowerIcon, { class: "size-4" }), enabled ? "禁用" : "启用"]
        ),
        h(
          DropdownMenuItem,
          {
            disabled: deleteDisabled,
            onClick: () => openDeleteConfirm(testDefinition),
            variant: "destructive",
          },
          () => [h(Trash2Icon, { class: "size-4" }), "删除"]
        ),
      ]),
    ]),
  ]);
}

function isOperating(testDefinition: TestDefinition) {
  return Boolean(testDefinition.id && operatingIds.value.has(testDefinition.id));
}

function setOperating(testDefinition: TestDefinition, operating: boolean) {
  if (!testDefinition.id) {
    return;
  }

  const next = new Set(operatingIds.value);
  if (operating) {
    next.add(testDefinition.id);
  } else {
    next.delete(testDefinition.id);
  }
  operatingIds.value = next;
}

async function toggleEnabled(testDefinition: TestDefinition) {
  if (!canToggleTestDefinition(testDefinition)) {
    toast.error("外部测试定义不支持启用或禁用");
    return;
  }

  const nextEnabled = !isTestDefinitionEnabled(testDefinition);
  setOperating(testDefinition, true);
  try {
    await metadataClient.api.testLibrary.setTestDefinitionEnabled(testDefinition, nextEnabled);
    toast.success(nextEnabled ? "测试定义已启用" : "测试定义已禁用");
    await refreshTable(false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "更新启用状态失败");
  } finally {
    setOperating(testDefinition, false);
  }
}

function openDeleteConfirm(testDefinition: TestDefinition) {
  if (!canDeleteTestDefinition(testDefinition)) {
    toast.error("系统测试定义不允许删除");
    return;
  }

  const fullyQualifiedName = testDefinition.fullyQualifiedName ?? testDefinition.name;
  if (!fullyQualifiedName) {
    toast.error("测试定义缺少 fullyQualifiedName，无法删除");
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void deleteTestDefinition(testDefinition, fullyQualifiedName).finally(done);
    },
    confirmText: "删除",
    content: `确定删除测试定义「${testDefinitionDisplayName(testDefinition)}」吗？删除后可能影响基于该定义创建的测试用例。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteTestDefinition(testDefinition: TestDefinition, fullyQualifiedName: string) {
  setOperating(testDefinition, true);
  try {
    await metadataClient.api.testLibrary.deleteTestDefinitionByFqn(fullyQualifiedName, {
      hardDelete: true,
      recursive: true,
    });
    toast.success("测试定义已删除");
    await refreshTable(true);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除测试定义失败");
  } finally {
    setOperating(testDefinition, false);
  }
}

function onDialogSaved() {
  void refreshTable(dialogMode.value === "create");
}
</script>
