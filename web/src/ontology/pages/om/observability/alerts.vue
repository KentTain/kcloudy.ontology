<script lang="ts" setup>
import type { ColumnDef } from "@/components";
import {
  BellIcon,
  MoreHorizontalIcon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, h, nextTick, ref, shallowRef, watch } from "vue";
import { RouterLink, RouterView, useRoute, useRouter } from "vue-router";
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
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { type EventSubscription, metadataClient, type SuccessExtra } from "@/ontology/api/om";
import AlertFormDialog from "@/ontology/components/om/observability/alerts/AlertFormDialog.vue";
import {
  alertDisplayName,
  destinationTypeLabel,
  isSystemProvider,
  providerLabel,
} from "@/ontology/components/om/observability/alerts/alert-options";
import NotificationSettingsPanel from "@/ontology/components/om/observability/alerts/NotificationSettingsPanel.vue";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({
  name: "AlertsPage",
});

const dialogRef = ref<InstanceType<typeof AlertFormDialog>>();
const route = useRoute();
const router = useRouter();
const searchText = ref("");
const messageBox = useMessageBox();
const operatingIds = shallowRef(new Set<string>());
let searchTimer: ReturnType<typeof setTimeout> | undefined;

// T7：订阅通知页 = 订阅列表（原提醒页保形）+ 通知设置 Tab（原设置组通知提醒页迁入）
const ALERT_TABS = [
  { label: "订阅列表", value: "subscriptions" },
  { label: "通知设置", value: "notifications" },
] as const;
type AlertTab = (typeof ALERT_TABS)[number]["value"];

const activeTab = ref<AlertTab>(isTab(route.query.tab) ? route.query.tab : "subscriptions");

function isTab(value: unknown): value is AlertTab {
  return value === "subscriptions" || value === "notifications";
}

watch(activeTab, (tab) => {
  if (route.query.tab !== tab) {
    void router.replace({ query: { tab } });
  }
});

watch(
  () => route.query.tab,
  (tab) => {
    if (isTab(tab)) {
      activeTab.value = tab;
    }
  }
);

const columns: ColumnDef<EventSubscription>[] = [
  {
    accessorKey: "name",
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    size: 240,
  },
  {
    accessorKey: "filteringRules",
    cell: ({ row }) => renderResourcesCell(row.original),
    header: "触发来源",
    size: 180,
  },
  {
    accessorKey: "destinations",
    cell: ({ row }) => renderDestinationsCell(row.original),
    header: "目的地",
    size: 220,
  },
  {
    accessorKey: "description",
    cell: ({ row }) => renderDescriptionCell(row.original.description),
    header: "描述",
    size: 260,
  },
  {
    accessorKey: "provider",
    cell: ({ row }) =>
      h(Badge, { class: "h-6 rounded-md px-2", variant: "outline" }, () =>
        providerLabel(row.original.provider)
      ),
    header: "提供方",
    size: 90,
  },
  {
    cell: ({ row }) => renderActionsCell(row.original),
    header: "操作",
    id: "actions",
    size: 120,
  },
];

const isDetailRoute = computed(() => route.path !== "/ontology/observability/alerts");

const alertsTable = useDataTable<EventSubscription>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: fetchRows,
});

watch(searchText, () => {
  if (searchTimer) {
    clearTimeout(searchTimer);
  }
  searchTimer = setTimeout(() => {
    void refreshTable(true);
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
}): Promise<SuccessExtra<EventSubscription[]>> {
  try {
    if (searchText.value.trim()) {
      const response = await metadataClient.api.alerts.listAlerts({
        alertType: "Observability",
        page: 1,
        signal,
        size: 1000,
      });
      const filtered = response.items
        .filter((alert) => alert.provider !== "system")
        .filter(matchesSearch);
      const start = (page - 1) * page_size;

      return {
        data: filtered.slice(start, start + page_size),
        page,
        page_size,
        total: filtered.length,
      };
    }

    const response = await metadataClient.api.alerts.listAlerts({
      alertType: "Observability",
      page,
      signal,
      size: page_size,
    });
    const rows = response.items.filter((alert) => alert.provider !== "system");

    return {
      data: rows,
      page: response.page,
      page_size: response.size,
      total: response.total,
    };
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "通知列表加载失败");
    }
    throw error;
  }
}

function matchesSearch(alert: EventSubscription) {
  const keyword = searchText.value.trim().toLowerCase();
  const haystack = [
    alert.name,
    alert.displayName,
    alert.fullyQualifiedName,
    alert.description,
    ...(alert.filteringRules?.resources ?? []),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();

  return haystack.includes(keyword);
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

async function refreshTable(firstPage = false) {
  await nextTick();
  await alertsTable.refresh(firstPage);
}

function clearSearch() {
  if (!searchText.value) {
    void refreshTable(true);
    return;
  }
  searchText.value = "";
}

function openCreateDialog() {
  dialogRef.value?.openCreateDialog();
}

function openEditDialog(alert: EventSubscription) {
  if (isSystemProvider(alert.provider)) {
    toast.error("系统通知不允许编辑");
    return;
  }
  dialogRef.value?.openEditDialog(alert);
}

function renderNameCell(alert: EventSubscription) {
  const name = alertDisplayName(alert);
  const fqn = alert.fullyQualifiedName ?? alert.name;
  const to = {
    name: "/(kbhub)/ontology/observability/alerts/[alert_id]",
    params: { alert_id: fqn },
  };

  return h("div", { class: "flex min-w-0 items-center gap-3" }, [
    h(
      "div",
      {
        class:
          "flex size-8 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary",
      },
      [h(BellIcon, { class: "size-4" })]
    ),
    h("div", { class: "min-w-0 flex-1" }, [
      h(
        RouterLink,
        {
          class: "block truncate font-medium text-primary hover:underline",
          to,
        },
        () => name
      ),
      fqn !== name
        ? renderEllipsisText(fqn, "mt-0.5 truncate text-xs text-muted-foreground")
        : undefined,
    ]),
  ]);
}

function renderResourcesCell(alert: EventSubscription) {
  const resources = alert.filteringRules?.resources ?? [];
  if (resources.length === 0) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  return h("div", { class: "flex max-w-60 flex-wrap gap-1" }, [
    ...resources
      .slice(0, 2)
      .map((resource) => h(Badge, { class: "rounded-md", variant: "secondary" }, () => resource)),
    resources.length > 2
      ? h("span", { class: "text-xs text-muted-foreground" }, `+${resources.length - 2}`)
      : undefined,
  ]);
}

function renderDestinationsCell(alert: EventSubscription) {
  const destinations = alert.destinations ?? [];
  if (destinations.length === 0) {
    return h("span", { class: "text-muted-foreground" }, "--");
  }

  const labels = destinations.map((destination) =>
    destinationTypeLabel(
      destination.category === "External" ? destination.type : destination.category
    )
  );

  return h("div", { class: "flex max-w-64 min-w-0 items-center gap-1" }, [
    h(
      Badge,
      {
        class: "max-w-44 justify-start truncate rounded-md",
        variant: "outline",
      },
      () => labels[0]
    ),
    labels.length > 1
      ? h("span", { class: "text-xs text-muted-foreground" }, `+${labels.length - 1}`)
      : undefined,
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
      content: text,
      contentClass: "max-w-sm",
      onlyEllipsisOpen: true,
    },
    () => text
  );
}

function renderActionsCell(alert: EventSubscription) {
  const operating = isOperating(alert);
  const systemAlert = isSystemProvider(alert.provider);
  const editDisabled = operating || systemAlert;
  const deleteDisabled = operating || systemAlert;

  return h("div", { class: "flex items-center gap-1" }, [
    h(
      Button,
      {
        class: "h-8 px-0",
        disabled: editDisabled,
        onClick: () => openEditDialog(alert),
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
            "aria-label": `更多操作 ${alertDisplayName(alert)}`,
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
            disabled: deleteDisabled,
            onClick: () => openDeleteConfirm(alert),
            variant: "destructive",
          },
          () => [h(Trash2Icon, { class: "size-4" }), "删除"]
        ),
      ]),
    ]),
  ]);
}

function isOperating(alert: EventSubscription) {
  return Boolean(alert.id && operatingIds.value.has(alert.id));
}

function setOperating(alert: EventSubscription, operating: boolean) {
  const next = new Set(operatingIds.value);
  if (operating) {
    next.add(alert.id);
  } else {
    next.delete(alert.id);
  }
  operatingIds.value = next;
}

function openDeleteConfirm(alert: EventSubscription) {
  if (isSystemProvider(alert.provider)) {
    toast.error("系统通知不允许删除");
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }

      void deleteAlert(alert).finally(done);
    },
    confirmText: "删除",
    content: `确定删除通知「${alertDisplayName(alert)}」吗？删除后该订阅将不再处理观测事件。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteAlert(alert: EventSubscription) {
  setOperating(alert, true);
  try {
    await metadataClient.api.alerts.deleteAlert(alert.id);
    toast.success("通知已删除");
    await refreshTable(true);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "删除通知失败");
  } finally {
    setOperating(alert, false);
  }
}

function onDialogSaved() {
  void refreshTable(true);
}
</script>

<template>
  <RouterView v-if="isDetailRoute" />
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background" v-else>
    <div class="flex h-full min-h-0 min-w-0 flex-col gap-4 p-4 md:p-5 md:pb-0">
      <header class="flex shrink-0 flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div class="min-w-0 space-y-1">
          <!-- <p class="text-xs font-medium text-muted-foreground">Observability</p> -->
          <h1 class="truncate text-xl font-semibold tracking-normal">订阅通知</h1>
          <p class="max-w-3xl text-sm text-muted-foreground">管理数据平台事件订阅与通知设置，维护触发条件和通知目的地。</p>
        </div>
        <div class="flex shrink-0 flex-wrap items-center gap-2" v-if="activeTab !== 'notifications'">
          <Button type="button" @click="openCreateDialog">
            <PlusIcon class="size-4" />
            添加通知
          </Button>
          <Button aria-label="刷新通知列表" type="button" variant="outline" @click="refreshTable(false)">
            <RefreshCwIcon class="size-4" />
            刷新
          </Button>
        </div>
      </header>

      <div class="grid min-w-0 shrink-0 gap-4">
        <Tabs v-model="activeTab">
          <TabsList class="w-fit max-w-full overflow-x-auto overflow-y-clip min-w-60">
            <TabsTrigger class="font-normal" v-for="tab in ALERT_TABS" :key="tab.value" :value="tab.value">
              {{ tab.label }}
            </TabsTrigger>
          </TabsList>
        </Tabs>
      </div>

      <section v-if="activeTab !== 'notifications'" class="flex min-h-0 flex-1 flex-col gap-4 overflow-hidden">
        <div class="flex shrink-0 flex-col gap-2 md:flex-row md:items-center md:justify-between">
          <div class="relative w-full md:max-w-sm">
            <SearchIcon class="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input class="pl-9" placeholder="按名称、路径或来源搜索通知" v-model="searchText" />
          </div>
          <Button size="sm" type="button" variant="ghost" v-if="searchText" @click="clearSearch">清空搜索</Button>
        </div>

        <DataTable fixed-layout :data-table="alertsTable" />
      </section>
      <NotificationSettingsPanel v-else />
    </div>

    <AlertFormDialog ref="dialogRef" @saved="onDialogSaved" />
  </main>
</template>
