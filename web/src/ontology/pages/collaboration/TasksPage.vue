<script setup lang="ts">
/**
 * 任务中心页（C10-B1 5.2）：tabs（分配给我/我创建的/全部，count 徽标）+
 * status/type/priority 过滤 + DataTable（名称/类型/状态/优先级/目标实体跳转/
 * 受派人/操作）。「处理」→ TaskResolveDialog（resolve + 评论区）；
 * 「关闭」confirm 后 closeTask(Cancelled)。
 */

import { ClipboardList, RefreshCw, Settings } from "@lucide/vue";
import type { ColumnDef } from "@/components";
import { computed, h, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";

import { Badge, Button, DataTable, useDataTable } from "@/components";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useUserStore } from "@/framework/stores";
import {
  confirmAction,
  getErrorMessage,
  notifyError,
  notifySuccess,
} from "@/framework/utils/feedback";
import {
  closeTask,
  countTasks,
  listTasksPage,
  type OmTask,
  type TaskCountBuckets,
} from "@/ontology/api/collaboration/tasks";
import TaskAutomationDialog from "@/ontology/components/collaboration/TaskAutomationDialog.vue";
import TaskFormConfigDialog from "@/ontology/components/collaboration/TaskFormConfigDialog.vue";
import TaskResolveDialog from "@/ontology/components/collaboration/TaskResolveDialog.vue";

const STATUS_VARIANTS: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  Open: "secondary",
  Approved: "default",
  Rejected: "destructive",
  Completed: "outline",
  Cancelled: "outline",
};

const PRIORITY_VARIANTS: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  Critical: "destructive",
  High: "default",
  Medium: "secondary",
  Low: "outline",
};

const TYPE_LABELS: Record<string, string> = {
  DescriptionUpdate: "描述更新",
  TagUpdate: "标签更新",
  RequestApproval: "审批请求",
  GlossaryApproval: "术语审批",
  Generic: "通用任务",
};

const userStore = useUserStore();
const currentUserId = computed(() => userStore.userInfo?.id ?? "");

// ========== tabs（mine 视图 = assignee/creator = 当前用户） ==========

const TAB_KEYS = ["assigned", "created", "all"] as const;
type TabKey = (typeof TAB_KEYS)[number];

const activeTab = ref<TabKey>("assigned");
const tabCounts = ref<Record<TabKey, number>>({ assigned: 0, created: 0, all: 0 });

const TAB_LABELS: Record<TabKey, string> = {
  assigned: "分配给我",
  created: "我创建的",
  all: "全部",
};

async function loadTabCounts() {
  const me = currentUserId.value;
  try {
    const [assigned, created, all] = await Promise.all([
      me ? countTasks({ assignee: me }) : Promise.resolve(null),
      me ? countTasks({ creator: me }) : Promise.resolve(null),
      countTasks(),
    ]);
    tabCounts.value = {
      assigned: sumBuckets(assigned),
      created: sumBuckets(created),
      all: sumBuckets(all),
    };
  } catch (error) {
    notifyError(getErrorMessage(error, "任务计数加载失败"));
  }
}

function sumBuckets(buckets: TaskCountBuckets | null): number {
  if (!buckets) return 0;
  return Object.values(buckets).reduce((total, count) => total + count, 0);
}

// ========== 过滤与表格 ==========

const statusFilter = ref("");
const typeFilter = ref("");
ref("");

const columns: ColumnDef<OmTask>[] = [
  {
    accessorKey: "name",
    header: "名称",
    size: 200,
    cell: ({ row }) =>
      h(
        "button",
        {
          class: "text-left font-medium hover:underline",
          "data-testid": `task-name-${row.original.id}`,
          onClick: () => openResolve(row.original),
        },
        row.original.displayName || row.original.name
      ),
  },
  {
    accessorKey: "type",
    header: "类型",
    size: 110,
    cell: ({ row }) => TYPE_LABELS[row.original.type] ?? row.original.type,
  },
  {
    accessorKey: "status",
    header: "状态",
    size: 100,
    cell: ({ row }) =>
      h(
        Badge,
        { variant: STATUS_VARIANTS[row.original.status] ?? "secondary" },
        () => row.original.status
      ),
  },
  {
    accessorKey: "priority",
    header: "优先级",
    size: 90,
    cell: ({ row }) =>
      row.original.priority
        ? h(
            Badge,
            { variant: PRIORITY_VARIANTS[row.original.priority] ?? "outline" },
            () => row.original.priority
          )
        : "-",
  },
  {
    accessorKey: "entityFqn",
    header: "目标实体",
    size: 280,
    cell: ({ row }) =>
      h(
        RouterLink,
        {
          to: `/ontology/entities/${row.original.entityType}/${encodeURIComponent(row.original.entityFqn)}`,
          class: "text-primary hover:underline",
        },
        () => row.original.entityFqn
      ),
  },
  {
    id: "assignees",
    header: "受派人",
    size: 160,
    cell: ({ row }) =>
      row.original.assignees?.length
        ? row.original.assignees.map((a) => a.name || a.id).join("、")
        : "-",
  },
  {
    id: "actions",
    header: "操作",
    size: 150,
    cell: ({ row }) => {
      const task = row.original;
      if (task.status !== "Open") {
        return h("span", { class: "text-xs text-muted-foreground" }, "已收束");
      }
      return h("div", { class: "flex items-center gap-1" }, [
        h(
          Button,
          {
            variant: "ghost",
            size: "sm",
            "data-testid": `resolve-task-${task.id}`,
            onClick: () => openResolve(task),
          },
          () => "处理"
        ),
        h(
          Button,
          {
            variant: "ghost",
            size: "sm",
            "data-testid": `close-task-${task.id}`,
            onClick: () => handleClose(task),
          },
          () => "关闭"
        ),
      ]);
    },
  },
];

const dataTable = useDataTable<OmTask>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: async ({ page, page_size }) => {
    const me = currentUserId.value;
    const response = await listTasksPage({
      status: statusFilter.value || undefined,
      type: typeFilter.value || undefined,
      // priority 后端列表暂无过滤参数，前端列内呈现
      assignee: activeTab.value === "assigned" && me ? me : undefined,
      creator: activeTab.value === "created" && me ? me : undefined,
      limit: page_size,
      offset: (page - 1) * page_size,
    });
    return { data: response.data, total: response.paging.total };
  },
});

watch([activeTab, statusFilter, typeFilter], () => dataTable.refresh(true));

onMounted(() => {
  void loadTabCounts();
});

// ========== 处理 / 关闭 ==========

const resolveOpen = ref(false);
const formConfigOpen = ref(false);
/** 表单配置（IntakeForms 简化等价）门控 task:write */
const canManageFormFields = computed(() => userStore.hasPermission("ontology:task:write"));
// 自动化规则设置面（C14 D4）：读码可见即可进入，写码在后端门禁
const canManageAutomation = computed(() =>
  userStore.hasPermission("ontology:task-automation:read")
);
const automationDialogOpen = ref(false);
const activeTask = ref<OmTask | null>(null);
const rowBusy = ref("");

function openResolve(task: OmTask) {
  activeTask.value = task;
  resolveOpen.value = true;
}

async function handleResolved() {
  await Promise.all([dataTable.refresh(true), loadTabCounts()]);
}

async function handleClose(task: OmTask) {
  const confirmed = await confirmAction({
    title: "关闭任务",
    description: `确定关闭任务「${task.displayName || task.name}」？关闭后进入终态不可逆。`,
  });
  if (!confirmed || rowBusy.value) return;
  rowBusy.value = task.id;
  try {
    await closeTask(task.id, "Cancelled");
    notifySuccess("任务已关闭（Cancelled）");
    await Promise.all([dataTable.refresh(true), loadTabCounts()]);
  } catch (error) {
    notifyError(getErrorMessage(error, "关闭失败"));
  } finally {
    rowBusy.value = "";
  }
}
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-4 p-4">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="text-xl font-semibold" data-testid="page-title">任务</h2>
        <p class="mt-1 text-sm text-muted-foreground">
          协作任务与审批：Open → 批准/驳回（resolve，建议值落实体）或 完成/取消（close）。
        </p>
      </div>
      <div class="flex items-center gap-2">
        <select
          v-model="statusFilter"
          class="h-9 rounded-md border bg-transparent px-2 text-sm"
          data-testid="status-filter"
        >
          <option value="">全部状态</option>
          <option v-for="state in ['Open', 'Approved', 'Rejected', 'Completed', 'Cancelled']" :key="state" :value="state">
            {{ state }}
          </option>
        </select>
        <select
          v-model="typeFilter"
          class="h-9 rounded-md border bg-transparent px-2 text-sm"
          data-testid="type-filter"
        >
          <option value="">全部类型</option>
          <option v-for="(label, value) in TYPE_LABELS" :key="value" :value="value">{{ label }}</option>
        </select>
        <Button variant="outline" data-testid="refresh-tasks" @click="dataTable.refresh(true); loadTabCounts()">
          <RefreshCw class="mr-1 h-4 w-4" /> 刷新
        </Button>
        <Button
          v-if="canManageFormFields"
          variant="outline"
          data-testid="task-form-config-button"
          @click="formConfigOpen = true"
        >
          <ClipboardList class="mr-1 h-4 w-4" /> 表单配置
        </Button>
        <Button
          v-if="canManageAutomation"
          variant="outline"
          data-testid="task-automation-button"
          @click="automationDialogOpen = true"
        >
          <Settings class="mr-1 h-4 w-4" /> 自动化规则
        </Button>
      </div>
    </div>

    <Tabs v-model="activeTab" class="flex min-h-0 flex-1 flex-col">
      <TabsList class="shrink-0">
        <TabsTrigger
          v-for="key in TAB_KEYS"
          :key="key"
          :value="key"
          :data-testid="`tab-${key}`"
        >
          {{ TAB_LABELS[key] }}
          <Badge variant="outline" class="ml-1.5">{{ tabCounts[key] }}</Badge>
        </TabsTrigger>
      </TabsList>
      <TabsContent
        v-for="key in TAB_KEYS"
        :key="key"
        :value="key"
        class="flex min-h-0 flex-1 flex-col"
      >
        <div
          class="ring-foreground/10 bg-card rounded-xl text-sm ring-1 shadow-sm flex min-h-0 flex-1 flex-col overflow-hidden"
          :data-testid="`tasks-panel-${key}`"
        >
          <div class="flex min-h-0 flex-1 flex-col px-5 pt-4">
            <DataTable :data-table="dataTable" :fixed-layout="true" />
          </div>
        </div>
      </TabsContent>
    </Tabs>

    <TaskResolveDialog
      :open="resolveOpen"
      :task="activeTask"
      @update:open="(value: boolean) => (resolveOpen = value)"
      @resolved="handleResolved"
    />

    <!-- 表单字段配置（IntakeForms 简化等价，C10 余项 组 3） -->
    <TaskFormConfigDialog
      :open="formConfigOpen"
      @update:open="(value: boolean) => (formConfigOpen = value)"
    />

    <!-- 任务自动化规则设置（C14 D4） -->
    <TaskAutomationDialog
      :open="automationDialogOpen"
      @update:open="(value: boolean) => (automationDialogOpen = value)"
      @changed="dataTable.refresh(true)"
    />
  </div>
</template>
