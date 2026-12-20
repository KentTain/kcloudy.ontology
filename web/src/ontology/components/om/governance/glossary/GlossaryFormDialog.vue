<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-2xl flex-col gap-0 p-0 sm:max-w-2xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle class="flex items-center gap-2">
          <span>{{ title }}</span>
          <SmartTooltip content-side="right" :content="helpText">
            <HelpCircleIcon class="size-4 text-muted-foreground" />
          </SmartTooltip>
        </DialogTitle>
        <DialogDescription>
          {{ isEdit ? "更新业务术语的展示信息、描述和治理属性。" : "创建用于承载组织标准术语的受控词汇集合。" }}
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="glossary-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid gap-4 md:grid-cols-2 items-start">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span> 名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 BusinessGlossary" :disabled="isEdit || saveLoading" />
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
                  <Textarea v-bind="componentField" class="min-h-16" placeholder="说明业务术语用途、适用范围或治理规则" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
            <FormField name="owners" v-slot="{}" :validate-on-blur="false">
              <FormItem>
                <FormLabel>所有者</FormLabel>
                <FormControl>
                  <UserPicker empty-text="暂无所有者" multiple placeholder="选择用户" v-model="selectedOwners" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="reviewers" v-slot="{}" :validate-on-blur="false">
              <FormItem>
                <FormLabel>审核者</FormLabel>
                <FormControl>
                  <UserPicker empty-text="暂无审核者" multiple placeholder="选择用户" v-model="selectedReviewers" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="tags" v-slot="{}" :validate-on-blur="false">
              <FormItem>
                <FormLabel>标签</FormLabel>
                <FormControl>
                  <UniversalSelect
                    empty-text="暂无标签"
                    multiple
                    placeholder="选择分类标签"
                    v-model="selectedTags"
                    :disabled="saveLoading"
                    :loading="tagLoading"
                    :options="mergedTagOptions"
                    @search="loadTagOptions" />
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

            <FormField name="mutuallyExclusive" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem class="flex items-center justify-between gap-3 rounded-md mb-2">
                <FormLabel>互斥</FormLabel>
                <div class="flex items-center justify-center gap-2 rounded-md">
                  <Switch :disabled="isEdit || saveLoading" :model-value="Boolean(value)" @update:model-value="(checked) => handleChange(checked === true)" />
                  <button
                    class="flex cursor-pointer items-center gap-1 text-left text-sm disabled:cursor-not-allowed disabled:opacity-50"
                    type="button"
                    :aria-pressed="Boolean(value)"
                    :disabled="isEdit || saveLoading"
                    @click="toggleMutuallyExclusive(value)">
                    <span>该业务术语下直属术语互斥</span>
                    <span class="inline-flex" @click.stop="handleTooltipClick">
                      <SmartTooltip content="启用后，同一实体只能应用直属术语中的一个。" content-side="top">
                        <HelpCircleIcon class="size-3.5 text-muted-foreground" />
                      </SmartTooltip>
                    </span>
                  </button>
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

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { HelpCircleIcon, Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { SmartTooltip, UniversalSelect } from "@/components";
import { Button } from "@/components/ui/button";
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
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { type CreateGlossary, type Glossary, metadataClient } from "@/ontology/api/om";
import DomainPicker from "@/ontology/components/om/common/domain-picker/DomainPicker.vue";
import {
  domainFqnsFromOptions,
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import { buildJsonPatch, conflictMessage, GLOSSARY_NAME_REGEX } from "./glossary-utils";
import {
  mergeOptions,
  normalizeTagForSubmit,
  ownerOptionsFromReferences,
  type TagLabelOption,
  tagOptionsFromLabels,
  useGlossaryFormSelectOptions,
} from "./use-glossary-form-select-options";

interface GlossaryFormValues {
  description: string;
  displayName: string;
  mutuallyExclusive: boolean;
  name: string;
}

const emit = defineEmits<{
  saved: [glossary: Glossary];
}>();

const open = ref(false);
const saveLoading = ref(false);
const editingRecord = ref<Glossary>();
const selectedOwners = ref<EntityReferenceOption[]>([]);
const selectedReviewers = ref<EntityReferenceOption[]>([]);
const selectedTags = ref<TagLabelOption[]>([]);
const selectedDomains = ref<EntityReferenceOption[]>([]);
const userStore = useMetadataUserStore();
const { loadTagOptions, tagLoading, tagOptions } = useGlossaryFormSelectOptions();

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
      .regex(GLOSSARY_NAME_REGEX, "名称只能包含字母、数字、空格、-、_、.、&、()"),
  })
);

const { handleSubmit, resetForm, setFieldValue } = useForm<GlossaryFormValues>({
  initialValues: defaultValues(),
  validationSchema: formSchema,
});

const isEdit = computed(() => Boolean(editingRecord.value));
const title = computed(() => (isEdit.value ? "编辑业务术语" : "新增业务术语"));
const mergedTagOptions = computed(() => mergeOptions(tagOptions.value, selectedTags.value));
const helpText =
  "业务术语是用于定义组织中的概念和术语的受控词汇集合。业务术语可以特定于某个域(例如, 业务术语, 技术术语)。在业务术语中, 可以定义标准术语、概念及其同义词和相关术语。还可以控制向业务术语中添加术语的人员和方式。";

function openCreateDialog() {
  editingRecord.value = undefined;
  resetSelectedOptions();
  resetForm({ values: defaultValues() });
  open.value = true;
  void loadAllSelectOptions();
}

function openEditDialog(glossary: Glossary) {
  editingRecord.value = glossary;
  selectedOwners.value = ownerOptionsFromReferences(glossary.owners);
  selectedReviewers.value = ownerOptionsFromReferences(glossary.reviewers);
  selectedTags.value = tagOptionsFromLabels(glossary.tags);
  selectedDomains.value = optionsFromReferences(glossary.domains, "fqn");
  resetForm({ values: valuesFromGlossary(glossary) });
  open.value = true;
  void loadAllSelectOptions();
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});

const onSubmit = handleSubmit(async (formValues) => {
  if (saveLoading.value) {
    return;
  }

  saveLoading.value = true;
  try {
    const saved = editingRecord.value
      ? await updateGlossary(editingRecord.value, formValues)
      : await createGlossary(formValues);
    toast.success(isEdit.value ? "业务术语已更新" : "业务术语已创建");
    emit("saved", saved);
    closeDialog();
  } catch (error) {
    toast.error(conflictMessage(error, isEdit.value ? "更新业务术语失败" : "创建业务术语失败"));
  } finally {
    saveLoading.value = false;
  }
});

async function createGlossary(values: GlossaryFormValues) {
  const owners = await selectedOwnersOrCurrentUser();
  const payload: CreateGlossary = {
    description: values.description.trim(),
    displayName: values.displayName.trim() || undefined,
    domains: domainFqnsFromOptions(selectedDomains.value),
    mutuallyExclusive: values.mutuallyExclusive,
    name: values.name.trim(),
    owners,
    reviewers: selectedReviewers.value.map((option) => option.reference),
    tags: selectedTags.value.map((option) => normalizeTagForSubmit(option.tag)),
  };

  return metadataClient.api.glossary.createGlossary(payload);
}

async function updateGlossary(original: Glossary, values: GlossaryFormValues) {
  if (!original.id) {
    throw new Error("业务术语缺少 ID，无法更新");
  }

  const patch = buildJsonPatch(original as unknown as Record<string, unknown>, {
    description: values.description.trim(),
    displayName: values.displayName.trim() || undefined,
    domains: referencesFromOptions(selectedDomains.value),
    owners: selectedOwners.value.map((option) => option.reference),
    reviewers: selectedReviewers.value.map((option) => option.reference),
    tags: selectedTags.value.map((option) => normalizeTagForSubmit(option.tag)),
  });

  if (patch.length === 0) {
    return original;
  }

  return metadataClient.api.glossary.patchGlossary(original.id, patch);
}

function defaultValues(): GlossaryFormValues {
  return {
    description: "",
    displayName: "",
    mutuallyExclusive: false,
    name: "",
  };
}

function valuesFromGlossary(glossary: Glossary): GlossaryFormValues {
  return {
    description: glossary.description ?? "",
    displayName: glossary.displayName ?? "",
    mutuallyExclusive: glossary.mutuallyExclusive ?? false,
    name: glossary.name,
  };
}

async function selectedOwnersOrCurrentUser() {
  if (selectedOwners.value.length > 0) {
    return referencesFromOptions(selectedOwners.value);
  }

  const currentUser = userStore.user ?? (await userStore.fetchCurrentUser());
  return [
    {
      displayName: currentUser.displayName,
      fullyQualifiedName: currentUser.fullyQualifiedName,
      id: currentUser.id,
      name: currentUser.name,
      type: "user",
    },
  ];
}

function loadAllSelectOptions() {
  void loadTagOptions();
}

function resetSelectedOptions() {
  selectedOwners.value = [];
  selectedReviewers.value = [];
  selectedTags.value = [];
  selectedDomains.value = [];
}

function toggleMutuallyExclusive(value: unknown) {
  if (isEdit.value || saveLoading.value) {
    return;
  }
  setFieldValue("mutuallyExclusive", !value);
}

function handleTooltipClick() {}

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
</script>
