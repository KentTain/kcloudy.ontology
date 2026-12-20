<script setup lang="ts">
/**
 * EntityImport 通用 CSV 导入对话框（C2 5.3）：上传 CSV → dryRun 预检
 * （逐行错误展示，重选文件即可重试）→ 正式导入（统计展示并 emit imported
 * 供页面刷新）。入口按钮的 D11 白名单门控由各列表页 supportsCsv() 承担。
 * 未传 rootFqn 时要求输入目标根 FQN（导入端点按 name 定位既有根）。
 *
 * 缺口④资产登记：本地文件选择即旁路上传临时区（不阻塞预检），正式导入
 * 成功后转正个人文档库留档；亦可从文档库选取（已在库，无需留档）。
 */
import { FolderOpen, Upload } from "@lucide/vue";
import { computed, ref, watch } from "vue";

import { Button, FileDropzone, Input, Modal } from "@/components";
import LibraryFilePickerDialog from "@/components/common/upload/LibraryFilePickerDialog.vue";
import { download_library_file } from "@/document/api/library/document";
import { getErrorMessage } from "@/framework/utils/feedback";
import {
  type CsvImportReport,
  type CsvRowError,
  importEntityCsv,
} from "@/ontology/api/shared/entityEngine";
import { useImportArchive } from "@/ontology/composables/useImportArchive";

const props = defineProps<{
  entityType: string;
  collection: string;
  /** 导入目标根 FQN；缺省时对话框内输入 */
  rootFqn?: string;
}>();

const emit = defineEmits<{ imported: [] }>();

const open = defineModel<boolean>({ default: false });

const rootFqnInput = ref("");
const csvText = ref("");
const fileName = ref("");
const prechecking = ref(false);
const importing = ref(false);
const precheckPassed = ref(false);
const rowErrors = ref<CsvRowError[]>([]);
const report = ref<CsvImportReport | null>(null);
const archiveNotice = ref("");
const pickerOpen = ref(false);

const { archiveLocalFile, commitArchive, resetArchive } = useImportArchive();

const effectiveRootFqn = computed(() => (props.rootFqn ?? rootFqnInput.value).trim());
const canVerify = computed(() => Boolean(csvText.value.trim() && effectiveRootFqn.value));

function resetVerification() {
  precheckPassed.value = false;
  rowErrors.value = [];
  report.value = null;
}

watch(open, (isOpen) => {
  if (isOpen) {
    rootFqnInput.value = "";
    csvText.value = "";
    fileName.value = "";
    archiveNotice.value = "";
    resetArchive();
    resetVerification();
  }
});

function readText(source: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(source);
  });
}

/** FileDropzone @select：本地读文本进既有导入链，并旁路上传临时区留档。 */
async function onFileSelect(files: File[]) {
  const file = files[0];
  if (!file) return;
  fileName.value = file.name;
  csvText.value = await readText(file);
  archiveNotice.value = "";
  resetArchive();
  void archiveLocalFile(file);
  resetVerification();
}

/** 从文档库选取：下载读文本进既有导入链（文件已在库，无需留档） */
async function handleLibrarySelect(payload: { documentId: string; name: string }) {
  try {
    const data = await download_library_file({ document_id: payload.documentId });
    // jsdom Blob 无 .text()，统一走 FileReader（浏览器/测试环境同路径）
    csvText.value = await readText(data instanceof Blob ? data : new Blob([String(data)]));
    fileName.value = payload.name;
    archiveNotice.value = "";
    resetArchive();
    resetVerification();
  } catch (error) {
    rowErrors.value = [{ row: 0, error: getErrorMessage(error, "文档库文件读取失败") }];
  }
}

function extractRowErrors(error: unknown): CsvRowError[] {
  const rows = (error as { response?: { data?: { errors?: CsvRowError[] } } })?.response?.data
    ?.errors;
  return rows ?? [{ row: 0, error: getErrorMessage(error, "导入失败") }];
}

async function runPrecheck() {
  prechecking.value = true;
  resetVerification();
  try {
    report.value = await importEntityCsv(
      props.collection,
      effectiveRootFqn.value,
      csvText.value,
      true
    );
    precheckPassed.value = true;
  } catch (error) {
    rowErrors.value = extractRowErrors(error);
  } finally {
    prechecking.value = false;
  }
}

async function runImport() {
  importing.value = true;
  try {
    report.value = await importEntityCsv(
      props.collection,
      effectiveRootFqn.value,
      csvText.value,
      false
    );
    emit("imported");
    // 导入成功后转正个人文档库完成留档（失败静默，temp 由每日清理兜底）
    const archived = await commitArchive();
    archiveNotice.value = archived ? "；原件已留档个人文档库" : "";
  } catch (error) {
    rowErrors.value = extractRowErrors(error);
    precheckPassed.value = false;
  } finally {
    importing.value = false;
  }
}
</script>

<template>
  <Modal v-model="open" title="导入 CSV" size="lg" :mask-closable="!pickerOpen">
    <div class="space-y-3 py-2" data-testid="csv-import-dialog">
      <p class="text-xs text-muted-foreground">
        实体类型: {{ entityType }}；任一行校验失败则整体不落库；预检通过后可正式导入。
      </p>

      <div v-if="!rootFqn">
        <label class="mb-1 block text-xs font-medium">目标根路径 *</label>
        <Input
          v-model="rootFqnInput"
          placeholder="导入目标的根实体路径"
          data-testid="csv-import-root-fqn"
        />
      </div>

      <div class="flex items-center gap-2">
        <FileDropzone
          compact
          :accept="['.csv', 'text/csv']"
          data-testid="csv-import-file"
          @select="onFileSelect"
        >
          <template #trigger="{ open }">
            <Button variant="outline" size="sm" data-testid="csv-import-file-button" @click="open">
              <Upload class="mr-1 h-4 w-4" /> {{ fileName || "选择 CSV 文件" }}
            </Button>
          </template>
        </FileDropzone>
        <Button
          variant="outline"
          size="sm"
          data-testid="csv-import-library-button"
          @click="pickerOpen = true"
        >
          <FolderOpen class="mr-1 h-4 w-4" /> 从文档库选取
        </Button>
      </div>
      <textarea
        v-model="csvText"
        class="h-32 w-full rounded-md border bg-transparent px-3 py-2 font-mono text-xs"
        placeholder="或直接粘贴 CSV 内容（含表头）"
        data-testid="csv-import-textarea"
        @input="resetVerification"
      />

      <div class="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          :disabled="!canVerify || prechecking"
          data-testid="csv-import-precheck"
          @click="runPrecheck"
        >
          预检（dryRun）
        </Button>
        <Button
          size="sm"
          :disabled="!precheckPassed || importing"
          data-testid="csv-import-commit"
          @click="runImport"
        >
          正式导入
        </Button>
      </div>

      <div
        v-if="report?.dryRun && precheckPassed"
        class="rounded-lg bg-emerald-600/10 px-3 py-2 text-sm text-emerald-700"
        data-testid="csv-import-precheck-passed"
      >
        校验通过（dryRun，未落库）：将创建 {{ report.created }}、更新 {{ report.updated }}
      </div>

      <div
        v-if="report && !report.dryRun"
        class="rounded-lg bg-emerald-600/10 px-3 py-2 text-sm text-emerald-700"
        data-testid="csv-import-success"
      >
        导入成功：创建 {{ report.created }}、更新 {{ report.updated }}{{ archiveNotice }}
      </div>

      <div
        v-if="rowErrors.length"
        class="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive"
        data-testid="csv-import-errors"
      >
        <p>校验失败：{{ rowErrors.length }} 行错误，未落库；可重选文件后重试</p>
        <ul class="mt-1 max-h-40 space-y-1 overflow-auto text-xs">
          <li v-for="item in rowErrors" :key="`${item.row}-${item.error}`" class="text-destructive">
            第 {{ item.row }} 行：{{ item.error }}
          </li>
        </ul>
      </div>
    </div>
  </Modal>

  <!-- 文档库选取弹窗独立于导入 Modal（嵌套 Dialog 内容会随开关重挂） -->
  <LibraryFilePickerDialog v-model="pickerOpen" :accept="['.csv']" @select="handleLibrarySelect" />
</template>
