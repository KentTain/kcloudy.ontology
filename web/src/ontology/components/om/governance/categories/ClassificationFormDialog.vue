<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { type Classification, type CreateClassification, metadataClient } from "@/ontology/api/om";
import DomainPicker from "@/ontology/components/om/common/domain-picker/DomainPicker.vue";
import {
  domainFqnsFromOptions,
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import { buildJsonPatch, conflictMessage, TAG_NAME_REGEX } from "./category-utils";

interface ClassificationFormValues {
  description: string;
  displayName: string;
  mutuallyExclusive: boolean;
  name: string;
}

const emit = defineEmits<{
  saved: [classification: Classification];
}>();

const open = ref(false);
const saveLoading = ref(false);
const editingRecord = ref<Classification>();
const selectedOwners = ref<EntityReferenceOption[]>([]);
const selectedDomains = ref<EntityReferenceOption[]>([]);

const formSchema = toTypedSchema(
  z.object({
    description: z.string().trim().min(1, "请输入描述"),
    displayName: z.string().trim().max(128, "显示名称不能超过128个字符").optional(),
    mutuallyExclusive: z.boolean(),
    name: z
      .string()
      .trim()
      .min(2, "名称长度需要在2到64个字符之间")
      .max(64, "名称长度需要在2到64个字符之间")
      .regex(TAG_NAME_REGEX, "名称只能包含字母、数字、空格、-、_、.、&、()"),
  })
);

const { handleSubmit, resetForm } = useForm<ClassificationFormValues>({
  initialValues: defaultValues(),
  validationSchema: formSchema,
});

const isEdit = computed(() => Boolean(editingRecord.value));
const title = computed(() => (isEdit.value ? "编辑分类" : "新增分类"));

function openCreateDialog() {
  editingRecord.value = undefined;
  resetSelectedOptions();
  resetForm({ values: defaultValues() });
  open.value = true;
}

function openEditDialog(classification: Classification) {
  editingRecord.value = classification;
  selectedOwners.value = optionsFromReferences(classification.owners);
  selectedDomains.value = optionsFromReferences(classification.domains, "fqn");
  resetForm({ values: valuesFromClassification(classification) });
  open.value = true;
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});

const onSubmit = handleSubmit(async (values) => {
  if (saveLoading.value) {
    return;
  }

  saveLoading.value = true;
  try {
    const saved = editingRecord.value
      ? await updateClassification(editingRecord.value, values)
      : await createClassification(values);
    toast.success(isEdit.value ? "分类已更新" : "分类已创建");
    emit("saved", saved);
    closeDialog();
  } catch (error) {
    toast.error(conflictMessage(error, isEdit.value ? "更新分类失败" : "创建分类失败"));
  } finally {
    saveLoading.value = false;
  }
});

async function createClassification(values: ClassificationFormValues) {
  const payload: CreateClassification = {
    description: values.description.trim(),
    displayName: values.displayName.trim() || undefined,
    domains: domainFqnsFromOptions(selectedDomains.value),
    mutuallyExclusive: values.mutuallyExclusive,
    name: values.name.trim(),
    owners: referencesFromOptions(selectedOwners.value),
  };

  return metadataClient.api.categories.createClassification(payload);
}

async function updateClassification(original: Classification, values: ClassificationFormValues) {
  if (!original.id) {
    throw new Error("分类缺少 ID，无法更新");
  }

  const patch = buildJsonPatch(original as unknown as Record<string, unknown>, {
    description: values.description.trim(),
    displayName: values.displayName.trim() || undefined,
    domains: referencesFromOptions(selectedDomains.value),
    mutuallyExclusive: values.mutuallyExclusive,
    owners: referencesFromOptions(selectedOwners.value),
  });

  if (patch.length === 0) {
    return original;
  }

  return metadataClient.api.categories.patchClassification(original.id, patch);
}

function defaultValues(): ClassificationFormValues {
  return {
    description: "",
    displayName: "",
    mutuallyExclusive: false,
    name: "",
  };
}

function valuesFromClassification(classification: Classification): ClassificationFormValues {
  return {
    description: classification.description ?? "",
    displayName: classification.displayName ?? "",
    mutuallyExclusive: classification.mutuallyExclusive ?? false,
    name: classification.name,
  };
}

function handleOpenChange(value: boolean) {
  open.value = value;
  if (!value) {
    resetForm({ values: defaultValues() });
    editingRecord.value = undefined;
    resetSelectedOptions();
  }
}

function closeDialog() {
  handleOpenChange(false);
}

function resetSelectedOptions() {
  selectedOwners.value = [];
  selectedDomains.value = [];
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-2xl flex-col gap-0 p-0 sm:max-w-2xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>
          {{ isEdit ? "更新分类的展示信息、描述和治理属性。" : "创建一个用于承载标签的分类体系。" }}
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="classification-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid gap-4 md:grid-cols-2">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span> 名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 PersonalData" :disabled="isEdit || saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>显示名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="用于页面展示的名称" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel><span class="text-destructive">*</span> 描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-16" placeholder="说明分类用途、适用范围或治理规则" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="owners" v-slot="{}" :validate-on-blur="false">
              <FormItem>
                <FormLabel>所有者</FormLabel>
                <FormControl>
                  <UserPicker empty-text="暂无用户" multiple placeholder="选择用户" v-model="selectedOwners" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
            <FormField name="domains" v-slot="{}" :validate-on-blur="false">
              <FormItem>
                <FormLabel>域</FormLabel>
                <FormControl>
                  <DomainPicker empty-text="暂无域" multiple placeholder="选择域" v-model="selectedDomains" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
            <FormField name="mutuallyExclusive" v-slot="{ value, handleChange }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>互斥</FormLabel>
                <div class="flex items-start gap-3 rounded-md border p-3">
                  <Checkbox :disabled="saveLoading" :model-value="value" @update:model-value="(checked) => handleChange(checked === true)" />
                  <div class="grid gap-1 text-sm">
                    <span>同一实体只能使用该分类下的一个标签</span>
                    <span class="text-xs text-muted-foreground" v-if="value">启用后可避免一个资产被标记多个互斥标签。</span>
                  </div>
                </div>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="closeDialog">取消</Button>
          <Button type="submit" :disabled="saveLoading">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            保存
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
