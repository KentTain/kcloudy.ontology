<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, nextTick, ref, watch } from "vue";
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
  type DatabaseSchemaEntity,
  metadataClient,
  type SettingsTagLabel,
} from "@/ontology/api/om";
import DomainPicker from "@/ontology/components/om/common/domain-picker/DomainPicker.vue";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import {
  normalizeTagForSubmit,
  sortTagOptionsByFamilyPriority,
  type TagLabelOption,
  tagOptionsFromLabels,
  tagToOption,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import TierSelectPicker from "@/ontology/components/om/common/tier-select-picker/TierSelectPicker.vue";
import { buildJsonPatch } from "@/ontology/components/om/common/user-detail-utils";
import {
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import OwnerPeoplePicker from "@/ontology/components/om/common/user-picker/OwnerPeoplePicker.vue";
import {
  type DatabaseSchemaDetailPermissions,
  databaseSchemaDisplayName,
  getDatabaseSchemaCertificationTag,
  getNonSystemTags,
  getTierTag,
  normalizeDatabaseSchemaTagLabel,
  normalizeDatabaseSchemaTagLabels,
  stripHtml,
} from "./database-schema-detail-types";

interface DatabaseSchemaEditFormValues {
  description: string;
  displayName: string;
}

const props = defineProps<{
  databaseSchema?: DatabaseSchemaEntity;
  open: boolean;
  permissions: DatabaseSchemaDetailPermissions;
  /** T10：从「标注/挂域」快捷入口打开时聚焦对应字段 */
  focus?: "tags" | "domain";
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [databaseSchema: DatabaseSchemaEntity];
}>();

const formSchema = toTypedSchema(
  z.object({
    description: z.string().max(4000, "描述不能超过4000个字符"),
    displayName: z.string().trim().max(128, "显示名不能超过128个字符"),
  })
);

const saveLoading = ref(false);
const certificationLoading = ref(false);
const certificationOptions = ref<TagLabelOption[]>([]);
const ownerDraft = ref<EntityReferenceOption[]>([]);
const domainDraft = ref<EntityReferenceOption | null>(null);
const tagDraft = ref<TagLabelOption[]>([]);
const glossaryDraft = ref<TagLabelOption[]>([]);
const tierDraft = ref<TagLabelOption | null>(null);
const certificationDraft = ref<TagLabelOption | null>(null);

const { handleSubmit, resetForm } = useForm<DatabaseSchemaEditFormValues>({
  initialValues: emptyValues(),
  validationSchema: formSchema,
});

const title = computed(() =>
  props.databaseSchema
    ? `编辑 ${databaseSchemaDisplayName(props.databaseSchema)}`
    : "编辑数据库结构"
);
const canEditMetadata = computed(
  () =>
    !props.databaseSchema?.deleted &&
    (props.permissions.EditOwners ||
      props.permissions.EditTags ||
      props.permissions.EditGlossaryTerms ||
      props.permissions.EditTier ||
      props.permissions.EditCertification ||
      props.permissions.EditDomain)
);

watch(
  () => [props.open, props.databaseSchema],
  ([open]) => {
    if (!open) {
      return;
    }
    resetDialog();
    void loadCertificationOptions();
  },
  { immediate: true }
);

const highlightField = ref<"tags" | "domain" | null>(null);
let highlightTimer: number | undefined;

watch(
  () => props.open,
  (open) => {
    if (!open || !props.focus) {
      highlightField.value = null;
      return;
    }
    void nextTick(() => {
      document.querySelector(`[data-field="${props.focus}"]`)?.scrollIntoView({ block: "center" });
      highlightField.value = props.focus ?? null;
      if (highlightTimer !== undefined) {
        window.clearTimeout(highlightTimer);
      }
      highlightTimer = window.setTimeout(() => {
        highlightField.value = null;
      }, 2000);
    });
  }
);

const onSubmit = handleSubmit(async (values) => {
  if (!props.databaseSchema?.id || saveLoading.value) {
    return;
  }

  const patch = buildPatch(values);
  if (!patch.length) {
    emit("update:open", false);
    return;
  }

  saveLoading.value = true;
  try {
    const saved = await metadataClient.api.database.patchDatabaseSchema(
      props.databaseSchema.id,
      patch
    );
    toast.success("数据库结构已更新");
    emit("saved", saved);
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存失败");
  } finally {
    saveLoading.value = false;
  }
});

function resetDialog() {
  const current = props.databaseSchema;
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
  certificationDraft.value = certificationTagOption(current);
}

function emptyValues(): DatabaseSchemaEditFormValues {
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

function buildPatch(values: DatabaseSchemaEditFormValues) {
  const current = props.databaseSchema;
  if (!current) {
    return [];
  }

  const updated: DatabaseSchemaEntity = {
    ...current,
  };

  if (props.permissions.EditDisplayName) {
    updated.displayName = values.displayName.trim() || undefined;
  }

  if (props.permissions.EditDescription) {
    updated.description = values.description.trim() || undefined;
  }

  if (props.permissions.EditOwners) {
    updated.owners = referencesFromOptions(ownerDraft.value);
  }

  if (props.permissions.EditDomain) {
    updated.domains = domainDraft.value ? [domainDraft.value.reference] : [];
  }

  if (
    props.permissions.EditTags ||
    props.permissions.EditGlossaryTerms ||
    props.permissions.EditTier
  ) {
    updated.tags = normalizeSchemaTagArray([
      ...tagDraft.value.map((option) => option.tag),
      ...glossaryDraft.value.map((option) => option.tag),
      ...(tierDraft.value ? [tierDraft.value.tag] : []),
    ]);
  }

  if (props.permissions.EditCertification) {
    updated.certification = certificationDraft.value?.tag
      ? {
          tagLabel: normalizeSchemaTagForSubmit(certificationDraft.value.tag),
        }
      : undefined;
  }

  return buildJsonPatch(
    current as unknown as Record<string, unknown>,
    updated as unknown as Record<string, unknown>
  );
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

function classificationTags(current?: DatabaseSchemaEntity) {
  return normalizeDatabaseSchemaTagLabels(
    getNonSystemTags(current?.tags).filter((tag) => tag.source !== "Glossary")
  );
}

function glossaryTags(current?: DatabaseSchemaEntity) {
  return normalizeDatabaseSchemaTagLabels(
    (current?.tags ?? []).filter((tag) => tag.source === "Glossary")
  );
}

function tierTagOption(current?: DatabaseSchemaEntity) {
  const normalizedTier = normalizeDatabaseSchemaTagLabel(getTierTag(current?.tags));
  return normalizedTier
    ? {
        label: normalizedTier.displayName || normalizedTier.name || normalizedTier.tagFQN,
        tag: normalizedTier,
        value: normalizedTier.tagFQN,
      }
    : null;
}

function certificationTagOption(current?: DatabaseSchemaEntity) {
  const normalizedCertification = getDatabaseSchemaCertificationTag(current);
  return normalizedCertification
    ? {
        label:
          normalizedCertification.displayName ||
          normalizedCertification.name ||
          normalizedCertification.tagFQN,
        tag: normalizedCertification,
        value: normalizedCertification.tagFQN,
      }
    : null;
}

function normalizeSchemaTagArray(
  tags: Array<Parameters<typeof normalizeTagForSubmit>[0] | undefined>
) {
  return tags
    .filter((tag): tag is Parameters<typeof normalizeTagForSubmit>[0] => Boolean(tag?.tagFQN))
    .map(normalizeSchemaTagForSubmit);
}

function normalizeSchemaTagForSubmit(
  tag: Parameters<typeof normalizeTagForSubmit>[0]
): SettingsTagLabel {
  const normalized = normalizeTagForSubmit(tag);
  return {
    ...normalized,
    style: normalized.style as SettingsTagLabel["style"],
  };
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

function domainOptionFromReferences(references?: DatabaseSchemaEntity["domains"]) {
  return optionsFromReferences(references, "fqn")[0] ?? null;
}
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-3xl flex-col gap-0 p-0 sm:max-w-3xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>统一更新显示信息、所有者、标签、术语、分级、认证和域。</DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="database-schema-edit-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid gap-4 md:grid-cols-2 items-start">
              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>显示名</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="请输入显示名" :disabled="saveLoading || !permissions.EditDisplayName" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <div class="grid gap-2" data-field="domain" :class="highlightField === 'domain' ? 'rounded-md outline-2 outline-primary' : ''">
                <Label>域</Label>
                <DomainPicker
                  clearable
                  placeholder="选择域"
                  v-model="domainDraft"
                  :disabled="saveLoading || !permissions.EditDomain || databaseSchema?.deleted" />
              </div>
            </div>

            <div class="grid gap-4 md:grid-cols-2 items-start">
              <div class="grid gap-2">
                <Label>分级</Label>
                <TierSelectPicker placeholder="选择分级" v-model="tierDraft" :disabled="saveLoading || !permissions.EditTier || databaseSchema?.deleted" />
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
                  :disabled="saveLoading || certificationLoading || !permissions.EditCertification || databaseSchema?.deleted"
                  :loading="certificationLoading"
                  :options="certificationOptions" />
              </div>
            </div>

            <div class="grid gap-2" data-field="tags" :class="highlightField === 'tags' ? 'rounded-md outline-2 outline-primary' : ''">
              <Label>标签</Label>
              <TagPicker placeholder="选择标签" v-model="tagDraft" :disabled="saveLoading || !permissions.EditTags || databaseSchema?.deleted" />
            </div>

            <div class="grid gap-2">
              <Label>术语</Label>
              <GlossaryTermPicker
                placeholder="选择术语"
                v-model="glossaryDraft"
                :disabled="saveLoading || !permissions.EditGlossaryTerms || databaseSchema?.deleted" />
            </div>

            <div class="grid gap-2">
              <Label>所有者</Label>
              <OwnerPeoplePicker
                placeholder="选择所有者"
                v-model="ownerDraft"
                :disabled="saveLoading || !permissions.EditOwners || databaseSchema?.deleted" />
            </div>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-18" placeholder="请输入描述" :disabled="saveLoading || !permissions.EditDescription" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div
              class="rounded-md border border-dashed p-4 text-sm text-muted-foreground"
              v-if="!canEditMetadata && !permissions.EditDisplayName && !permissions.EditDescription">
              当前用户没有可编辑字段权限。
            </div>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="emit('update:open', false)"> 取消 </Button>
          <Button type="submit" :disabled="saveLoading || !databaseSchema?.id">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            保存
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
