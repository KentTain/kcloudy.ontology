<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { HelpCircleIcon, Loader2Icon, PlusIcon, Trash2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { SmartTooltip } from "@/components";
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
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  type CreateGlossaryTerm,
  type Glossary,
  type GlossaryTerm,
  metadataClient,
  type TermReference,
} from "@/ontology/api/om";
import CustomTagInput from "@/ontology/components/om/common/custom-tag-input/CustomTagInput.vue";
import DomainPicker from "@/ontology/components/om/common/domain-picker/DomainPicker.vue";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import {
  type TagLabelOption,
  tagOptionsFromFqns,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import {
  domainFqnsFromOptions,
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import {
  buildJsonPatch,
  conflictMessage,
  GLOSSARY_NAME_REGEX,
  glossaryDisplayName,
  normalizeGlossaryFqn,
  relatedTermsToFqns,
  splitCsvValues,
  termReferencesFromRows,
  termRelationsFromOptions,
} from "./glossary-utils";
import {
  normalizeTagForSubmit,
  ownerOptionsFromReferences,
  tagOptionsFromLabels,
} from "./use-glossary-form-select-options";

const urlPlaceholder = "https://example.com";

interface GlossaryTermFormValues {
  description: string;
  displayName: string;
  domains: string[];
  mutuallyExclusive: boolean;
  name: string;
  relatedTerms: string;
  synonyms: string[];
}

const props = defineProps<{
  glossary?: Glossary;
}>();

const emit = defineEmits<{
  saved: [term: GlossaryTerm, mode: "create" | "edit", parent?: GlossaryTerm];
}>();

const open = ref(false);
const saveLoading = ref(false);
const editingRecord = ref<GlossaryTerm>();
const creatingParent = ref<GlossaryTerm>();
const references = ref<TermReference[]>([]);
const referenceErrors = ref<Record<number, string>>({});
const selectedOwners = ref<EntityReferenceOption[]>([]);
const selectedReviewers = ref<EntityReferenceOption[]>([]);
const selectedTags = ref<TagLabelOption[]>([]);
const selectedRelatedTerms = ref<TagLabelOption[]>([]);
const selectedDomains = ref<EntityReferenceOption[]>([]);
const userStore = useMetadataUserStore();

const formSchema = toTypedSchema(
  z.object({
    description: z.string().trim().min(1, "请输入描述"),
    displayName: z.string().trim().max(128, "显示名称不能超过128个字符").optional(),
    domains: z.array(z.string()).optional(),
    mutuallyExclusive: z.preprocess((value) => value ?? false, z.boolean()),
    name: z
      .string()
      .trim()
      .min(2, "名称长度需要在2到64个字符之间")
      .max(64, "名称长度需要在2到64个字符之间")
      .regex(GLOSSARY_NAME_REGEX, "名称只能包含字母、数字、空格、-、_、.、&、()"),
    relatedTerms: z.string().optional(),
    synonyms: z.array(z.string()).optional(),
  })
);

const { handleSubmit, resetForm, setFieldValue, values } = useForm<GlossaryTermFormValues>({
  initialValues: defaultValues(),
  validationSchema: formSchema,
});

const isEdit = computed(() => Boolean(editingRecord.value));
const isCreatingChild = computed(() => !isEdit.value && Boolean(creatingParent.value));
const title = computed(() =>
  isEdit.value ? "编辑术语" : isCreatingChild.value ? "新增子术语" : "新增术语"
);
const currentGlossaryFqn = computed(() =>
  props.glossary ? normalizeGlossaryFqn(props.glossary) : ""
);

async function openCreateDialog(parent?: GlossaryTerm) {
  if (!currentGlossaryFqn.value) {
    toast.error("请先选择业务术语");
    return;
  }
  if (parent && !normalizeGlossaryFqn(parent)) {
    toast.error("父术语缺少路径，无法添加子术语");
    return;
  }
  if (parent && (parent.entityStatus ?? "Approved") !== "Approved") {
    toast.warning("仅已批准的术语可以添加子术语");
    return;
  }
  editingRecord.value = undefined;
  creatingParent.value = parent;
  references.value = [];
  referenceErrors.value = {};
  resetSelectedOptions();
  resetForm({ values: defaultValues() });
  open.value = true;
}

async function openEditDialog(term: GlossaryTerm) {
  if (!term.id && !term.fullyQualifiedName) {
    toast.error("术语缺少 ID 或路径，无法编辑");
    return;
  }

  creatingParent.value = undefined;
  open.value = true;
  saveLoading.value = true;
  referenceErrors.value = {};
  try {
    const detail = term.fullyQualifiedName
      ? await metadataClient.api.glossary.getGlossaryTermByFqn(term.fullyQualifiedName, {
          fields: [
            "owners",
            "reviewers",
            "tags",
            "relatedTerms",
            "references",
            "synonyms",
            "domains",
            "extension",
          ],
        })
      : term;
    editingRecord.value = detail;
    references.value = detail.references?.length
      ? detail.references.map((item) => ({ ...item }))
      : [];
    selectedOwners.value = ownerOptionsFromReferences(detail.owners);
    selectedReviewers.value = ownerOptionsFromReferences(detail.reviewers);
    selectedTags.value = tagOptionsFromLabels(detail.tags);
    selectedRelatedTerms.value = tagOptionsFromFqns(
      splitCsvValues(relatedTermsToFqns(detail.relatedTerms)),
      "Glossary"
    );
    selectedDomains.value = optionsFromReferences(detail.domains, "fqn");
    resetForm({ values: valuesFromTerm(detail) });
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "术语详情加载失败");
    handleOpenChange(false);
  } finally {
    saveLoading.value = false;
  }
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});

const onSubmit = handleSubmit(async (formValues) => {
  if (saveLoading.value) {
    return;
  }

  if (!validateReferences()) {
    return;
  }

  saveLoading.value = true;
  try {
    const mode = editingRecord.value ? "edit" : "create";
    const saved = editingRecord.value
      ? await updateTerm(editingRecord.value, formValues)
      : await createTerm(formValues);
    toast.success(mode === "edit" ? "术语已更新" : "术语已创建");
    emit("saved", saved, mode, mode === "create" ? creatingParent.value : undefined);
    closeDialog();
  } catch (error) {
    toast.error(conflictMessage(error, isEdit.value ? "更新术语失败" : "创建术语失败"));
  } finally {
    saveLoading.value = false;
  }
});

async function createTerm(values: GlossaryTermFormValues) {
  if (!currentGlossaryFqn.value) {
    throw new Error("请先选择业务术语");
  }

  const owners = await selectedOwnersOrCurrentUser();
  const payload: CreateGlossaryTerm = {
    description: values.description.trim(),
    displayName: values.displayName.trim() || undefined,
    domains: values.domains.length ? values.domains : undefined,
    glossary: currentGlossaryFqn.value,
    mutuallyExclusive: Boolean(values.mutuallyExclusive),
    name: values.name.trim(),
    owners,
    parent: creatingParent.value
      ? { fullyQualifiedName: normalizeGlossaryFqn(creatingParent.value) }
      : undefined,
    references: termReferencesFromRows(references.value),
    relatedTerms: relatedTermFqns(),
    reviewers: selectedReviewers.value.map((option) => option.reference),
    synonyms: values.synonyms,
    tags: selectedTags.value.map((option) => normalizeTagForSubmit(option.tag)),
  };

  const created = await metadataClient.api.glossary.createGlossaryTerm(payload);

  return patchCreatedTermDomains(created);
}

async function updateTerm(original: GlossaryTerm, values: GlossaryTermFormValues) {
  if (!original.id) {
    throw new Error("术语缺少 ID，无法更新");
  }

  const patch = buildJsonPatch(original as unknown as Record<string, unknown>, {
    description: values.description.trim(),
    displayName: values.displayName.trim() || undefined,
    domains: referencesFromOptions(selectedDomains.value),
    mutuallyExclusive: Boolean(values.mutuallyExclusive),
    owners: selectedOwners.value.map((option) => option.reference),
    references: termReferencesFromRows(references.value),
    relatedTerms: termRelationsFromOptions(selectedRelatedTerms.value, original.relatedTerms),
    reviewers: selectedReviewers.value.map((option) => option.reference),
    synonyms: values.synonyms,
    tags: selectedTags.value.map((option) => normalizeTagForSubmit(option.tag)),
  });

  if (patch.length === 0) {
    return original;
  }

  return metadataClient.api.glossary.patchGlossaryTerm(original.id, patch);
}

async function patchCreatedTermDomains(created: GlossaryTerm) {
  const domains = referencesFromOptions(selectedDomains.value);
  if (!domains?.length) {
    return created;
  }

  if (!created.id) {
    throw new Error("术语已创建，但缺少 ID，无法设置域");
  }

  const patch = buildJsonPatch(created as unknown as Record<string, unknown>, {
    domains,
  });

  if (patch.length === 0) {
    return created;
  }

  return metadataClient.api.glossary.patchGlossaryTerm(created.id, patch);
}

function validateReferences() {
  const errors: Record<number, string> = {};
  references.value.forEach((reference, index) => {
    const hasName = Boolean(reference.name?.trim());
    const hasEndpoint = Boolean(reference.endpoint?.trim());
    if (!hasName && !hasEndpoint) {
      return;
    }
    if (!hasName) {
      errors[index] = "请输入参考资料名称";
      return;
    }
    if (!hasEndpoint) {
      errors[index] = "请输入参考资料 URL";
      return;
    }
    if (!isValidUrl(reference.endpoint || "")) {
      errors[index] = "请输入合法 URL";
    }
  });
  referenceErrors.value = errors;
  return Object.keys(errors).length === 0;
}

function isValidUrl(value: string) {
  try {
    new URL(value);
    return true;
  } catch {
    return false;
  }
}

function addReference() {
  references.value.push({ endpoint: "", name: "" });
}

function removeReference(index: number) {
  references.value.splice(index, 1);
  const errors = { ...referenceErrors.value };
  delete errors[index];
  referenceErrors.value = errors;
}

function defaultValues(): GlossaryTermFormValues {
  return {
    description: "",
    displayName: "",
    domains: [],
    mutuallyExclusive: false,
    name: "",
    relatedTerms: "",
    synonyms: [],
  };
}

function valuesFromTerm(term: GlossaryTerm): GlossaryTermFormValues {
  return {
    description: term.description ?? "",
    displayName: term.displayName ?? "",
    domains: domainFqnsFromReferences(term.domains),
    mutuallyExclusive: term.mutuallyExclusive ?? false,
    name: term.name,
    relatedTerms: relatedTermsToFqns(term.relatedTerms),
    synonyms: term.synonyms ?? [],
  };
}

function updateRelatedTerms(value: TagLabelOption[]) {
  selectedRelatedTerms.value = value;
  setFieldValue("relatedTerms", value.map((option) => option.value).join(", "));
}

function updateSynonyms(value: string[] | string) {
  setFieldValue("synonyms", Array.isArray(value) ? value : []);
}

function updateDomains(value: EntityReferenceOption | EntityReferenceOption[] | null) {
  selectedDomains.value = Array.isArray(value) ? value : value ? [value] : [];
  setFieldValue("domains", domainFqnsFromOptions(selectedDomains.value) ?? []);
}

function domainFqnsFromReferences(domains: GlossaryTerm["domains"]) {
  return (domains ?? [])
    .map((domain) => domain.fullyQualifiedName || domain.name || domain.id || "")
    .filter(Boolean);
}

function handleOpenChange(value: boolean) {
  open.value = value;
  if (!value) {
    resetForm({ values: defaultValues() });
    editingRecord.value = undefined;
    creatingParent.value = undefined;
    references.value = [];
    referenceErrors.value = {};
    resetSelectedOptions();
  }
}

function closeDialog() {
  handleOpenChange(false);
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

function relatedTermFqns() {
  return selectedRelatedTerms.value.map((option) => option.value).filter(Boolean);
}

function resetSelectedOptions() {
  selectedOwners.value = [];
  selectedReviewers.value = [];
  selectedTags.value = [];
  selectedRelatedTerms.value = [];
  selectedDomains.value = [];
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-2xl flex-col gap-0 p-0 sm:max-w-2xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>
          {{ isEdit
              ? "更新术语的定义、同义词、关联术语和治理属性。"
              : isCreatingChild
                ? `在“${glossaryDisplayName(creatingParent)}”下创建子术语。`
              : "在当前业务术语中创建标准术语。" }}
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="glossary-term-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid items-start gap-4 md:grid-cols-2">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    名称
                  </FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 Customer" :disabled="isEdit || saveLoading" />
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
                <FormLabel>
                  <span class="text-destructive">*</span>
                  描述
                </FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-16 max-h-28" placeholder="定义术语含义、适用范围和使用示例" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="tags" v-slot="{}" :validate-on-blur="false">
              <FormItem>
                <FormLabel>标签</FormLabel>
                <FormControl>
                  <TagPicker empty-text="暂无标签" placeholder="选择分类标签" v-model="selectedTags" :disabled="saveLoading" :show-line="false" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="relatedTerms" v-slot="{}" :validate-on-blur="false">
              <FormItem>
                <FormLabel>关联术语</FormLabel>
                <FormControl>
                  <GlossaryTermPicker
                    empty-text="暂无可关联术语"
                    placeholder="选择关联术语"
                    :disabled="saveLoading"
                    :exclude-fqns="editingRecord?.fullyQualifiedName ? [editingRecord.fullyQualifiedName] : []"
                    :model-value="selectedRelatedTerms"
                    :show-line="false"
                    @update:model-value="updateRelatedTerms" />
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

            <FormField name="domains" v-slot="{}" :validate-on-blur="false">
              <FormItem>
                <FormLabel>域</FormLabel>
                <FormControl>
                  <DomainPicker
                    empty-text="暂无域"
                    multiple
                    placeholder="选择域"
                    :disabled="saveLoading"
                    :model-value="selectedDomains"
                    @update:model-value="updateDomains" />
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

            <div class="grid items-start gap-4 md:grid-cols-1">
              <FormField name="synonyms" v-slot="{}" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>同义词</FormLabel>
                  <FormControl>
                    <CustomTagInput
                      clearable
                      placeholder="输入同义词后按回车"
                      value-format="array"
                      :disabled="saveLoading"
                      :model-value="values.synonyms"
                      @update:model-value="updateSynonyms" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="mutuallyExclusive" v-slot="{ handleChange, value }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>互斥</FormLabel>
                  <div
                    class="flex cursor-pointer items-start gap-3 rounded-md border px-3 py-1.75 shadow-xs"
                    :class="{ 'cursor-not-allowed opacity-60': saveLoading }"
                    @click="!saveLoading && handleChange(!value)">
                    <Switch
                      :disabled="saveLoading"
                      :model-value="Boolean(value)"
                      @click.stop="() => void 0"
                      @update:model-value="(checked) => handleChange(checked === true)" />
                    <div class="grid gap-1 text-sm">
                      <span class="inline-flex items-center gap-1">
                        <span>该术语下子术语互斥</span>
                        <span class="inline-flex" @click.stop="() => void 0">
                          <SmartTooltip content="启用后，同一实体只能应用直属子术语中的一个。" content-side="top">
                            <HelpCircleIcon class="size-3.5 text-muted-foreground" />
                          </SmartTooltip>
                        </span>
                      </span>
                    </div>
                  </div>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <div class="grid gap-3">
              <div class="flex items-center justify-between gap-3">
                <Label>参考资料</Label>
                <Button size="sm" type="button" variant="outline" :disabled="saveLoading" @click="addReference">
                  <PlusIcon class="size-4" />
                  添加参考资料
                </Button>
              </div>

              <div class="rounded-md border border-dashed p-4 text-sm text-muted-foreground" v-if="references.length === 0">暂无参考资料</div>
              <div class="grid gap-3 rounded-md border p-3" v-else>
                <div class="grid gap-2" v-for="(reference, index) in references" :key="index">
                  <div class="grid gap-3 md:grid-cols-[1fr_1fr_auto]">
                    <Input placeholder="参考资料名称" v-model="reference.name" :disabled="saveLoading" />
                    <Input :placeholder="urlPlaceholder" v-model="reference.endpoint" :disabled="saveLoading" />
                    <Button aria-label="删除参考资料" size="icon-sm" type="button" variant="ghost" :disabled="saveLoading" @click="removeReference(index)">
                      <Trash2Icon class="size-4" />
                    </Button>
                  </div>
                  <p class="text-xs text-destructive" v-if="referenceErrors[index]">
                    {{ referenceErrors[index] }}
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="closeDialog"> 取消 </Button>
          <Button type="submit" :disabled="saveLoading">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            保存
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
