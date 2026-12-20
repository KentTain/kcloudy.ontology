<template>
  <Dialog :open="open" @update:open="close">
    <DialogContent
      class="flex max-h-[88vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-2xl"
      :show-close-button="!busy"
      @interact-outside="(event) => event.preventDefault()"
    >
      <DialogHeader class="shrink-0 border-b px-6 py-5">
        <DialogTitle>{{ isEdit ? "编辑本体应用" : "新增本体应用" }}</DialogTitle>
        <DialogDescription>
          {{
            isEdit
              ? `应用标识：${application?.name}。维护应用名称与说明。`
              : "创建应用并持久化业务域、数据库、术语库关联。失败后保留标识，重试继续未完成步骤。"
          }}
        </DialogDescription>
      </DialogHeader>
      <form class="flex min-h-0 flex-1 flex-col overflow-hidden" novalidate @submit="submitForm">
        <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-5" data-slot="application-form-body">
          <div class="grid items-start gap-4" :class="isEdit ? '' : 'sm:grid-cols-2'">
            <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>应用名称 <span class="text-destructive">*</span></FormLabel>
                <FormControl><Input placeholder="请输入应用名称" v-bind="componentField" :disabled="busy" /></FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
            <FormField name="name" v-if="!isEdit" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>应用标识 <span class="text-destructive">*</span></FormLabel>
                <FormControl><Input placeholder="请输入应用标识" v-bind="componentField" :disabled="busy" /></FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>

          <template v-if="!isEdit">
            <FormField
              v-for="candidate in candidates"
              :key="candidate.key"
              v-slot="{ handleChange, value }"
              :name="candidate.key"
              :validate-on-blur="false"
            >
              <FormItem>
                <FormLabel>{{ candidate.label }}</FormLabel>
                <FormControl>
                  <UniversalSelect
                    multiple
                    label-key="label"
                    value-key="value"
                    :disabled="busy || !!candidate.error"
                    :loading="candidate.loading"
                    :model-value="candidate.options.filter((option) => value?.includes(option.value))"
                    :options="candidate.options"
                    :placeholder="`选择${candidate.label}`"
                    @update:model-value="handleChange(mapOptionValues($event))"
                  />
                </FormControl>
                <FormMessage />
                <p class="text-xs text-destructive" role="alert" v-if="candidate.error">
                  {{ candidate.error }}
                  <Button size="sm" type="button" variant="link" @click="loadCandidates()">重新加载候选</Button>
                </p>
              </FormItem>
            </FormField>
          </template>
          <div class="space-y-1.5" data-testid="application-icon-section">
            <label class="text-sm font-medium">图标</label>
            <div class="flex flex-wrap items-center gap-3">
              <div class="flex size-10 shrink-0 items-center justify-center overflow-hidden rounded-lg border">
                <img v-if="iconPreviewUrl" :src="iconPreviewUrl" alt="上传图标预览" class="size-full object-cover">
                <ApplicationIcon
                  v-else
                  class="size-8"
                  :icon="iconKey"
                  :icon-file-id="iconFileId"
                  :name="application?.displayName || application?.name || ''"
                />
              </div>
              <IconPicker v-model="iconKey" class="w-56" placeholder="选择内置图标" />
              <FileDropzone
                compact
                :accept="['.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg']"
                :max-size-bytes="2 * 1024 * 1024"
                label="上传图标"
                :model-value="null"
                :disabled="iconUploading"
                data-testid="application-icon-upload"
                @update:model-value="handleIconFileSelected"
              />
              <Button
                v-if="iconKey || iconPreviewUrl || iconFileId"
                size="sm"
                type="button"
                variant="ghost"
                data-testid="application-icon-clear"
                @click="clearIconSelection"
              >
                清除
              </Button>
            </div>
            <p class="text-xs text-muted-foreground">
              内置键与上传互斥（上传优先）；上传图标在保存成功后转正个人文档库，失败不转正。
            </p>
          </div>
          <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>说明</FormLabel>
              <FormControl>
                <Textarea placeholder="请输入应用说明（可选）" v-bind="componentField" :disabled="busy" :rows="4" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <p class="text-sm text-destructive" role="alert" v-if="error">{{ error }}</p>
        </div>
        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="busy" @click="close(false)">取消</Button>
          <Button type="submit" :disabled="busy || (!isEdit && candidates.some((item) => item.loading || !!item.error))">
            {{ busy ? "保存中…" : isEdit ? "保存修改" : "创建应用" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { useForm } from "vee-validate";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";

import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FileDropzone,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
  Input,
  Textarea,
  UniversalSelect,
  usePlatformUpload,
} from "@/components";

import IconPicker from "@/components/common/form/icon-picker/IconPicker.vue";
import { list_libraries } from "@/document/api/library/library";
import { move_temp_files } from "@/document/api/library/temp";
import {
  createOntologyApplication,
  type OntologyApplication,
  updateOntologyApplication,
  updateOntologyApplicationConfig,
} from "@/ontology/api/governance/workspaceApplications";
import type { OntologyApplicationConfig } from "@/ontology/api/governance/workspaceBase";
import { metadataClient } from "@/ontology/api/om";
import type { ListDatabasesParams } from "@/ontology/api/om/definition/settings-services";
import { useOntologyConfirm, useOntologyDraftGuard } from "../use-ontology-workspace";
import ApplicationIcon from "./ApplicationIcon.vue";

/** 应用关联候选独立状态，不把读取失败当成无候选。 */
interface CandidateGroup {
  error: string;
  key: "domains" | "databases" | "glossaries";
  label: string;
  loading: boolean;
  options: { value: string; label: string }[];
}
const props = defineProps<{ open: boolean; application?: OntologyApplication }>();
const emit = defineEmits<{
  "update:open": [value: boolean];
  created: [name: string];
  saved: [name: string];
}>();
const isEdit = computed(() => !!props.application);
const schema = computed(() =>
  toTypedSchema(
    z.object({
      databases: z.array(z.string()),
      description: z.string().trim(),
      displayName: z.string().trim().min(1, "请填写应用名称"),
      domains: z.array(z.string()),
      glossaries: z.array(z.string()),
      name: isEdit.value
        ? z.string()
        : z
            .string()
            .trim()
            .regex(
              /^[A-Za-z][A-Za-z0-9_]{2,63}$/,
              "应用标识必须以字母开头，包含 3–64 个字母、数字或下划线"
            ),
    })
  )
);
const { handleSubmit, resetForm, meta, isSubmitting } = useForm({
  initialValues: {
    databases: [] as string[],
    description: "",
    displayName: "",
    domains: [] as string[],
    glossaries: [] as string[],
    name: "",
  },
  validationSchema: schema,
});
const candidates = ref<CandidateGroup[]>([
  { error: "", key: "domains", label: "关联业务域", loading: false, options: [] },
  { error: "", key: "databases", label: "关联数据库", loading: false, options: [] },
  { error: "", key: "glossaries", label: "关联术语库", loading: false, options: [] },
]);
const busy = computed(() => saving.value || isSubmitting.value || iconUploading.value);
const saving = ref(false);
const error = ref("");
const dirty = computed(() => props.open && meta.value.dirty);
const confirm = useOntologyConfirm();
let session = 0;
let catalogSequence = 0;
useOntologyDraftGuard(dirty, busy);

// ========== 图标区状态（P3-A：内置键 / 上传互斥，上传态仅持临时区 id） ==========
const iconKey = ref("");
/** 已转正的文档库文件引用（编辑回显） */
const iconFileId = ref("");
/** 本次上传的临时区 file_id（保存成功后转正并回写 config.iconFileId） */
const pendingTempFileId = ref("");
const iconPreviewUrl = ref("");
const { uploading: iconUploading, upload: uploadIconFile } = usePlatformUpload();

function resetIconState(): void {
  iconKey.value = props.application?.config?.iconKey || "";
  iconFileId.value = props.application?.config?.iconFileId || "";
  pendingTempFileId.value = "";
  if (iconPreviewUrl.value) URL.revokeObjectURL(iconPreviewUrl.value);
  iconPreviewUrl.value = "";
}

/** 本地选择即旁路上传临时区（缺口④同款）；失败提示且不留在途引用 */
async function handleIconFileSelected(file: File | null): Promise<void> {
  if (!file) return;
  const result = await uploadIconFile(file);
  if (!result) {
    toast.error("图标上传失败，请重试");
    return;
  }
  if (iconPreviewUrl.value) URL.revokeObjectURL(iconPreviewUrl.value);
  pendingTempFileId.value = result.id;
  iconPreviewUrl.value = URL.createObjectURL(file);
  iconKey.value = "";
  iconFileId.value = "";
}

/** 清除图标：内置键/上传/已转正引用一并撤选（保存后 config 不残留 iconFileId） */
function clearIconSelection(): void {
  iconKey.value = "";
  iconFileId.value = "";
  pendingTempFileId.value = "";
  if (iconPreviewUrl.value) URL.revokeObjectURL(iconPreviewUrl.value);
  iconPreviewUrl.value = "";
}

/** 选中内置键时撤下上传态（互斥：上传优先于内置键展示） */
watch(iconKey, (value) => {
  if (value) {
    pendingTempFileId.value = "";
    if (iconPreviewUrl.value) URL.revokeObjectURL(iconPreviewUrl.value);
    iconPreviewUrl.value = "";
    iconFileId.value = "";
  }
});

/**
 * 保存成功后图标收口：待转正临时文件 → 个人文档库 → config.iconFileId 回写。
 * 返回合并后的最终 config；转正失败降级为仅 iconKey（与存量行为同形）。
 */
async function finalizeIconConfig(
  appName: string,
  baseConfig: Partial<OntologyApplicationConfig>
): Promise<OntologyApplicationConfig> {
  const config = {
    ...baseConfig,
    iconKey: iconKey.value || null,
  } as OntologyApplicationConfig;
  if (!pendingTempFileId.value) {
    config.iconFileId = iconFileId.value || null;
  } else {
    const tempId = pendingTempFileId.value;
    pendingTempFileId.value = "";
    try {
      const response = await list_libraries({ page: 1, page_size: 100 });
      const personal = (response.data ?? []).find((library) => library.type === "personal");
      if (!personal) throw new Error("未找到个人文档库");
      const moved = await move_temp_files({ file_ids: [tempId], target_library_id: personal.id });
      const documentId = moved[0]?.id;
      if (!documentId) throw new Error("转正结果缺少文件 id");
      config.iconFileId = documentId;
    } catch (cause) {
      toast.warning(cause instanceof Error ? cause.message : "图标转正失败，已保留内置键");
      config.iconFileId = iconFileId.value || null;
    }
  }
  try {
    await updateOntologyApplicationConfig(appName, config);
  } catch (cause) {
    // config 回写失败降级为警示（create 路径应用已创建，重试会 409 失真）
    toast.warning(
      cause instanceof Error ? `图标配置保存失败：${cause.message}` : "图标配置保存失败"
    );
  }
  return config;
}

watch(
  () => [props.open, props.application] as const,
  ([open]) => {
    session++;
    catalogSequence++;
    error.value = "";
    resetIconState();
    if (!open) return;
    resetForm({
      values: {
        databases: props.application?.config?.metadataSources ?? [],
        description: props.application?.description || "",
        displayName: props.application?.displayName || props.application?.name || "",
        domains: props.application?.config?.productDomains ?? [],
        glossaries: props.application?.config?.linkedGlossaries ?? [],
        name: props.application?.name || "",
      },
    });
    if (!isEdit.value) void loadCandidates();
  },
  { immediate: true }
);
onBeforeUnmount(() => {
  session++;
  catalogSequence++;
});
/** 目录读取相互独立，最新弹窗请求才能更新候选。 */
async function loadCandidates(): Promise<void> {
  const sequence = ++catalogSequence;
  await Promise.allSettled(
    candidates.value.map(async (group) => {
      group.loading = true;
      group.error = "";
      try {
        const rows = await loadCatalog(group.key);
        if (sequence !== catalogSequence) return;
        group.options = rows.map((row) => ({
          label: `${row.displayName || row.name || row.fullyQualifiedName} · ${row.fullyQualifiedName || row.name}`,
          value: row.fullyQualifiedName || row.name || row.id,
        }));
      } catch (cause) {
        if (sequence === catalogSequence)
          group.error = cause instanceof Error ? cause.message : String(cause);
      } finally {
        if (sequence === catalogSequence) group.loading = false;
      }
    })
  );
}
/** 底座目录候选：域（ES 检索）/ 数据库（分页列表）/ 术语表（分页列表）。 */
async function loadCatalog(
  key: CandidateGroup["key"]
): Promise<
  { id: string; name?: string; displayName?: string | null; fullyQualifiedName?: string }[]
> {
  if (key === "domains") {
    const result = await metadataClient.api.domain.listDomains({ query: "", size: 1000 });
    return result.items as unknown as {
      id: string;
      name?: string;
      displayName?: string | null;
      fullyQualifiedName?: string;
    }[];
  }
  if (key === "databases") {
    const response = (await metadataClient.api.settingsServices.listDatabases({
      fields: "",
      limit: 1000,
    } as ListDatabasesParams)) as unknown as {
      data?: { id: string; name?: string; displayName?: string; fullyQualifiedName?: string }[];
    };
    return response.data ?? [];
  }
  const response = await metadataClient.api.glossary.listGlossaries({ limit: 1000 });
  const rows =
    (
      response as unknown as {
        data?: { id: string; name?: string; displayName?: string; fullyQualifiedName?: string }[];
      }
    ).data ?? [];
  return rows;
}
function mapOptionValues(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.map((option) => String((option as { value?: string })?.value ?? option));
}
const validateAndSubmit = handleSubmit(async (values) => {
  const activeSession = session;
  const app = props.application;
  saving.value = true;
  try {
    let appName: string;
    let baseConfig: Partial<OntologyApplicationConfig>;
    if (app) {
      const updated = await updateOntologyApplication(app.name, {
        description: values.description,
        displayName: values.displayName,
      });
      if (
        updated.id !== app.id ||
        updated.name !== app.name ||
        updated.displayName !== values.displayName
      ) {
        throw new Error("应用已提交，但回读名称或说明不一致，请刷新核查");
      }
      appName = app.name;
      baseConfig = { ...(app.config ?? {}) };
    } else {
      await createOntologyApplication({
        config: {
          linkedGlossaries: values.glossaries,
          metadataSources: values.databases,
          productDomains: values.domains,
        },
        description: values.description || null,
        displayName: values.displayName,
        name: values.name,
      });
      appName = values.name;
      baseConfig = {
        linkedGlossaries: values.glossaries,
        metadataSources: values.databases,
        productDomains: values.domains,
      };
    }
    // 图标收口（含临时文件转正 + config.iconFileId 回写）；转正失败仅降级提示，不阻断保存
    await finalizeIconConfig(appName, baseConfig);
    if (activeSession !== session) return;
    toast.success(app ? "应用名称和说明已保存" : "应用和关联已保存并回读核验");
    if (!app) emit("created", values.name);
    emit("saved", values.name);
    emit("update:open", false);
  } catch (cause) {
    if (activeSession === session)
      error.value = cause instanceof Error ? cause.message : String(cause);
  } finally {
    saving.value = false;
  }
});
/** 标准字段校验完成后调用服务，避免重复提交。 */
async function submitForm(event: Event): Promise<void> {
  event.preventDefault();
  if (
    busy.value ||
    !props.open ||
    (!isEdit.value && candidates.value.some((item) => item.loading || !!item.error))
  )
    return;
  error.value = "";
  await validateAndSubmit();
}
/** 取消与导航使用相同草稿保护，迟到的确认不关闭新弹窗。 */
async function close(open: boolean): Promise<void> {
  if (open || busy.value) return;
  const activeSession = session;
  if (
    dirty.value &&
    !(await confirm(
      isEdit.value ? "放弃编辑应用" : "放弃新增应用",
      "未提交的应用信息将清除。是否继续？"
    ))
  )
    return;
  if (activeSession === session) emit("update:open", false);
}
</script>
