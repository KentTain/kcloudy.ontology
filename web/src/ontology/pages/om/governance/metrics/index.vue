<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5 md:pb-0">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div class="min-w-0 space-y-1">
          <h1 class="truncate text-xl font-semibold tracking-normal">业务指标</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">管理业务指标、统计口径、计算表达式及关联治理信息，并以治理目标跟踪达成情况。</p>
        </div>
        <div v-if="activeTab === 'metrics'" class="flex shrink-0 flex-wrap items-center gap-2">
          <Button type="button" @click="openCreateDialog">
            <PlusIcon class="size-4" />
            新增指标
          </Button>
          <Button aria-label="刷新指标列表" type="button" variant="outline" @click="refreshTable(false)">
            <RefreshCwIcon class="size-4" />
            刷新
          </Button>
        </div>
      </header>

      <Tabs v-model="activeTab" class="flex min-h-0 flex-1 flex-col gap-3">
        <TabsList class="w-fit shrink-0" data-testid="metrics-tabs">
          <TabsTrigger value="metrics">业务指标</TabsTrigger>
          <TabsTrigger data-testid="metrics-tab-kpis" value="kpis">治理目标</TabsTrigger>
        </TabsList>

        <TabsContent class="flex min-h-0 flex-1 flex-col overflow-hidden" value="metrics">
          <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
            <DataTable fixed-layout :data-table="metricAlonTable" />
          </div>
        </TabsContent>

        <TabsContent class="min-h-0 flex-1 overflow-y-auto" value="kpis">
          <GovernanceKpiPanel />
        </TabsContent>
      </Tabs>

      <MetricDialog ref="dialogRef" @saved="onDialogSaved" />
      <MetricAnnouncementDrawer v-model:open="announcementDrawerOpen" :metric="announcementMetric" />
    </div>
  </main>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import {
  CircleGaugeIcon,
  MessageSquareTextIcon,
  MoreHorizontalIcon,
  PlusIcon,
  RefreshCwIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, h, nextTick, ref, shallowRef } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { DataTable, SmartTooltip, useDataTable } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { type Metric, metadataClient, type SuccessExtra, type TagLabel } from "@/ontology/api/om";
import GovernanceKpiPanel from "@/ontology/components/om/governance/metrics/GovernanceKpiPanel.vue";
import MetricAnnouncementDrawer from "@/ontology/components/om/governance/metrics/MetricAnnouncementDrawer.vue";
import MetricDialog from "@/ontology/components/om/governance/metrics/MetricDialog.vue";
import {
  getMetricGranularityLabel,
  getMetricTypeLabel,
} from "@/ontology/components/om/governance/metrics/metric-options";
import {
  entityReferencesText,
  metricDisplayName,
  metricFqn,
  splitMetricTags,
  tagDisplayName,
} from "@/ontology/components/om/governance/metrics/metric-utils";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({
  name: "MetricsPage",
});

const route = useRoute();
const router = useRouter();

// T3：治理目标迁页内 Tab——Tab 状态经 ?tab= 同步供洞察域旧路径 redirect 落准
const activeTab = computed<"metrics" | "kpis">({
  get: () => (route.query.tab === "kpis" ? "kpis" : "metrics"),
  set: (value) => {
    void router.replace({
      query: { ...route.query, tab: value === "metrics" ? undefined : value },
    });
  },
});

const messageBox = useMessageBox();
const dialogRef = ref<InstanceType<typeof MetricDialog>>();
const announcementDrawerOpen = ref(false);
const announcementMetric = ref<Metric>();
const operatingIds = shallowRef(new Set<string>());

const columns: ColumnDef<Metric>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 160,
  },
  {
    accessorKey: "description",
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    size: 200,
  },
  {
    accessorKey: "tags",
    cell: ({ row }) => renderTagListCell(splitMetricTags(row.original.tags).tags),
    header: "标签",
    size: 140,
  },
  {
    accessorKey: "glossary",
    cell: ({ row }) => renderTagListCell(splitMetricTags(row.original.tags).glossaryTerms),
    header: "术语",
    size: 140,
  },
  {
    accessorKey: "owners",
    cell: ({ row }) => renderOwnerCell(row.original),
    header: "负责人",
    size: 140,
  },
  {
    accessorKey: "granularity",
    cell: ({ row }) =>
      renderOptionalText(
        row.original.granularity,
        getMetricGranularityLabel(row.original.granularity)
      ),
    header: "粒度",
    size: 100,
  },
  {
    accessorKey: "metricType",
    cell: ({ row }) =>
      renderOptionalText(row.original.metricType, getMetricTypeLabel(row.original.metricType)),
    header: "指标类型",
    size: 120,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 120,
  },
];

const metricAlonTable = useDataTable<Metric>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: fetchRows,
});

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<Metric[]>> {
  try {
    const response = await metadataClient.api.metrics.listMetrics({
      fields: ["owners", "tags"],
      include: "all",
      page,
      signal,
      size: page_size,
    });

    return {
      data: response.items,
      page: response.page,
      page_size: response.size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "指标列表加载失败");
    }
    throw error;
  }
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

async function refreshTable(firstPage = false) {
  await nextTick();
  await metricAlonTable.refresh(firstPage);
}

function openCreateDialog() {
  dialogRef.value?.openCreateDialog();
}

function openEditDialog(metric: Metric) {
  if (metric.deleted) {
    toast.error("已删除指标不允许编辑");
    return;
  }

  dialogRef.value?.openEditDialog(metric);
}

function openAnnouncementDrawer(metric: Metric) {
  if (!metric.fullyQualifiedName && !metric.name) {
    toast.error("指标缺少 fullyQualifiedName，无法加载公告");
    return;
  }

  announcementMetric.value = metric;
  announcementDrawerOpen.value = true;
}

function renderNameCell(metric: Metric) {
  const name = metricDisplayName(metric);
  const subtitle =
    metric.fullyQualifiedName && metric.fullyQualifiedName !== name
      ? metric.fullyQualifiedName
      : metric.name !== name
        ? metric.name
        : "";

  const target = `/ontology/governance/metrics/${encodeURIComponent(metricFqn(metric))}`;

  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "div",
      {
        class: "flex size-8 shrink-0 items-center justify-center rounded-md bg-muted",
      },
      [h(CircleGaugeIcon, { class: "size-4" })]
    ),
    h("div", { class: "min-w-0 flex-1" }, [
      h(
        RouterLink,
        {
          class:
            "block min-w-0 truncate font-medium text-foreground group-hover:text-primary group-hover:underline",
          title: name,
          to: target,
        },
        () => name
      ),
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

function renderOwnerCell(metric: Metric) {
  const text = entityReferencesText(metric.owners);
  if (text === "--") {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return renderEllipsisText(text, "truncate text-sm text-muted-foreground");
}

function renderOptionalText(value: unknown, label: string) {
  if (!value) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return h(Badge, { class: "h-6 rounded-lg px-2 leading-5", variant: "outline" }, () => label);
}

function renderTagListCell(tags: TagLabel[]) {
  if (tags.length === 0) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  const [firstTag, ...restTags] = tags;
  if (!firstTag) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  const restLabel = restTags.map(tagDisplayName).join("、");

  return h(
    "div",
    {
      class: "flex max-w-44 min-w-0 items-center gap-1",
      title: tags.map(tagDisplayName).join("、"),
    },
    [
      h(
        Badge,
        {
          class: "max-w-32 justify-start truncate rounded-md",
          variant: "outline",
        },
        () => tagDisplayName(firstTag)
      ),
      restTags.length > 0
        ? h(
            SmartTooltip,
            {
              content: escapeTooltipContent(restLabel),
              contentClass: "max-w-sm",
            },
            () =>
              h(Badge, { class: "rounded-md", variant: "secondary" }, () => `+${restTags.length}`)
          )
        : undefined,
    ]
  );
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

function renderActionsCell(metric: Metric) {
  const operating = isOperating(metric);
  const editDisabled = operating || metric.deleted;
  const deleteDisabled = operating || metric.deleted;

  return h("div", { class: "flex items-center gap-1" }, [
    h(
      Button,
      {
        class: "h-8 px-0",
        disabled: editDisabled,
        onClick: () => openEditDialog(metric),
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
            "aria-label": `更多操作 ${metricDisplayName(metric)}`,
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
            disabled: operating,
            onClick: () => openAnnouncementDrawer(metric),
          },
          () => [h(MessageSquareTextIcon, { class: "size-4" }), "公告"]
        ),
        h(
          DropdownMenuItem,
          {
            disabled: deleteDisabled,
            onClick: () => openDeleteConfirm(metric),
            variant: "destructive",
          },
          () => [h(Trash2Icon, { class: "size-4" }), "删除"]
        ),
      ]),
    ]),
  ]);
}

function isOperating(metric: Metric) {
  return Boolean(metric.id && operatingIds.value.has(metric.id));
}

function setOperating(metric: Metric, operating: boolean) {
  if (!metric.id) {
    return;
  }

  const next = new Set(operatingIds.value);
  if (operating) {
    next.add(metric.id);
  } else {
    next.delete(metric.id);
  }
  operatingIds.value = next;
}

function openDeleteConfirm(metric: Metric) {
  if (metric.deleted) {
    toast.error("已删除指标不允许重复删除");
    return;
  }
  if (!metric.id) {
    toast.error("指标缺少 id，无法删除");
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void deleteMetric(metric).finally(done);
    },
    confirmText: "删除",
    content: `确定删除指标「${metricDisplayName(metric)}」吗？删除后不可恢复。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteMetric(metric: Metric) {
  if (!metric.id) {
    return;
  }

  setOperating(metric, true);
  try {
    await metadataClient.api.metrics.deleteMetric(metric.id, {
      hardDelete: true,
      recursive: true,
    });
    toast.success("指标已删除");
    await refreshTable(true);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除指标失败");
  } finally {
    setOperating(metric, false);
  }
}

function onDialogSaved() {
  void refreshTable(true);
}
</script>
