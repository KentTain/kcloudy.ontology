<script lang="ts" setup>
import {
  DownloadIcon,
  GitBranchIcon,
  Loader2Icon,
  MessageSquareTextIcon,
  MoreHorizontalIcon,
  NetworkIcon,
  RotateCcwIcon,
  SheetIcon,
  SquarePenIcon,
  TagIcon,
  Trash2Icon,
  UploadIcon,
} from "lucide-vue-next";
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  metadataClient,
  type OpenMetadataCsvExportResponse,
  type TableDetailEntity,
} from "@/ontology/api/om";
import AnnouncementDrawer from "@/ontology/components/om/announcement/AnnouncementDrawer.vue";
import {
  createOpenMetadataCsvExportSocket,
  defaultOpenMetadataExportFileName,
  downloadCsv,
  safeExportFileName,
} from "@/ontology/components/om/common/export/openmetadata-csv-export";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import type { DatabaseTableDetailPermissions } from "./database-table-detail-types";
import {
  tableCertificationLabel,
  tableDisplayName,
  tableTierLabel,
} from "./database-table-detail-types";

const props = defineProps<{
  permissions: DatabaseTableDetailPermissions;
  table: TableDetailEntity;
}>();

defineEmits<{
  delete: [];
  edit: [focus?: "tags" | "domain"];
  editLineage: [];
  import: [];
  restore: [];
}>();

const userStore = useMetadataUserStore();
const title = computed(() => tableDisplayName(props.table));
const announcementFqn = computed(() => props.table.fullyQualifiedName || props.table.name || "");
const fqn = computed(() => announcementFqn.value || "-");
const tierLabel = computed(() => tableTierLabel(props.table));
const certificationLabel = computed(() => tableCertificationLabel(props.table));
const exportOpen = ref(false);
const announcementOpen = ref(false);
const exporting = ref(false);
const exportJob = ref<OpenMetadataCsvExportResponse | null>(null);
const exportDraft = reactive({
  exportType: "CSV",
  fileName: "",
});
const activeExportFileName = ref("");
const activeExportStarted = ref(false);
const canExport = computed(() => exportDraft.fileName.trim().length > 0);
const canOpenAnnouncement = computed(
  () => props.permissions.ViewAll && !props.table.deleted && Boolean(announcementFqn.value)
);
const canManageAnnouncement = computed(
  () => props.permissions.EditAll && !props.table.deleted && Boolean(announcementFqn.value)
);
const canEditDetails = computed(
  () =>
    props.permissions.EditDisplayName ||
    props.permissions.EditDescription ||
    props.permissions.EditOwners ||
    props.permissions.EditTags ||
    props.permissions.EditGlossaryTerms ||
    props.permissions.EditTier ||
    props.permissions.EditCertification ||
    props.permissions.EditDomain
);
let exportSocket: ReturnType<typeof createOpenMetadataCsvExportSocket> | undefined;

watch(exportOpen, (open) => {
  if (!open) {
    return;
  }
  exportDraft.exportType = "CSV";
  exportDraft.fileName = defaultOpenMetadataExportFileName(fqn.value);
  exportJob.value = null;
});

watch(
  () => userStore.user?.id,
  () => {
    closeExportSocket();
    ensureExportSocket();
  },
  { immediate: true }
);

onBeforeUnmount(() => {
  closeExportSocket();
});

function openExportDialog() {
  if (!props.permissions.ViewAll || props.table.deleted || exporting.value) {
    return;
  }
  exportOpen.value = true;
}

function openAnnouncementDrawer() {
  if (!canOpenAnnouncement.value) {
    return;
  }
  announcementOpen.value = true;
}

function handleExportOpenChange(value: boolean) {
  exportOpen.value = value;
}

async function submitExport() {
  const fileName = exportDraft.fileName.trim();
  if (!fileName || !props.permissions.ViewAll || props.table.deleted) {
    return;
  }

  exporting.value = true;
  exportJob.value = null;
  activeExportFileName.value = fileName;
  activeExportStarted.value = true;
  try {
    const socket = ensureExportSocket();
    if (!socket) {
      throw new Error("无法建立导出通道，请重新登录后再试");
    }
    await socket.waitUntilConnected();

    const response = await metadataClient.api.table.exportDetailsInCsv(fqn.value, {
      recursive: true,
    });
    if (!activeExportStarted.value) {
      return;
    }

    if (typeof response === "string") {
      downloadCsv(response, `${safeExportFileName(fileName)}.csv`);
      toast.success("数据表导出完成");
      exportOpen.value = false;
      exporting.value = false;
      activeExportStarted.value = false;
      closeExportSocket();
      return;
    }

    exportJob.value = {
      ...(exportJob.value ?? {}),
      ...(response ?? {
        message: "导出任务已提交",
      }),
    };
    if (exportJob.value.status === "COMPLETED" && exportJob.value.data) {
      handleCsvExportMessage(exportJob.value);
    } else {
      toast.success("数据表导出任务已提交");
    }
  } catch (error) {
    exporting.value = false;
    activeExportStarted.value = false;
    closeExportSocket();
    toast.error(error instanceof Error ? error.message : "导出失败");
  }
}

function ensureExportSocket() {
  const userId = userStore.user?.id;
  if (!userId || exportSocket) {
    return exportSocket;
  }
  exportSocket = createOpenMetadataCsvExportSocket({
    onMessage: handleCsvExportMessage,
    userId,
  });
  return exportSocket;
}

function handleCsvExportMessage(message: OpenMetadataCsvExportResponse) {
  if (!activeExportStarted.value || !message.jobId) {
    return;
  }
  if (exportJob.value?.jobId && message.jobId !== exportJob.value.jobId) {
    return;
  }

  exportJob.value = {
    ...exportJob.value,
    ...message,
  };

  if (message.status === "COMPLETED" && message.data) {
    downloadCsv(message.data, `${safeExportFileName(activeExportFileName.value)}.csv`);
    toast.success("数据表导出完成");
    exportOpen.value = false;
    exporting.value = false;
    activeExportStarted.value = false;
    closeExportSocket();
    return;
  }

  if (message.status === "FAILED") {
    exporting.value = false;
    activeExportStarted.value = false;
    toast.error(message.error || message.message || "导出失败");
    closeExportSocket();
  }
}

function closeExportSocket() {
  if (!exportSocket) {
    return;
  }
  exportSocket.close();
  exportSocket = undefined;
}
</script>

<template>
  <header class="shrink-0 space-y-4">
    <div class="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
      <div class="flex min-w-0 items-start gap-3">
        <div class="flex size-12 shrink-0 items-center justify-center rounded-lg border bg-background text-primary">
          <SheetIcon class="size-6" />
        </div>
        <div class="min-w-0 space-y-2">
          <div class="flex min-w-0 flex-wrap items-center gap-2">
            <h1 class="truncate text-xl font-semibold tracking-normal" :title="title">{{ title }}</h1>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="table.deleted">已删除</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-if="tierLabel">{{ tierLabel }}</Badge>
            <Badge class="h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white" variant="outline" v-if="certificationLabel">
              {{ certificationLabel }}
            </Badge>
          </div>
          <p class="break-all text-xs text-muted-foreground">{{ fqn }} · {{ table.tableType || "表" }}</p>
          <div class="flex flex-wrap items-center gap-1.5" v-if="table.aliases?.length">
            <span class="text-xs text-muted-foreground">别名</span>
            <Badge
              class="h-5 rounded-md px-2 text-xs leading-4 font-normal"
              v-for="alias in table.aliases"
              :key="alias"
              variant="outline">
              {{ alias }}
            </Badge>
          </div>
        </div>
      </div>

      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <!-- T10 资产详情页入口补齐：标注/挂域/血缘发起（HR 手册 6.2–6.4 痛点闭环） -->
        <Button type="button" variant="outline" :disabled="!permissions.EditTags || table.deleted" @click="$emit('edit', 'tags')">
          <TagIcon class="size-4" />
          标注
        </Button>

        <Button type="button" variant="outline" :disabled="!permissions.EditDomain || table.deleted" @click="$emit('edit', 'domain')">
          <NetworkIcon class="size-4" />
          挂域
        </Button>

        <Button type="button" variant="outline" :disabled="!permissions.EditLineage || table.deleted" @click="$emit('editLineage')">
          <GitBranchIcon class="size-4" />
          编辑血缘
        </Button>

        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button size="icon" type="button" variant="outline">
              <MoreHorizontalIcon class="size-4" />
              <span class="sr-only">更多操作</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" class="w-52">
            <DropdownMenuItem :disabled="!canEditDetails || table.deleted" @click="$emit('edit')">
              <SquarePenIcon class="mr-2 size-4" />
              编辑详情
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!canOpenAnnouncement" @click="openAnnouncementDrawer">
              <MessageSquareTextIcon class="mr-2 size-4" />
              公告
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!permissions.EditAll || table.deleted" @click="$emit('import')">
              <UploadIcon class="mr-2 size-4" />
              导入
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!permissions.ViewAll || table.deleted || exporting" @click="openExportDialog">
              <DownloadIcon class="mr-2 size-4" />
              导出
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem v-if="table.deleted" :disabled="!permissions.Restore" @click="$emit('restore')">
              <RotateCcwIcon class="mr-2 size-4" />
              恢复
            </DropdownMenuItem>
            <DropdownMenuItem class="text-destructive" v-else :disabled="!permissions.Delete" @click="$emit('delete')">
              <Trash2Icon class="mr-2 size-4" />
              删除
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>

    <Dialog :open="exportOpen" @update:open="handleExportOpenChange">
      <DialogContent class="max-w-lg">
        <DialogHeader>
          <DialogTitle>导出数据表</DialogTitle>
          <DialogDescription>选择导出类型并填写文件名称，导出内容为当前数据表及下级结构。</DialogDescription>
        </DialogHeader>

        <form class="grid gap-4 py-2" id="database-table-export-form" @submit.prevent="submitExport">
          <label class="grid gap-2 text-sm">
            <div class="flex items-center justify-between">
              <span>导出类型</span>
              <span class="text-xs text-muted-foreground">CSV</span>
            </div>
            <Select disabled v-model="exportDraft.exportType">
              <SelectTrigger class="w-full">
                <SelectValue placeholder="选择导出类型" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="CSV">CSV</SelectItem>
              </SelectContent>
            </Select>
          </label>

          <label class="grid gap-2 text-sm">
            <span>文件名称</span>
            <div class="flex">
              <Input autocomplete="off" class="rounded-r-none" placeholder="请输入文件名称" v-model="exportDraft.fileName" />
              <div class="flex h-9 items-center rounded-r-md border border-l-0 bg-muted px-3 text-sm text-muted-foreground">.csv</div>
            </div>
          </label>

          <div class="rounded-md border p-3 text-sm" v-if="exportJob">
            <p class="font-medium">
              {{ exportJob.status === "COMPLETED" ? "导出已完成" : exportJob.status === "FAILED" ? "导出失败" : "导出任务已提交" }}
            </p>
            <p class="mt-1 text-muted-foreground" v-if="exportJob.jobId">Job ID：{{ exportJob.jobId }}</p>
            <p class="mt-1 text-muted-foreground" v-if="exportJob.status === 'IN_PROGRESS' && exportJob.progress !== undefined && exportJob.total">
              进度：{{ Math.round((exportJob.progress / exportJob.total) * 100) }}%
            </p>
            <p class="mt-1 text-muted-foreground" v-if="exportJob.message">{{ exportJob.message }}</p>
            <p class="mt-1 text-destructive" v-if="exportJob.error">{{ exportJob.error }}</p>
            <p class="mt-1 text-muted-foreground" v-if="!exportJob.status">正在等待导出结果，完成后会自动下载。</p>
          </div>
        </form>

        <DialogFooter>
          <Button type="button" variant="outline" @click="handleExportOpenChange(false)">
            {{ exportJob ? "关闭" : "取消" }}
          </Button>
          <Button form="database-table-export-form" type="submit" :disabled="exporting || !canExport">
            <Loader2Icon class="size-4 animate-spin" v-if="exporting" />
            {{ exporting ? "导出中..." : "导出" }}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <AnnouncementDrawer
      entity-type="table"
      v-model:open="announcementOpen"
      :can-create="canManageAnnouncement"
      :can-delete="canManageAnnouncement"
      :can-edit="canManageAnnouncement"
      :entity-deleted="table.deleted"
      :entity-fqn="announcementFqn"
      :entity-name="title" />
  </header>
</template>
