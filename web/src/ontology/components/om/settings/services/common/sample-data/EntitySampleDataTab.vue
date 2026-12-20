<script lang="ts" setup>
import {
  DownloadIcon,
  Loader2Icon,
  RefreshCwIcon,
  ShieldAlertIcon,
  Trash2Icon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { metadataClient, type TableDetailEntity } from "@/ontology/api/om";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import type { DatabaseTableDetailPermissions } from "../../database-service/database-table-details/database-table-detail-types";
import {
  buildSampleDataCsv,
  normalizeSampleDataColumns,
  SAMPLE_DATA_ROW_LIMIT_OPTIONS,
  type SampleDataColumn,
  sampleDataCellValue,
} from "./sample-data-utils";

const props = defineProps<{
  permissions: DatabaseTableDetailPermissions;
  table: TableDetailEntity;
}>();

const messageBox = useMessageBox();
const userStore = useMetadataUserStore();
const rowLimit = ref("10");
const loading = ref(false);
const error = ref("");
const columns = ref<SampleDataColumn[]>([]);
const rows = ref<unknown[][]>([]);

const canDeleteSampleData = computed(() => {
  const userId = userStore.user?.id;
  const userName = userStore.user?.name;
  const ownerMatch = props.table.owners?.some(
    (owner) =>
      owner.type === "user" &&
      ((userId && owner.id === userId) || (userName && owner.name === userName))
  );
  return Boolean(
    !props.table.deleted &&
      props.table.id &&
      props.permissions.ViewSampleData &&
      (props.permissions.EditAll || props.permissions.EditSampleData || ownerMatch)
  );
});

watch(
  () => [props.table.id, props.table.deleted, props.permissions.ViewSampleData, rowLimit.value],
  () => {
    void loadSampleData();
  },
  { immediate: true }
);

async function loadSampleData() {
  if (!props.permissions.ViewSampleData || props.table.deleted || !props.table.id) {
    columns.value = [];
    rows.value = [];
    error.value = "";
    return;
  }

  loading.value = true;
  error.value = "";
  try {
    const response = await metadataClient.api.table.getSampleData(props.table.id, {
      rowLimit: Number(rowLimit.value),
    });
    columns.value = normalizeSampleDataColumns(response.data?.columns);
    rows.value = response.data?.rows ?? [];
  } catch (err) {
    columns.value = [];
    rows.value = [];
    error.value = err instanceof Error ? err.message : "样本数据加载失败";
    toast.error(error.value);
  } finally {
    loading.value = false;
  }
}

function exportCsv() {
  if (!columns.value.length) {
    toast.info("当前没有可导出的样本数据");
    return;
  }
  const csv = buildSampleDataCsv(columns.value, rows.value);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${safeFileName(props.table.fullyQualifiedName || props.table.name)}-sample-data.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

function confirmDeleteSampleData() {
  if (!props.table.id || !canDeleteSampleData.value) {
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !props.table.id) {
        done();
        return;
      }
      metadataClient.api.table
        .deleteSampleData(props.table.id)
        .then(async () => {
          toast.success("样本数据已删除");
          await loadSampleData();
        })
        .catch((err) => toast.error(err instanceof Error ? err.message : "样本数据删除失败"))
        .finally(() => done());
    },
    content: "确定删除当前数据表的样本数据吗？删除后需要重新采集才会恢复。",
    title: "删除样本数据",
    type: "warning",
  });
}

function safeFileName(value: string) {
  return value.trim().replace(/[\\/:*?"<>|]+/g, "-") || "table";
}
</script>

<template>
  <section class="flex h-full min-h-96 flex-col gap-4 overflow-hidden pb-4">
    <div class="flex shrink-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="min-w-0 px-1">
        <h3 class="text-sm font-semibold">样本数据</h3>
        <p class="truncate text-xs text-muted-foreground">来自 Table sampleData 接口，按当前行数限制展示</p>
      </div>
      <div class="flex shrink-0 flex-wrap items-center gap-2">
        <Select v-model="rowLimit">
          <SelectTrigger class="w-32">
            <SelectValue placeholder="行数" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem v-for="option in SAMPLE_DATA_ROW_LIMIT_OPTIONS" :key="option" :value="String(option)"> {{ option }} 行 </SelectItem>
          </SelectContent>
        </Select>
        <Button size="sm" type="button" variant="outline" :disabled="loading || !permissions.ViewSampleData || table.deleted" @click="loadSampleData">
          <RefreshCwIcon class="size-4" />
          刷新
        </Button>
        <Button size="sm" type="button" variant="outline" :disabled="!columns.length" @click="exportCsv">
          <DownloadIcon class="size-4" />
          导出 CSV
        </Button>
        <Button
          class="text-destructive hover:text-destructive"
          size="sm"
          type="button"
          variant="outline"
          :disabled="!canDeleteSampleData"
          @click="confirmDeleteSampleData">
          <Trash2Icon class="size-4" />
          删除
        </Button>
      </div>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-if="!permissions.ViewSampleData">
      <div class="grid max-w-md justify-items-center gap-3">
        <ShieldAlertIcon class="size-8 text-muted-foreground" />
        <div class="grid gap-1">
          <h3 class="text-sm font-semibold">无样本数据查看权限</h3>
          <p class="text-sm text-muted-foreground">当前用户没有 ViewSampleData 权限。</p>
        </div>
      </div>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="table.deleted">
      <div class="grid max-w-md justify-items-center gap-2">
        <h3 class="text-sm font-semibold">已删除实体不可用</h3>
        <p class="text-sm text-muted-foreground">数据表已删除，样本数据不会继续加载。</p>
      </div>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center" v-else-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="error">
      <div class="grid max-w-md justify-items-center gap-2">
        <h3 class="text-sm font-semibold">样本数据加载失败</h3>
        <p class="text-sm text-muted-foreground">{{ error }}</p>
      </div>
    </div>

    <div class="min-h-0 flex-1 overflow-hidden rounded-md border bg-background" v-else-if="columns.length && rows.length">
      <ScrollArea class="h-full">
        <Table>
          <TableHeader class="sticky top-0 z-10 bg-background">
            <TableRow>
              <TableHead class="min-w-40" v-for="column in columns" :key="column.name">
                <div class="grid gap-0.5">
                  <span class="truncate">{{ column.name }}</span>
                  <span class="truncate text-xs font-normal text-muted-foreground" v-if="column.dataType">{{ column.dataType }}</span>
                </div>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-for="(row, rowIndex) in rows" :key="rowIndex">
              <TableCell class="max-w-80 align-top" v-for="(column, columnIndex) in columns" :key="`${rowIndex}-${column.name}`">
                <span class="block max-h-24 overflow-auto whitespace-pre-wrap wrap-break-word text-xs">
                  {{ sampleDataCellValue(row[columnIndex]) }}
                </span>
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </ScrollArea>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else>
      <div class="grid max-w-md justify-items-center gap-2">
        <h3 class="text-sm font-semibold">暂无样本数据</h3>
        <p class="text-sm text-muted-foreground">接口没有返回 columns 或 rows，可能尚未采集样本数据。</p>
      </div>
    </div>
  </section>
</template>
