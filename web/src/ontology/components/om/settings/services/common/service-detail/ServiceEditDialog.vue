<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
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
  metadataClient,
  type ServiceCategory,
  type ServiceEntity,
  type SettingsTagLabel,
  type TagLabel,
} from "@/ontology/api/om";
import DomainPicker from "@/ontology/components/om/common/domain-picker/DomainPicker.vue";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import {
  normalizeTagForSubmit,
  type TagLabelOption,
  tagOptionsFromLabels,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import TierSelectPicker from "@/ontology/components/om/common/tier-select-picker/TierSelectPicker.vue";
import { buildJsonPatch } from "@/ontology/components/om/common/user-detail-utils";
import {
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import OwnerPeoplePicker from "@/ontology/components/om/common/user-picker/OwnerPeoplePicker.vue";
import { getServiceCategoryOption } from "../../services-options";
import type { ServiceDetailPermissions } from "../service-permissions";
import {
  getCertificationTag,
  getNonSystemTags,
  getTierTag,
  serviceDisplayName,
  stripHtml,
} from "./service-detail-utils";

interface ServiceEditFormValues {
  description: string;
  displayName: string;
}

const props = withDefaults(
  defineProps<{
    open: boolean;
    permissions: ServiceDetailPermissions;
    service?: ServiceEntity;
    serviceCategory?: ServiceCategory;
  }>(),
  {
    serviceCategory: "databaseServices",
  }
);

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [service: ServiceEntity];
}>();

const formSchema = toTypedSchema(
  z.object({
    description: z.string().max(4000, "描述不能超过4000个字符"),
    displayName: z.string().trim().max(128, "显示名不能超过128个字符"),
  })
);

const saveLoading = ref(false);
const ownerDraft = ref<EntityReferenceOption[]>([]);
const domainDraft = ref<EntityReferenceOption | null>(null);
const tagDraft = ref<TagLabelOption[]>([]);
const glossaryDraft = ref<TagLabelOption[]>([]);
const tierDraft = ref<TagLabelOption | null>(null);

const { handleSubmit, resetForm } = useForm<ServiceEditFormValues>({
  initialValues: emptyValues(),
  validationSchema: formSchema,
});

const title = computed(() =>
  props.service ? `编辑 ${serviceDisplayName(props.service)}` : "编辑服务详情"
);
const serviceCategoryLabel = computed(
  () => getServiceCategoryOption(props.serviceCategory)?.title ?? "服务"
);
const canEditDetails = computed(() => props.permissions.edit && !props.service?.deleted);

watch(
  () => [props.open, props.service],
  ([open]) => {
    if (!open) {
      return;
    }
    resetDialog();
  },
  { immediate: true }
);

const onSubmit = handleSubmit(async (values) => {
  if (!props.service?.id || saveLoading.value || !canEditDetails.value) {
    return;
  }

  const patch = buildPatch(values);
  if (!patch.length) {
    emit("update:open", false);
    return;
  }

  saveLoading.value = true;
  try {
    const saved = await metadataClient.api.settingsServices.patchService(
      props.serviceCategory,
      props.service.id,
      patch
    );
    toast.success(`${serviceCategoryLabel.value}已更新`);
    emit("saved", saved);
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存失败");
  } finally {
    saveLoading.value = false;
  }
});

function resetDialog() {
  const current = props.service;
  resetForm({
    values: current
      ? {
          description: stripHtml(current.description),
          displayName: current.displayName?.trim() || current.name?.trim() || "",
        }
      : emptyValues(),
  });
  ownerDraft.value = optionsFromReferences(current?.owners);
  domainDraft.value = domainOptionFromReferences(current?.domains);
  tagDraft.value = tagOptionsFromLabels(classificationTags(current));
  glossaryDraft.value = tagOptionsFromLabels(glossaryTags(current));
  tierDraft.value = tierTagOption(current);
}

function emptyValues(): ServiceEditFormValues {
  return {
    description: "",
    displayName: "",
  };
}

function handleOpenChange(nextOpen: boolean) {
  if (!nextOpen && saveLoading.value) {
    return;
  }
  emit("update:open", nextOpen);
}

function buildPatch(values: ServiceEditFormValues) {
  const current = props.service;
  if (!current || !canEditDetails.value) {
    return [];
  }

  const updated: ServiceEntity = {
    ...current,
    description: values.description.trim() || undefined,
    displayName: values.displayName.trim() || undefined,
    domains: domainDraft.value ? [domainDraft.value.reference] : [],
    owners: referencesFromOptions(ownerDraft.value),
    tags: normalizeServiceTagArray([
      ...certificationTags(current),
      ...tagDraft.value.map((option) => option.tag),
      ...glossaryDraft.value.map((option) => option.tag),
      ...(tierDraft.value ? [tierDraft.value.tag] : []),
    ]),
  };

  return buildJsonPatch(
    current as unknown as Record<string, unknown>,
    updated as unknown as Record<string, unknown>
  );
}

function classificationTags(current?: ServiceEntity) {
  return normalizeServiceTagLabels(
    getNonSystemTags(current?.tags).filter((tag) => tag.source !== "Glossary")
  );
}

function glossaryTags(current?: ServiceEntity) {
  return normalizeServiceTagLabels(
    (current?.tags ?? []).filter((tag) => tag.source === "Glossary")
  );
}

function certificationTags(current?: ServiceEntity) {
  const certification = getCertificationTag(current?.tags);
  return normalizeServiceTagLabels(certification ? [certification] : []);
}

function tierTagOption(current?: ServiceEntity) {
  const normalizedTier = normalizeServiceTagLabel(getTierTag(current?.tags));
  return normalizedTier
    ? {
        label: normalizedTier.displayName || normalizedTier.name || normalizedTier.tagFQN,
        tag: normalizedTier,
        value: normalizedTier.tagFQN,
      }
    : null;
}

function normalizeServiceTagLabel(tag?: SettingsTagLabel | TagLabel | null): TagLabel | undefined {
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
    style: tag.style as TagLabel["style"],
    tagFQN,
  };
}

function normalizeServiceTagLabels(
  tags?: Array<SettingsTagLabel | TagLabel | null | undefined>
): TagLabel[] {
  return (tags ?? [])
    .map((tag) => normalizeServiceTagLabel(tag))
    .filter((tag): tag is TagLabel => Boolean(tag));
}

function normalizeServiceTagArray(
  tags: Array<Parameters<typeof normalizeTagForSubmit>[0] | undefined>
) {
  return tags
    .filter((tag): tag is Parameters<typeof normalizeTagForSubmit>[0] => Boolean(tag?.tagFQN))
    .map(normalizeServiceTagForSubmit);
}

function normalizeServiceTagForSubmit(
  tag: Parameters<typeof normalizeTagForSubmit>[0]
): SettingsTagLabel {
  const normalized = normalizeTagForSubmit(tag);
  return {
    ...normalized,
    style: normalized.style as SettingsTagLabel["style"],
  };
}

function domainOptionFromReferences(references?: ServiceEntity["domains"]) {
  return optionsFromReferences(references, "fqn")[0] ?? null;
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-3xl flex-col gap-0 p-0 sm:max-w-3xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>统一更新显示名称、描述、域、所有者、分级、标签和术语。</DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="service-edit-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid gap-4 md:grid-cols-2 items-start">
              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>显示名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="请输入显示名称" :disabled="saveLoading || !canEditDetails" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <div class="grid gap-2">
                <Label>域</Label>
                <DomainPicker clearable placeholder="选择域" v-model="domainDraft" :disabled="saveLoading || !canEditDetails" />
              </div>
            </div>

            <div class="grid gap-2">
              <Label>所有者</Label>
              <OwnerPeoplePicker placeholder="选择所有者" v-model="ownerDraft" :disabled="saveLoading || !canEditDetails" />
            </div>

            <div class="grid gap-2">
              <Label>分级</Label>
              <TierSelectPicker placeholder="选择分级" v-model="tierDraft" :disabled="saveLoading || !canEditDetails" />
            </div>

            <div class="grid gap-2">
              <Label>标签</Label>
              <TagPicker placeholder="选择标签" v-model="tagDraft" :disabled="saveLoading || !canEditDetails" />
            </div>

            <div class="grid gap-2">
              <Label>术语</Label>
              <GlossaryTermPicker placeholder="选择术语" v-model="glossaryDraft" :disabled="saveLoading || !canEditDetails" />
            </div>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-18" placeholder="请输入描述" :disabled="saveLoading || !canEditDetails" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div class="rounded-md border border-dashed p-4 text-sm text-muted-foreground" v-if="!canEditDetails">当前用户没有可编辑字段权限。</div>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="emit('update:open', false)"> 取消 </Button>
          <Button type="submit" :disabled="saveLoading || !service?.id || !canEditDetails">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            保存
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
