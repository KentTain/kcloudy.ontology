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
import { type CreateDomain, type Domain, type DomainType, metadataClient } from "@/ontology/api/om";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import { tagOptionsFromLabels } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import type { EntityReferenceOption } from "@/ontology/components/om/common/user-picker/entity-reference-option";
import {
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import { DOMAIN_TYPE_OPTIONS } from "./domain-options";
import {
  createDomainPatch,
  domainDisplayName,
  domainFqn,
  normalizeTagOptionsForSubmit,
  referenceToExpertName,
  splitDomainTags,
} from "./domain-utils";

type DomainFormMode = "create" | "edit" | "subdomain";
type DomainFormValues = {
  description: string;
  displayName?: string;
  domainType: string;
  name: string;
};

const props = defineProps<{
  open: boolean;
  mode: DomainFormMode;
  domain?: Domain;
  parentDomain?: Domain;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [value: Domain];
}>();

const DEFAULT_DOMAIN_TYPE = "Consumer-aligned" satisfies DomainType;

const schema = toTypedSchema(
  z.object({
    description: z.string().trim().min(1, "请输入描述"),
    displayName: z.string().trim().optional(),
    domainType: z.string().trim().min(1, "请选择域类型"),
    name: z
      .string()
      .trim()
      .min(1, "请输入名称")
      .regex(/^[A-Za-z0-9_][A-Za-z0-9_.-]*$/, "名称只能包含字母、数字、下划线、点和短横线"),
  })
);

const saveLoading = ref(false);
const selectedOwners = ref<EntityReferenceOption[]>([]);
const selectedExperts = ref<EntityReferenceOption[]>([]);
const selectedTags = ref<TagLabelOption[]>([]);
const selectedGlossaryTerms = ref<TagLabelOption[]>([]);

const isEdit = computed(() => props.mode === "edit");
const dialogTitle = computed(() => {
  if (props.mode === "edit") {
    return "编辑域";
  }
  if (props.mode === "subdomain") {
    return `新增子域${props.parentDomain ? `：${domainDisplayName(props.parentDomain)}` : ""}`;
  }
  return "添加域";
});
const dialogDescription = computed(() =>
  props.mode === "edit"
    ? "更新域的展示信息、负责人、标签和术语。"
    : "创建数据市场中的业务域，用于组织子域、资产和数据产品。"
);

const { handleSubmit, resetForm } = useForm({
  initialValues: emptyValues(),
  validationSchema: schema,
});

watch(
  () => props.open,
  (open) => {
    if (open) {
      resetDialog();
    }
  }
);

const onSubmit = handleSubmit(async (values) => {
  saveLoading.value = true;
  try {
    const saved = isEdit.value ? await updateDomain(values) : await createDomain(values);
    toast.success(isEdit.value ? "域已保存" : "域已创建");
    emit("saved", saved);
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "域保存失败");
  } finally {
    saveLoading.value = false;
  }
});

function resetDialog() {
  const target = props.domain;
  const tags = splitDomainTags(target?.tags);
  resetForm({
    values: target
      ? {
          description: target.description ?? "",
          displayName: target.displayName ?? "",
          domainType: target.domainType ?? "",
          name: target.name ?? "",
        }
      : emptyValues(),
  });
  selectedOwners.value = optionsFromReferences(
    target?.owners?.length ? target.owners : target?.owner ? [target.owner] : []
  );
  selectedExperts.value = optionsFromReferences(target?.experts);
  selectedTags.value = tagOptionsFromLabels(tags.classificationTags);
  selectedGlossaryTerms.value = tagOptionsFromLabels(tags.glossaryTerms);
}

function emptyValues() {
  return {
    description: "",
    displayName: "",
    domainType: DEFAULT_DOMAIN_TYPE,
    name: "",
  };
}

async function createDomain(values: DomainFormValues) {
  const payload: CreateDomain = {
    description: values.description.trim(),
    displayName: values.displayName?.trim() || undefined,
    domainType: values.domainType as DomainType,
    experts: selectedExperts.value
      .map((option) => referenceToExpertName(option.reference))
      .filter(Boolean),
    name: values.name.trim(),
    owners: referencesFromOptions(selectedOwners.value),
    parent:
      props.mode === "subdomain" && props.parentDomain ? domainFqn(props.parentDomain) : undefined,
    tags: [
      ...normalizeTagOptionsForSubmit(selectedTags.value),
      ...normalizeTagOptionsForSubmit(selectedGlossaryTerms.value),
    ],
  };
  return metadataClient.api.domain.createDomain(payload);
}

async function updateDomain(values: DomainFormValues) {
  if (!props.domain?.id) {
    throw new Error("缺少域 ID，无法保存");
  }

  const next: Partial<Domain> = {
    description: values.description.trim(),
    displayName: values.displayName?.trim() || undefined,
    domainType: values.domainType as DomainType,
    experts: selectedExperts.value.map((option) => option.reference),
    owners: referencesFromOptions(selectedOwners.value),
    tags: [
      ...normalizeTagOptionsForSubmit(selectedTags.value),
      ...normalizeTagOptionsForSubmit(selectedGlossaryTerms.value),
    ],
  };
  const patch = createDomainPatch(props.domain, next);
  return patch.length
    ? metadataClient.api.domain.patchDomain(props.domain.id, patch)
    : props.domain;
}

function handleOpenChange(open: boolean) {
  if (!open && saveLoading.value) {
    return;
  }
  emit("update:open", open);
}

function handleDomainTypeChange(
  option: { label: string; value: DomainType } | Array<{ label: string; value: DomainType }> | null,
  handleChange: (value: string) => void
) {
  handleChange(Array.isArray(option) ? "" : (option?.value ?? ""));
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-3xl flex-col gap-0 p-0 sm:max-w-3xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ dialogTitle }}</DialogTitle>
        <DialogDescription>{{ dialogDescription }}</DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="domain-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid items-start gap-4 md:grid-cols-2">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span><span>名称</span></FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 Sales" :disabled="isEdit || saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>显示名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 销售域" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="domainType" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel><span class="text-destructive">*</span><span>域类型</span></FormLabel>
                  <FormControl>
                    <UniversalSelect
                      clearable
                      placeholder="请选择域类型"
                      :disabled="saveLoading"
                      :model-value="DOMAIN_TYPE_OPTIONS.find((option) => option.value === value) ?? null"
                      :options="DOMAIN_TYPE_OPTIONS"
                      @update:model-value="(option) => handleDomainTypeChange(option, handleChange)" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="owners" v-slot="{}" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>所有者</FormLabel>
                  <FormControl>
                    <UserPicker multiple placeholder="选择所有者" v-model="selectedOwners" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>
            <div class="grid items-start gap-4 md:grid-cols-2">
              <div class="grid gap-2">
                <Label>专家</Label>
                <UserPicker multiple placeholder="选择专家" v-model="selectedExperts" :disabled="saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>标签</Label>
                <TagPicker placeholder="选择标签" v-model="selectedTags" :disabled="saveLoading" />
              </div>
            </div>

            <div class="grid gap-2">
              <Label>术语</Label>
              <GlossaryTermPicker placeholder="选择术语" v-model="selectedGlossaryTerms" :disabled="saveLoading" />
            </div>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel><span class="text-destructive">*</span><span>描述</span></FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-18" placeholder="说明这个域覆盖的业务范围、资产边界和维护职责" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="handleOpenChange(false)">取消</Button>
          <Button type="submit" :disabled="saveLoading">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            {{ isEdit ? "保存" : "创建" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
