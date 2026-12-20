<script lang="ts" setup>
import { watchDebounced } from "@vueuse/core";
import {
  AlertTriangleIcon,
  CheckCircle2Icon,
  FileTextIcon,
  Loader2Icon,
  Trash2Icon,
  UploadIcon,
  XCircleIcon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { parse as parseYaml } from "yaml";
import { Checkbox, FileDropzone } from "@/components";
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
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  type CreateDataContractRequest,
  type DataContractEntity,
  type DataContractImportMode,
  type DataContractValidationResult,
  metadataClient,
} from "@/ontology/api/om";
import { buildContractPatch, contractDisplayName, sanitizeCreateContract } from "./contract-utils";

type ContractImportFormat = "openmetadata" | "odcs";

interface ParsedPreview {
  description?: string;
  displayName?: string;
  features: string[];
  name?: string;
  status?: string;
  version?: string;
}

const props = withDefaults(
  defineProps<{
    entityId?: string;
    entityName?: string;
    entityType: string;
    existingContract?: DataContractEntity;
    format: ContractImportFormat;
    open: boolean;
  }>(),
  {
    entityId: undefined,
    entityName: undefined,
    existingContract: undefined,
  }
);

const emit = defineEmits<{
  imported: [];
  "update:open": [value: boolean];
}>();

const content = ref("");
const fileName = ref("");
const importMode = ref<DataContractImportMode>("merge");
const loading = ref(false);
const validating = ref(false);
const parseError = ref("");
const validationError = ref("");
const validation = ref<DataContractValidationResult>();
const preview = ref<ParsedPreview>();
const schemaObjects = ref<string[]>([]);
const selectedObjectName = ref("");
const createTestCases = ref(true);

const isOdcs = computed(() => props.format === "odcs");
const hasExistingContract = computed(() => Boolean(props.existingContract?.id));
const hasMultipleObjects = computed(() => isOdcs.value && schemaObjects.value.length > 1);
const title = computed(() => (isOdcs.value ? "导入 ODCS 契约" : "导入契约"));
const canImport = computed(
  () =>
    Boolean(content.value.trim()) &&
    Boolean(preview.value) &&
    !parseError.value &&
    !validationError.value &&
    !hasValidationErrors.value &&
    (!hasMultipleObjects.value || selectedObjectName.value)
);
const hasValidationErrors = computed(() => {
  if (validationError.value) {
    return true;
  }
  const result = validation.value;
  return Boolean(
    result &&
      (result.valid === false ||
        result.entityErrors?.length ||
        result.constraintErrors?.length ||
        (result.schemaValidation?.failed ?? 0) > 0)
  );
});
const validationIssues = computed(() => [
  ...(validation.value?.entityErrors ?? []),
  ...(validation.value?.constraintErrors ?? []),
]);
const schemaIssueFields = computed(() => [
  ...(validation.value?.schemaValidation?.failedFields ?? []).map((field) => `${field} - 未找到`),
  ...(validation.value?.schemaValidation?.duplicateFields ?? []).map((field) => `${field} - 重复`),
  ...(validation.value?.schemaValidation?.typeMismatchFields ?? []),
]);
const hasTypeMismatchWarnings = computed(
  () =>
    !hasValidationErrors.value &&
    Boolean(validation.value?.schemaValidation?.typeMismatchFields?.length)
);
const requiredFields = computed(() => (isOdcs.value ? ["apiVersion", "kind", "status"] : ["name"]));

watch(
  () => props.open,
  (open) => {
    if (open) {
      resetState();
    }
  }
);

watchDebounced(
  [content, selectedObjectName, () => props.format],
  () => {
    void parseAndValidate();
  },
  { debounce: 350 }
);

function resetState() {
  content.value = "";
  fileName.value = "";
  importMode.value = "merge";
  loading.value = false;
  validating.value = false;
  parseError.value = "";
  validationError.value = "";
  validation.value = undefined;
  preview.value = undefined;
  schemaObjects.value = [];
  selectedObjectName.value = "";
}

/** FileDropzone @select：YAML 扩展名预检由组件完成，通过后读文本。 */
async function onFileSelect(files: File[]) {
  const file = files[0];
  if (!file) {
    return;
  }
  fileName.value = file.name;
  content.value = await file.text();
}

function removeFile() {
  content.value = "";
  fileName.value = "";
  parseError.value = "";
  validationError.value = "";
  validation.value = undefined;
  preview.value = undefined;
  schemaObjects.value = [];
  selectedObjectName.value = "";
}

async function parseAndValidate() {
  const text = content.value.trim();
  parseError.value = "";
  validationError.value = "";
  validation.value = undefined;
  preview.value = undefined;
  schemaObjects.value = isOdcs.value ? schemaObjects.value : [];
  if (!text) {
    return;
  }

  let parsed: Record<string, unknown>;
  try {
    parsed = parseYaml(text) as Record<string, unknown>;
    if (!parsed || typeof parsed !== "object") {
      throw new Error("文件内容不是有效对象");
    }
  } catch (error) {
    parseError.value = error instanceof Error ? error.message : "解析失败";
    return;
  }

  if (isOdcs.value) {
    await parseOdcs(text, parsed);
  } else {
    parseOpenMetadata(parsed);
  }

  if (!parseError.value) {
    if (hasMultipleObjects.value && !selectedObjectName.value) {
      validation.value = undefined;
      return;
    }
    await validateContent(text);
  }
}

async function parseOdcs(text: string, parsed: Record<string, unknown>) {
  if (!parsed.apiVersion || !parsed.kind || !parsed.status) {
    parseError.value = "ODCS 契约必须包含 apiVersion、kind 和 status";
    return;
  }

  const description = parsed.description as { purpose?: string; usage?: string } | undefined;
  const features: string[] = [];
  if (Array.isArray(parsed.schema) && parsed.schema.length) {
    features.push("Schema");
  }
  if (Array.isArray(parsed.slaProperties) && parsed.slaProperties.length) {
    features.push("SLA");
  }
  if (Array.isArray(parsed.roles) && parsed.roles.length) {
    features.push("安全");
  }
  if (Array.isArray(parsed.quality) && parsed.quality.length) {
    features.push("质量");
  }
  if (Array.isArray(parsed.team) && parsed.team.length) {
    features.push("团队");
  }
  preview.value = {
    description: description?.purpose || description?.usage,
    features,
    name: String(parsed.name ?? ""),
    status: String(parsed.status ?? ""),
    version: String(parsed.version ?? "1.0.0"),
  };

  try {
    const result = await metadataClient.api.database.parseOdcsYaml(text);
    schemaObjects.value = result.schemaObjects ?? [];
    if (schemaObjects.value.length === 1) {
      selectedObjectName.value = schemaObjects.value[0] ?? "";
    } else if (schemaObjects.value.length > 1) {
      const currentSelected = schemaObjects.value.includes(selectedObjectName.value)
        ? selectedObjectName.value
        : "";
      const matchingObject = props.entityName
        ? schemaObjects.value.find((item) => item.toLowerCase() === props.entityName?.toLowerCase())
        : "";
      selectedObjectName.value = currentSelected || matchingObject || "";
    }
  } catch {
    schemaObjects.value = [];
    selectedObjectName.value = "";
  }
}

function handleOpenChange(nextOpen: boolean) {
  if (!nextOpen && loading.value) {
    return;
  }
  emit("update:open", nextOpen);
}

function validationStatusText() {
  if (parseError.value) {
    return "失败";
  }
  if (validating.value) {
    return "校验中";
  }
  if (validationError.value || hasValidationErrors.value) {
    return "失败";
  }
  if (hasTypeMismatchWarnings.value) {
    return "通过，有警告";
  }
  if (validation.value) {
    return "通过";
  }
  return "等待校验";
}

function validationStatusClass() {
  if (parseError.value || validationError.value || hasValidationErrors.value) {
    return "";
  }
  if (validating.value) {
    return "border-transparent bg-blue-600 text-white";
  }
  if (hasTypeMismatchWarnings.value) {
    return "border-transparent bg-amber-600 text-white";
  }
  if (validation.value) {
    return "border-transparent bg-emerald-600 text-white";
  }
  return "";
}

function parseOpenMetadata(parsed: Record<string, unknown>) {
  if (!parsed.name) {
    parseError.value = "契约必须包含 name";
    return;
  }

  const features: string[] = [];
  if (Array.isArray(parsed.schema) && parsed.schema.length) {
    features.push("Schema");
  }
  if (parsed.sla && Object.keys(parsed.sla as object).length) {
    features.push("SLA");
  }
  if (parsed.security && Object.keys(parsed.security as object).length) {
    features.push("安全");
  }
  if (Array.isArray(parsed.semantics) && parsed.semantics.length) {
    features.push("语义");
  }
  if (Array.isArray(parsed.odcsQualityRules) && parsed.odcsQualityRules.length) {
    features.push("质量");
  }

  preview.value = {
    description: String(parsed.description ?? ""),
    displayName: String(parsed.displayName ?? ""),
    features,
    name: String(parsed.name ?? ""),
    status: String(parsed.entityStatus ?? ""),
  };
}

async function validateContent(text: string) {
  validating.value = true;
  try {
    validation.value = isOdcs.value
      ? await metadataClient.api.database.validateOdcsYaml(text, {
          entityId: props.entityId || "",
          entityType: props.entityType,
          objectName: selectedObjectName.value || undefined,
        })
      : await metadataClient.api.database.validateContractYaml(text);
  } catch (error) {
    validationError.value = error instanceof Error ? error.message : "契约校验失败";
  } finally {
    validating.value = false;
  }
}

function parsedOpenMetadataPayload(): CreateDataContractRequest {
  const parsed = parseYaml(content.value) as Record<string, unknown>;
  if (!props.entityId) {
    throw new Error("缺少实体 ID，无法导入数据契约");
  }
  return sanitizeCreateContract({
    ...parsed,
    entity: {
      id: props.entityId,
      type: props.entityType,
    },
  });
}

async function importContract() {
  if (!props.entityId) {
    toast.error("缺少实体 ID，无法导入数据契约");
    return;
  }
  loading.value = true;
  try {
    if (isOdcs.value) {
      if (hasExistingContract.value) {
        await metadataClient.api.database.createOrUpdateContractFromOdcsYaml(content.value, {
          entityId: props.entityId,
          entityType: props.entityType,
          mode: importMode.value,
          objectName: selectedObjectName.value || undefined,
          createTestCases: createTestCases.value,
        });
      } else {
        await metadataClient.api.database.importContractFromOdcsYaml(content.value, {
          entityId: props.entityId,
          entityType: props.entityType,
          objectName: selectedObjectName.value || undefined,
          createTestCases: createTestCases.value,
        });
      }
    } else {
      await importOpenMetadataContract();
    }
    toast.success("数据契约导入成功");
    emit("imported");
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据契约导入失败");
  } finally {
    loading.value = false;
  }
}

async function importOpenMetadataContract() {
  const payload = parsedOpenMetadataPayload();
  if (hasExistingContract.value && importMode.value === "replace" && props.existingContract?.id) {
    await metadataClient.api.database.deleteContractById(props.existingContract.id);
    await metadataClient.api.database.createContract(payload);
    return;
  }
  if (hasExistingContract.value && importMode.value === "merge" && props.existingContract?.id) {
    const patch = buildContractPatch(props.existingContract, payload);
    if (patch.length) {
      await metadataClient.api.database.updateContract(props.existingContract.id, patch);
    }
    return;
  }

  await metadataClient.api.database.createContract(payload);
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[86vh] min-h-105 flex-col gap-0 p-0 sm:max-w-170" :class="content ? 'sm:max-w-225' : 'sm:max-w-170'">
      <DialogHeader class="shrink-0 px-6 pt-6 pb-4" :class="content ? 'border-b shadow-sm' : ''">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>将契约文件上传到此资产。</DialogDescription>
      </DialogHeader>

      <div class="min-h-0 flex-1 overflow-y-auto px-5 pt-0 pb-5">
        <div class="pt-4" v-if="!content">
          <FileDropzone
            class="min-h-64"
            :accept="['.yaml', '.yml']"
            :disabled="loading"
            @select="onFileSelect"
          >
            <template #empty>
              <span class="mb-4 flex size-12 items-center justify-center rounded-lg border bg-background">
                <UploadIcon class="size-5 text-muted-foreground" />
              </span>
              <span class="text-sm leading-5">
                <span class="font-semibold text-primary">点击上传</span>
                <span class="text-muted-foreground"> 或拖放</span>
              </span>
              <span class="mt-2 text-sm text-muted-foreground">支持 YAML 格式（.yaml, .yml）</span>
            </template>
          </FileDropzone>
        </div>

        <div class="grid min-h-87.5 gap-5 pt-4 lg:grid-cols-[minmax(0,1fr)_320px]" v-else>
          <div class="min-w-0 space-y-4">
            <div class="flex items-center justify-between gap-3 rounded-xl bg-muted/40 px-4 py-3">
              <div class="flex min-w-0 items-center gap-3">
                <FileTextIcon class="size-5 shrink-0 text-muted-foreground" />
                <span class="truncate text-sm font-semibold">{{ fileName || "contract.yaml" }}</span>
              </div>
              <Button size="icon" title="删除文件" type="button" variant="ghost" :disabled="loading" @click="removeFile">
                <Trash2Icon class="size-4" />
              </Button>
            </div>

            <div class="rounded-xl bg-muted/40 p-4" v-if="hasMultipleObjects">
              <div class="mb-3 text-sm font-semibold">检测到多个 Schema 对象</div>
              <Select v-model="selectedObjectName" :disabled="loading">
                <SelectTrigger><SelectValue placeholder="请选择要导入的 Schema 对象" /></SelectTrigger>
                <SelectContent>
                  <SelectItem v-for="object in schemaObjects" :key="object" :value="object">{{ object }}</SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div class="rounded-lg border p-4" v-if="preview">
              <label class="mb-3 flex items-center gap-2 text-sm" v-if="isOdcs">
                <Checkbox v-model="createTestCases" :disabled="loading" />
                按契约质量规则生成测试用例
              </label>
              <div class="mb-3 flex items-center justify-between gap-3">
                <h4 class="text-sm font-semibold">契约预览</h4>
                <Badge class="rounded-md" variant="outline" v-if="preview.status">{{ preview.status }}</Badge>
              </div>
              <div class="space-y-2 text-sm">
                <div class="grid grid-cols-[72px_minmax(0,1fr)] gap-3">
                  <span class="text-muted-foreground">名称</span>
                  <span class="truncate font-medium">{{ preview.name || "未指定" }}</span>
                </div>
                <div class="grid grid-cols-[72px_minmax(0,1fr)] gap-3" v-if="preview.displayName">
                  <span class="text-muted-foreground">显示名</span>
                  <span class="truncate">{{ preview.displayName }}</span>
                </div>
                <div class="grid grid-cols-[72px_minmax(0,1fr)] gap-3" v-if="preview.version">
                  <span class="text-muted-foreground">版本</span>
                  <span>{{ preview.version }}</span>
                </div>
                <p class="pt-1 text-muted-foreground" v-if="preview.description">{{ preview.description }}</p>
                <div class="flex flex-wrap gap-2 pt-2" v-if="preview.features.length">
                  <Badge class="rounded-md" variant="secondary" v-for="feature in preview.features" :key="feature">{{ feature }}</Badge>
                </div>
              </div>
            </div>

            <div class="space-y-3" v-if="hasExistingContract">
              <div class="flex gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                <AlertTriangleIcon class="mt-0.5 size-5 shrink-0 text-amber-600" />
                <p>此实体已存在契约 <strong>{{ contractDisplayName(existingContract) }}</strong>，请选择下面的一项操作。</p>
              </div>

              <RadioGroup class="gap-3" v-model="importMode" :disabled="loading">
                <label
                  class="relative flex cursor-pointer gap-3 rounded-lg border p-4 transition hover:border-primary"
                  :class="importMode === 'merge' ? 'border-primary bg-primary/5' : 'border-border'"
                  @click="importMode = 'merge'">
                  <RadioGroupItem class="mt-1" value="merge" />
                  <div class="min-w-0 flex-1">
                    <div class="text-sm font-semibold">与现有合并</div>
                    <p class="mt-1 text-sm leading-6 text-muted-foreground">通过合并导入的契约字段更新现有契约。现有字段将被保留，除非在导入文件中特别指定。</p>
                  </div>
                </label>
                <label
                  class="relative flex cursor-pointer gap-3 rounded-lg border p-4 transition hover:border-primary"
                  :class="importMode === 'replace' ? 'border-primary bg-primary/5' : 'border-border'"
                  @click="importMode = 'replace'">
                  <RadioGroupItem class="mt-1" value="replace" />
                  <div class="min-w-0 flex-1">
                    <div class="text-sm font-semibold">替换整个契约</div>
                    <p class="mt-1 text-sm leading-6 text-muted-foreground">删除现有契约并从导入文件创建新契约。这将替换所有当前契约设置。</p>
                  </div>
                </label>
              </RadioGroup>
            </div>
          </div>

          <aside class="flex min-h-80 flex-col rounded-lg border p-4" :class="parseError ? 'border-red-100 bg-red-50' : 'bg-muted/30'">
            <div class="mb-4 flex items-center justify-between gap-3 border-b pb-4" :class="parseError ? 'border-red-100' : ''">
              <h4 class="text-sm font-semibold">{{ parseError ? "解析错误" : "Schema 校验" }}</h4>
              <Badge
                class="h-6 rounded-lg px-2 leading-5"
                :class="validationStatusClass()"
                :variant="parseError || validationError || hasValidationErrors ? 'destructive' : validation ? 'outline' : 'secondary'">
                {{ validationStatusText() }}
              </Badge>
            </div>

            <div class="min-h-0 flex-1 overflow-y-auto text-sm">
              <div class="space-y-4" v-if="parseError">
                <p class="leading-7 text-muted-foreground">无效的 {{ isOdcs ? "ODCS" : "OpenMetadata" }} 契约格式。以下字段为必填项：</p>
                <ul class="space-y-3">
                  <li class="flex items-center gap-3" v-for="field in requiredFields" :key="field">
                    <span class="size-2 rounded-full bg-destructive" />
                    <span>{{ field }}</span>
                  </li>
                </ul>
              </div>

              <div class="flex h-full min-h-52 flex-col items-center justify-center text-muted-foreground" v-else-if="validating">
                <Loader2Icon class="mb-3 size-5 animate-spin" />
                <p>正在校验契约结构...</p>
              </div>

              <div class="leading-7 text-muted-foreground" v-else-if="validationError">
                {{ validationError }}
              </div>

              <div class="space-y-4" v-else-if="validation && validation.schemaValidation?.failed && validation.schemaValidation.failed > 0">
                <p class="text-muted-foreground">以下字段存在问题：</p>
                <ul class="space-y-3">
                  <li class="flex items-start gap-3" v-for="field in schemaIssueFields" :key="field">
                    <span class="mt-2 size-2 shrink-0 rounded-full bg-destructive" />
                    <span class="wrap-break-word">{{ field }}</span>
                  </li>
                </ul>
              </div>

              <div class="space-y-4" v-else-if="validationIssues.length">
                <p class="text-muted-foreground">契约校验失败：</p>
                <ul class="space-y-3">
                  <li class="flex items-start gap-3" v-for="error in validationIssues" :key="error">
                    <span class="mt-2 size-2 shrink-0 rounded-full bg-destructive" />
                    <span class="wrap-break-word">{{ error }}</span>
                  </li>
                </ul>
              </div>

              <div class="space-y-4 text-muted-foreground" v-else-if="validation">
                <p v-if="validation.schemaValidation?.total">Schema 校验通过，{{ validation.schemaValidation.passed ?? 0 }} 个字段已验证。</p>
                <p v-else>契约语法有效。</p>
                <div class="space-y-2" v-if="hasTypeMismatchWarnings">
                  <p class="font-medium text-amber-700">类型不匹配警告</p>
                  <div class="flex items-center gap-2" v-for="field in validation.schemaValidation?.typeMismatchFields" :key="field">
                    <AlertTriangleIcon class="size-4 text-amber-600" />
                    <span>{{ field }}</span>
                  </div>
                </div>
              </div>

              <p class="text-muted-foreground" v-else>
                {{ hasMultipleObjects && !selectedObjectName ? "请选择 Schema 对象后开始校验。" : "等待文件内容校验。" }}
              </p>
            </div>

            <div class="mt-auto space-y-2 border-t pt-4 text-sm" :class="parseError ? 'border-red-100' : ''">
              <div class="flex items-center gap-2">
                <CheckCircle2Icon class="size-4 text-emerald-700" v-if="!parseError && content" />
                <XCircleIcon class="size-4 text-destructive" v-else-if="parseError" />
                <AlertTriangleIcon class="size-4 text-muted-foreground" v-else />
                <span>句法：<strong>{{ parseError ? "无效的" : content ? "有效的" : "等待中" }}</strong></span>
              </div>
              <div class="flex items-center gap-2" v-if="validation || validationError || hasValidationErrors">
                <CheckCircle2Icon class="size-4 text-emerald-700" v-if="validation && !validationError && !hasValidationErrors" />
                <XCircleIcon class="size-4 text-destructive" v-else />
                <span>
                  Schema：
                  <strong v-if="validationError || hasValidationErrors">错误</strong>
                  <template v-else>{{ validation?.schemaValidation?.passed ?? 0 }} 个字段已验证</template>
                </span>
              </div>
            </div>
          </aside>
        </div>
      </div>

      <DialogFooter class="m-0 shrink-0  px-6 py-4" :class="content ? 'border-t' : ''">
        <Button type="button" variant="ghost" :disabled="loading" @click="emit('update:open', false)">取消</Button>
        <Button type="button" :disabled="loading || validating || !canImport" @click="importContract">
          <Loader2Icon class="size-4 animate-spin" v-if="loading" />
          <UploadIcon class="size-4" v-else />
          导入
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
