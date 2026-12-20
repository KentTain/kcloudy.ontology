<script setup lang="ts">
/**
 * 本体包弹窗（C14 D3 · design：安装本体包 + 上传 JSON 双入口）
 *
 * 安装页签：内置包清单（术语/关系统计）+ 目标术语表名（缺省取包名），
 * 同名 409 零写入提示；上传页签：包 JSON 粘贴 → dryRun 预检（行级错误
 * 展示不落库）→ 正式导入原子生效。installed 事件回传父页刷新。
 *
 * 缺口④资产登记：本地文件选择即旁路上传临时区（不阻塞预检），正式导入
 * 成功后转正个人文档库留档；亦可从文档库选取（已在库，无需留档）。
 */

import { FolderOpen, Package, Upload } from "@lucide/vue";
import { ref, watch } from "vue";

import {
  Badge,
  Button,
  FileDropzone,
  Input,
  Modal,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components";
import LibraryFilePickerDialog from "@/components/common/upload/LibraryFilePickerDialog.vue";
import { download_library_file } from "@/document/api/library/document";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  installOntologyPack,
  listOntologyPacks,
  type OntologyPackSummary,
  type PackUploadResult,
  uploadOntologyPack,
} from "@/ontology/api/governance/ontologyPacks";
import { useImportArchive } from "@/ontology/composables/useImportArchive";

const props = defineProps<{ open: boolean }>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "installed"): void;
}>();

const packs = ref<OntologyPackSummary[]>([]);
const loading = ref(false);
const installing = ref("");
const installError = ref("");
const targetGlossary = ref("");
const selectedPack = ref("");

const uploadJson = ref("");
const uploadChecking = ref(false);
const uploadImporting = ref(false);
const uploadError = ref("");
const uploadPreview = ref<PackUploadResult | null>(null);
const uploadFileName = ref("");
const pickerOpen = ref(false);
// 受控页签：嵌套文档库弹窗关闭会引起内容重挂，default-value 会回退安装页签
const activeTab = ref("install");

const { archiveLocalFile, commitArchive, resetArchive } = useImportArchive();

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    installError.value = "";
    targetGlossary.value = "";
    selectedPack.value = "";
    uploadJson.value = "";
    uploadError.value = "";
    uploadPreview.value = null;
    uploadFileName.value = "";
    activeTab.value = "install";
    pickerOpen.value = false;
    resetArchive();
    void loadPacks();
  }
);

async function loadPacks() {
  loading.value = true;
  try {
    packs.value = await listOntologyPacks();
    if (!selectedPack.value && packs.value.length) selectedPack.value = packs.value[0].name;
  } catch (error) {
    notifyError(getErrorMessage(error, "包清单加载失败"));
  } finally {
    loading.value = false;
  }
}

async function handleInstall() {
  if (!selectedPack.value) return;
  installing.value = selectedPack.value;
  installError.value = "";
  try {
    const result = await installOntologyPack(selectedPack.value, targetGlossary.value || undefined);
    notifySuccess(
      `已安装 ${result.glossary}：术语 ${result.termsCreated}、关系 ${result.relationsCreated}`
    );
    emit("installed");
    emit("update:open", false);
  } catch (error) {
    // 409 同名冲突等停留弹窗展示明细
    installError.value = getErrorMessage(error, "安装失败");
  } finally {
    installing.value = "";
  }
}

function readText(source: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(source);
  });
}

/** FileDropzone @select：本地读 JSON 进粘贴框，并旁路上传临时区留档。 */
async function onFileSelect(files: File[]) {
  const file = files[0];
  if (!file) return;
  uploadFileName.value = file.name;
  uploadJson.value = await readText(file);
  uploadError.value = "";
  uploadPreview.value = null;
  resetArchive();
  void archiveLocalFile(file);
}

/** 从文档库选取：下载读文本进粘贴框（文件已在库，无需留档） */
async function handleLibrarySelect(payload: { documentId: string; name: string }) {
  try {
    const data = await download_library_file({ document_id: payload.documentId });
    // jsdom Blob 无 .text()，统一走 FileReader（浏览器/测试环境同路径）
    uploadJson.value = await readText(data instanceof Blob ? data : new Blob([String(data)]));
    uploadFileName.value = payload.name;
    uploadError.value = "";
    uploadPreview.value = null;
    resetArchive();
    // 嵌套弹窗开合会让 Tabs 回写默认页签，读取完成后显式拉回上传页签
    activeTab.value = "upload";
  } catch (error) {
    uploadError.value = getErrorMessage(error, "文档库文件读取失败");
  }
}

async function handleDryRun() {
  uploadChecking.value = true;
  uploadError.value = "";
  uploadPreview.value = null;
  try {
    const pack = JSON.parse(uploadJson.value) as Record<string, unknown>;
    uploadPreview.value = await uploadOntologyPack(pack, true);
  } catch (error) {
    uploadError.value =
      error instanceof SyntaxError
        ? "JSON 解析失败，请检查格式"
        : getErrorMessage(error, "预检失败");
  } finally {
    uploadChecking.value = false;
  }
}

async function handleImport() {
  uploadImporting.value = true;
  uploadError.value = "";
  try {
    const pack = JSON.parse(uploadJson.value) as Record<string, unknown>;
    const result = await uploadOntologyPack(pack, false);
    // 导入成功后转正个人文档库完成留档（失败静默，temp 由每日清理兜底）
    const archived = await commitArchive();
    notifySuccess(
      `已导入 ${result.glossary}：术语 ${result.termsCreated}、关系 ${result.relationsCreated}` +
        (archived ? "，原件已留档个人文档库" : "")
    );
    emit("installed");
    emit("update:open", false);
  } catch (error) {
    uploadError.value =
      error instanceof SyntaxError
        ? "JSON 解析失败，请检查格式"
        : getErrorMessage(error, "导入失败");
  } finally {
    uploadImporting.value = false;
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="本体包"
    size="lg"
    :mask-closable="!pickerOpen"
    @update:model-value="(value) => emit('update:open', value)"
  >
    <Tabs v-model="activeTab" class="py-2">
      <TabsList>
        <TabsTrigger value="install"><Package class="mr-1 size-3.5" /> 安装本体包</TabsTrigger>
        <TabsTrigger value="upload"><Upload class="mr-1 size-3.5" /> 上传 JSON</TabsTrigger>
      </TabsList>

      <!-- 安装内置包 -->
      <TabsContent value="install" class="space-y-3 pt-3">
        <div v-if="loading" class="py-6 text-center text-sm text-muted-foreground">加载中...</div>
        <div v-else class="max-h-64 space-y-2 overflow-auto" data-testid="pack-list">
          <label
            v-for="pack in packs"
            :key="pack.name"
            class="flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition"
            :class="selectedPack === pack.name ? 'border-primary bg-primary/5' : 'hover:border-primary/50'"
          >
            <input
              v-model="selectedPack"
              type="radio"
              :value="pack.name"
              class="mt-1"
              :data-testid="`pack-option-${pack.name}`"
            />
            <span class="min-w-0 flex-1">
              <span class="flex items-center gap-2 text-sm font-medium">
                {{ pack.displayName || pack.name }}
                <Badge variant="secondary" class="text-xs">
                  术语 {{ pack.termCount }} / 关系 {{ pack.relationCount }}
                </Badge>
              </span>
              <span v-if="pack.description" class="mt-1 block text-xs text-muted-foreground">
                {{ pack.description }}
              </span>
            </span>
          </label>
          <p v-if="!packs.length" class="py-6 text-center text-sm text-muted-foreground">
            暂无内置包
          </p>
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">目标术语表名（缺省取包名）</label>
          <Input v-model="targetGlossary" placeholder="hr-open" data-testid="pack-target-glossary" />
        </div>
        <p v-if="installError" class="text-sm text-destructive" data-testid="pack-install-error">
          {{ installError }}
        </p>
        <div class="flex justify-end">
          <Button
            size="sm"
            :disabled="!selectedPack || Boolean(installing)"
            data-testid="pack-install-button"
            @click="handleInstall"
          >
            {{ installing ? "安装中..." : "安装所选包" }}
          </Button>
        </div>
      </TabsContent>

      <!-- 上传包 JSON -->
      <TabsContent value="upload" class="space-y-3 pt-3">
        <p class="text-xs text-muted-foreground">
          粘贴包 JSON（结构校验与关系类型注册表校验全量预检；正式导入原子生效，同名 409 零写入）。
        </p>
        <div class="flex items-center gap-2">
          <FileDropzone
            compact
            :accept="['.json', 'application/json']"
            data-testid="pack-upload-file"
            @select="onFileSelect"
          >
            <template #trigger="{ open }">
              <Button variant="outline" size="sm" data-testid="pack-upload-file-button" @click="open">
                <Upload class="mr-1 h-4 w-4" /> {{ uploadFileName || "选择 JSON 文件" }}
              </Button>
            </template>
          </FileDropzone>
          <Button
            variant="outline"
            size="sm"
            data-testid="pack-library-button"
            @click="pickerOpen = true"
          >
            <FolderOpen class="mr-1 h-4 w-4" /> 从文档库选取
          </Button>
        </div>
        <textarea
          v-model="uploadJson"
          rows="8"
          class="w-full rounded-md border bg-transparent p-2 font-mono text-xs"
          placeholder='{"name": "custom-pack", "terms": [...]}'
          data-testid="pack-upload-json"
        />
        <div class="flex justify-end gap-2">
          <Button
            variant="outline"
            size="sm"
            :disabled="!uploadJson.trim() || uploadChecking"
            data-testid="pack-dryrun-button"
            @click="handleDryRun"
          >
            {{ uploadChecking ? "预检中..." : "dryRun 预检" }}
          </Button>
          <Button
            size="sm"
            :disabled="!uploadJson.trim() || uploadImporting"
            data-testid="pack-import-button"
            @click="handleImport"
          >
            {{ uploadImporting ? "导入中..." : "正式导入" }}
          </Button>
        </div>
        <div
          v-if="uploadPreview"
          class="rounded-lg border p-3 text-sm"
          data-testid="pack-upload-preview"
        >
          <template v-if="uploadPreview.valid">
            预检通过：术语 {{ uploadPreview.termCount }}、关系 {{ uploadPreview.relationCount }}，
            可正式导入。
          </template>
          <template v-else>
            <p class="font-medium text-destructive">预检失败（{{ uploadPreview.errors.length }} 项）</p>
            <ul class="mt-1 max-h-32 list-disc overflow-auto pl-5 text-xs text-destructive">
              <li v-for="(item, index) in uploadPreview.errors" :key="index">{{ item }}</li>
            </ul>
          </template>
        </div>
        <p v-if="uploadError" class="text-sm text-destructive" data-testid="pack-upload-error">
          {{ uploadError }}
        </p>
      </TabsContent>
    </Tabs>
  </Modal>

  <!-- 文档库选取弹窗独立于本体包 Modal（嵌套 Dialog 内容会随开关重挂） -->
  <LibraryFilePickerDialog
    v-model="pickerOpen"
    :accept="['.json']"
    @select="handleLibrarySelect"
  />
</template>
