<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { UniversalSelect } from "@/components";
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
import { Textarea } from "@/components/ui/textarea";
import {
  type CreateDataProduct,
  type DataProduct,
  type DataProductCertification,
  type EntityReference,
  metadataClient,
  type TagLabel,
} from "@/ontology/api/om";
import { DomainPicker } from "@/ontology/components/om/common/domain-picker";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import {
  normalizeTagForSubmit,
  sortTagOptionsByFamilyPriority,
  tagOptionsFromLabels,
  tagToOption,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import TierSelectPicker from "@/ontology/components/om/common/tier-select-picker/TierSelectPicker.vue";
import type { EntityReferenceOption } from "@/ontology/components/om/common/user-picker/entity-reference-option";
import {
  domainFqnsFromOptions,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import {
  buildDataProductMetadataPatch,
  getDataProductCertificationTag,
  getDataProductClassificationTags,
  getTierTag,
} from "./data-product-detail-types";

type DataProductFormMode = "create" | "edit";
type DataProductFormValues = {
  description: string;
  displayName?: string;
  name: string;
};

const props = defineProps<{
  open: boolean;
  mode: DataProductFormMode;
  dataProduct?: DataProduct;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [value: DataProduct];
}>();

const schema = toTypedSchema(
  z.object({
    description: z.string().trim().min(1, "请输入描述"),
    displayName: z.string().trim().optional(),
    name: z.string().trim().min(1, "请输入名称"),
  })
);

const saveLoading = ref(false);
const certificationLoading = ref(false);
const certificationOptions = ref<TagLabelOption[]>([]);
const selectedDomain = ref<EntityReferenceOption | null>(null);
const selectedOwners = ref<EntityReferenceOption[]>([]);
const selectedExperts = ref<EntityReferenceOption[]>([]);
const selectedTags = ref<TagLabelOption[]>([]);
const selectedGlossaryTerms = ref<TagLabelOption[]>([]);
const tierDraft = ref<TagLabelOption | null>(null);
const certificationDraft = ref<TagLabelOption | null>(null);

const isEdit = computed(() => props.mode === "edit");
const dialogTitle = computed(() => (isEdit.value ? "编辑数据产品" : "新增数据产品"));
const dialogDescription = computed(() =>
  isEdit.value
    ? "更新数据产品的域、展示信息、负责人、标签、术语、分级和认证。"
    : "创建数据产品，用于组织资产、负责人、文档、分级和认证。"
);
const canSubmit = computed(() => Boolean(selectedDomain.value) && !saveLoading.value);

const { handleSubmit, resetForm } = useForm({
  initialValues: emptyValues(),
  validationSchema: schema,
});

watch(
  () => props.open,
  (open) => {
    if (open) {
      resetDialog();
      void loadCertificationOptions();
    }
  }
);

const onSubmit = handleSubmit(async (values) => {
  if (!selectedDomain.value) {
    toast.error("请选择域");
    return;
  }

  saveLoading.value = true;
  try {
    const saved = isEdit.value ? await updateDataProduct(values) : await createDataProduct(values);
    toast.success(isEdit.value ? "数据产品已保存" : "数据产品已创建");
    emit("saved", saved);
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "数据产品保存失败");
  } finally {
    saveLoading.value = false;
  }
});

function resetDialog() {
  const target = props.dataProduct;
  resetForm({
    values: target
      ? {
          description: target.description ?? "",
          displayName: target.displayName ?? "",
          name: target.name ?? "",
        }
      : emptyValues(),
  });
  selectedDomain.value = optionsFromReferences(target?.domains, "fqn").at(0) ?? null;
  selectedOwners.value = optionsFromReferences(target?.owners);
  selectedExperts.value = optionsFromReferences(target?.experts);
  selectedTags.value = tagOptionsFromLabels(getDataProductClassificationTags(target?.tags));
  selectedGlossaryTerms.value = tagOptionsFromLabels(
    (target?.tags ?? []).filter((tag) => tag.source === "Glossary")
  );
  tierDraft.value = tagOptionFromLabel(getTierTag(target?.tags));
  certificationDraft.value = tagOptionFromLabel(getDataProductCertificationTag(target));
}

function emptyValues(): DataProductFormValues {
  return {
    description: "",
    displayName: "",
    name: "",
  };
}

async function createDataProduct(values: DataProductFormValues) {
  const payload: CreateDataProduct = {
    certification: certificationForSubmit(),
    description: values.description.trim(),
    displayName: values.displayName?.trim() || undefined,
    domains: domainFqnsFromOptions(selectedDomain.value ? [selectedDomain.value] : []) ?? [],
    experts: selectedExperts.value
      .map((option) => referenceToExpertName(option.reference))
      .filter(Boolean),
    name: values.name.trim(),
    owners: referencesFromOptions(selectedOwners.value),
    tags: normalizedSelectedTags(),
  };

  return metadataClient.api.dataProduct.createDataProduct(payload);
}

async function updateDataProduct(values: DataProductFormValues) {
  if (!props.dataProduct?.id) {
    throw new Error("缺少数据产品 ID，无法保存");
  }

  const next: Partial<DataProduct> = {
    certification: certificationForSubmit(),
    description: values.description.trim(),
    displayName: values.displayName?.trim() || undefined,
    domains: selectedDomain.value ? [selectedDomain.value.reference] : [],
    experts: selectedExperts.value.map((option) => option.reference),
    owners: referencesFromOptions(selectedOwners.value) ?? [],
    tags: normalizedSelectedTags(),
  };
  const patch = buildDataProductMetadataPatch(props.dataProduct, next);

  return patch.length
    ? metadataClient.api.dataProduct.patchDataProduct(props.dataProduct.id, patch)
    : props.dataProduct;
}

function normalizedSelectedTags() {
  const selectedOptions = [
    ...selectedTags.value,
    ...selectedGlossaryTerms.value,
    ...(tierDraft.value ? [tierDraft.value] : []),
  ];
  const optionsByValue = new Map(selectedOptions.map((option) => [option.value, option]));
  const usedValues = new Set<string>();
  const currentTags = props.dataProduct?.tags ?? [];
  const orderedCurrentTags = currentTags.flatMap((tag) => {
    const value = tag.tagFQN || tag.name || tag.displayName;
    const option = value ? optionsByValue.get(value) : undefined;
    if (!option || usedValues.has(option.value)) {
      return [];
    }
    usedValues.add(option.value);
    return [normalizeTagForSubmit(option.tag)];
  });
  const appendedTags = selectedOptions
    .filter((option) => !usedValues.has(option.value))
    .map((option) => {
      usedValues.add(option.value);
      return normalizeTagForSubmit(option.tag);
    });

  return [...orderedCurrentTags, ...appendedTags];
}

function tagOptionFromLabel(tag?: TagLabel) {
  const normalized = normalizeDataProductTagLabel(tag);
  return normalized ? (tagOptionsFromLabels([normalized])[0] ?? null) : null;
}

function normalizeDataProductTagLabel(tag?: TagLabel | null): TagLabel | undefined {
  if (!tag) {
    return undefined;
  }

  const tagFQN = tag.tagFQN || tag.name || tag.displayName;
  if (!tagFQN) {
    return undefined;
  }

  return {
    description: tag.description,
    displayName: tag.displayName,
    labelType: tag.labelType,
    name: tag.name,
    source: tag.source,
    state: tag.state,
    style: tag.style,
    tagFQN,
  };
}

function certificationForSubmit(): DataProductCertification | undefined {
  const tag = certificationDraft.value?.tag;
  if (!tag) {
    return undefined;
  }

  const currentTag = getDataProductCertificationTag(props.dataProduct);
  const currentCertification = props.dataProduct?.certification;
  const currentRecord =
    currentCertification &&
    typeof currentCertification === "object" &&
    "tagLabel" in currentCertification
      ? (currentCertification as DataProductCertification)
      : undefined;
  const sameTag = currentTag?.tagFQN === tag.tagFQN;
  const now = Date.now();

  return {
    appliedDate: sameTag ? currentRecord?.appliedDate || now : now,
    expiryDate: sameTag
      ? currentRecord?.expiryDate || now + 90 * 24 * 60 * 60 * 1000
      : now + 90 * 24 * 60 * 60 * 1000,
    tagLabel: normalizeTagForSubmit(tag),
  };
}

async function loadCertificationOptions() {
  certificationLoading.value = true;
  try {
    const response = await metadataClient.api.categories.listTags({
      disabled: false,
      fields: ["usageCount", "owners", "domains"],
      limit: 100,
      page: 1,
      parent: "Certification",
    });
    certificationOptions.value = mergeTagOptions(
      sortTagOptionsByFamilyPriority(response.data.map(tagToOption), "Certification"),
      certificationDraft.value
    );
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "认证列表加载失败");
  } finally {
    certificationLoading.value = false;
  }
}

function mergeTagOptions(options: TagLabelOption[], selected?: TagLabelOption | null) {
  const map = new Map<string, TagLabelOption>();
  for (const option of selected ? [selected, ...options] : options) {
    if (option.value) {
      map.set(option.value, option);
    }
  }
  return [...map.values()];
}

function referenceToExpertName(reference: EntityReference) {
  return reference.name || reference.fullyQualifiedName || reference.displayName || "";
}

function handleOpenChange(open: boolean) {
  if (!open && saveLoading.value) {
    return;
  }
  emit("update:open", open);
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-2xl flex-col gap-0 p-0 sm:max-w-2xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ dialogTitle }}</DialogTitle>
        <DialogDescription>{{ dialogDescription }}</DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid items-start gap-4 md:grid-cols-2">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span><span>名称</span></FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 Customer360" :disabled="isEdit || saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>显示名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 客户 360" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <div class="grid items-start gap-4 md:grid-cols-2">
              <div class="grid gap-2">
                <Label>分级</Label>
                <TierSelectPicker placeholder="选择分级" v-model="tierDraft" :disabled="saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>认证</Label>
                <UniversalSelect
                  clearable
                  label-key="label"
                  loading-text="认证加载中..."
                  placeholder="选择认证"
                  value-key="value"
                  v-model="certificationDraft"
                  :disabled="saveLoading || certificationLoading"
                  :loading="certificationLoading"
                  :options="certificationOptions" />
              </div>
            </div>

            <div class="grid gap-2">
              <Label><span class="text-destructive">*</span><span>域</span></Label>
              <DomainPicker placeholder="选择域" v-model="selectedDomain" :disabled="saveLoading" />
            </div>

            <div class="grid items-start gap-4 md:grid-cols-1">
              <div class="grid gap-2">
                <Label>所有者</Label>
                <UserPicker multiple placeholder="选择所有者" v-model="selectedOwners" :disabled="saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>专家</Label>
                <UserPicker multiple placeholder="选择专家" v-model="selectedExperts" :disabled="saveLoading" />
              </div>
            </div>

            <div class="grid items-start gap-4 md:grid-cols-1">
              <div class="grid gap-2">
                <Label>标签</Label>
                <TagPicker placeholder="选择标签" v-model="selectedTags" :disabled="saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>术语</Label>
                <GlossaryTermPicker placeholder="选择术语" v-model="selectedGlossaryTerms" :disabled="saveLoading" />
              </div>
            </div>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel><span class="text-destructive">*</span><span>描述</span></FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-18" placeholder="说明数据产品的目标用户、包含资产和服务边界" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="handleOpenChange(false)">取消</Button>
          <Button type="submit" :disabled="!canSubmit">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            {{ isEdit ? "保存" : "创建" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
