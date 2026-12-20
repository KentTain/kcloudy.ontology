<script lang="ts" setup>
import {
  DownloadIcon,
  GaugeIcon,
  GitBranchIcon,
  Loader2Icon,
  MessageSquareTextIcon,
  MoreHorizontalIcon,
  NetworkIcon,
  RotateCcwIcon,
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
  type DatabaseSchemaCsvExportResponse,
  type DatabaseSchemaEntity,
  metadataClient,
} from "@/ontology/api/om";
import AnnouncementDrawer from "@/ontology/components/om/announcement/AnnouncementDrawer.vue";
import {
  createOpenMetadataCsvExportSocket,
  defaultOpenMetadataExportFileName,
  downloadCsv,
  safeExportFileName,
} from "@/ontology/components/om/common/export/openmetadata-csv-export";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import type { DatabaseSchemaDetailPermissions } from "./database-schema-detail-types";
import {
  databaseSchemaDisplayName,
  getDatabaseSchemaCertificationTag,
  getTierTag,
  tagLabel,
} from "./database-schema-detail-types";

const props = defineProps<{
  databaseSchema: DatabaseSchemaEntity;
  openTaskCount?: number;
  permissions: DatabaseSchemaDetailPermissions;
}>();

defineEmits<{
  delete: [];
  edit: [focus?: "tags" | "domain"];
  editLineage: [];
  import: [];
  profilerSettings: [];
  restore: [];
}>();

const userStore = useMetadataUserStore();
const title = computed(() => databaseSchemaDisplayName(props.databaseSchema));
const fqn = computed(() => props.databaseSchema.fullyQualifiedName || props.databaseSchema.name);
const tierLabel = computed(() => {
  const tag = getTierTag(props.databaseSchema.tags);
  return tag ? tagLabel(tag) : "";
});
const certificationLabel = computed(() => {
  const tag = getDatabaseSchemaCertificationTag(props.databaseSchema);
  return tag ? tagLabel(tag) : "";
});
const exportOpen = ref(false);
const announcementOpen = ref(false);
const exporting = ref(false);
const exportJob = ref<DatabaseSchemaCsvExportResponse | null>(null);
const exportDraft = reactive({
  exportType: "CSV",
  fileName: "",
});
const activeExportFileName = ref("");
const activeExportStarted = ref(false);
const canExport = computed(() => exportDraft.fileName.trim().length > 0);
const canOpenAnnouncement = computed(
  () => props.permissions.ViewAll && !props.databaseSchema.deleted && Boolean(fqn.value)
);
const canManageAnnouncement = computed(
  () => props.permissions.EditAll && !props.databaseSchema.deleted && Boolean(fqn.value)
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
  if (!props.permissions.ViewAll || props.databaseSchema.deleted || exporting.value) {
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
  if (!fileName || !props.permissions.ViewAll || props.databaseSchema.deleted) {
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

    const response = await metadataClient.api.database.exportDatabaseSchemaDetailsInCsv(fqn.value, {
      recursive: true,
    });
    if (!activeExportStarted.value) {
      return;
    }

    if (typeof response === "string") {
      downloadCsv(response, `${safeExportFileName(fileName)}.csv`);
      toast.success("数据库结构导出完成");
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
      toast.success("数据库结构导出任务已提交");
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

function handleCsvExportMessage(message: DatabaseSchemaCsvExportResponse) {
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
    toast.success("数据库结构导出完成");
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
          <GitBranchIcon class="size-6" />
        </div>
        <div class="min-w-0 space-y-2">
          <div class="flex min-w-0 flex-wrap items-center gap-2">
            <h1 class="truncate text-xl font-semibold tracking-normal" :title="title">{{ title }}</h1>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="databaseSchema.deleted">已删除</Badge>
            <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-if="tierLabel">{{ tierLabel }}</Badge>
            <Badge class="h-6 rounded-lg border-transparent bg-emerald-600 px-2 leading-5 text-white" variant="outline" v-if="certificationLabel">
              {{ certificationLabel }}
            </Badge>
          </div>
          <p class="break-all text-xs text-muted-foreground">{{ fqn }} · 数据库结构</p>
        </div>
      </div>

      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <!-- T10 资产详情页入口补齐：标注/挂域/血缘发起（HR 手册 6.2–6.4 痛点闭环） -->
        <Button type="button" variant="outline" :disabled="!permissions.EditTags || databaseSchema.deleted" @click="$emit('edit', 'tags')">
          <TagIcon class="size-4" />
          标注
        </Button>
        <Button type="button" variant="outline" :disabled="!permissions.EditDomain || databaseSchema.deleted" @click="$emit('edit', 'domain')">
          <NetworkIcon class="size-4" />
          挂域
        </Button>
        <Button type="button" variant="outline" :disabled="!permissions.EditLineage || databaseSchema.deleted" @click="$emit('editLineage')">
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
            <DropdownMenuItem :disabled="!canEditDetails || databaseSchema.deleted" @click="$emit('edit')">
              <SquarePenIcon class="mr-2 size-4" />
              编辑详情
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!canOpenAnnouncement" @click="openAnnouncementDrawer">
              <MessageSquareTextIcon class="mr-2 size-4" />
              公告
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="databaseSchema.deleted || !databaseSchema.id" @click="$emit('profilerSettings')">
              <GaugeIcon class="mr-2 size-4" />
              分析器设置
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!permissions.EditAll || databaseSchema.deleted" @click="$emit('import')">
              <UploadIcon class="mr-2 size-4" />
              导入
            </DropdownMenuItem>
            <DropdownMenuItem :disabled="!permissions.ViewAll || databaseSchema.deleted || exporting" @click="openExportDialog">
              <DownloadIcon class="mr-2 size-4" />
              导出
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem v-if="databaseSchema.deleted" :disabled="!permissions.Restore" @click="$emit('restore')">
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
          <DialogTitle>导出数据库结构</DialogTitle>
          <DialogDescription>选择导出类型并填写文件名称，导出内容为当前数据库结构及下级资产。</DialogDescription>
        </DialogHeader>

        <form class="grid gap-4 py-2" id="database-schema-export-form" @submit.prevent="submitExport">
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
          <Button form="database-schema-export-form" type="submit" :disabled="exporting || !canExport">
            <Loader2Icon class="size-4 animate-spin" v-if="exporting" />
            {{ exporting ? "导出中..." : "导出" }}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <AnnouncementDrawer
      entity-type="databaseSchema"
      v-model:open="announcementOpen"
      :can-create="canManageAnnouncement"
      :can-delete="canManageAnnouncement"
      :can-edit="canManageAnnouncement"
      :entity-deleted="databaseSchema.deleted"
      :entity-fqn="fqn"
      :entity-name="title" />
  </header>
</template>
