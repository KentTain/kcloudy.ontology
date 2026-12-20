<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { CodeMirrorEditor, UniversalSelect } from "@/components";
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
  type CreateMetric,
  type EntityReference,
  type Metric,
  type MetricGranularity,
  type MetricLanguage,
  type MetricType,
  metadataClient,
  type TagLabel,
  type UnitOfMeasurement,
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
import {
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import {
  type MetricOption,
  metricGranularityOptions,
  metricLanguageOptions,
  metricTypeOptions,
  unitOfMeasurementOptions,
} from "./metric-options";
import { codeMirrorLanguage, METRIC_NAME_REGEX, metricDisplayName } from "./metric-utils";

interface MetricFormValues {
  code: string;
  customUnitOfMeasurement: string;
  description: string;
  displayName: string;
  granularity: MetricGranularity | "";
  language: MetricLanguage | "";
  metricType: MetricType | "";
  name: string;
  unitOfMeasurement: UnitOfMeasurement | "";
}

const emit = defineEmits<{
  saved: [metric: Metric];
}>();

const open = ref(false);
const saveLoading = ref(false);
const certificationLoading = ref(false);
const editingRecord = ref<Metric>();
const ownerDraft = ref<EntityReferenceOption[]>([]);
const domainDraft = ref<EntityReferenceOption | null>(null);
const tagDraft = ref<TagLabelOption[]>([]);
const glossaryDraft = ref<TagLabelOption[]>([]);
const tierDraft = ref<TagLabelOption | null>(null);
const certificationDraft = ref<TagLabelOption | null>(null);
const certificationOptions = ref<TagLabelOption[]>([]);

const formSchema = toTypedSchema(
  z
    .object({
      code: z.string().max(20000, "代码不能超过20000个字符").optional(),
      customUnitOfMeasurement: z
        .string()
        .trim()
        .max(128, "自定义计量单位不能超过128个字符")
        .optional(),
      description: z.string().max(4000, "描述不能超过4000个字符").optional(),
      displayName: z.string().trim().max(128, "显示名称不能超过128个字符").optional(),
      granularity: z
        .union([
          z.enum(["SECOND", "MINUTE", "HOUR", "DAY", "WEEK", "MONTH", "QUARTER", "YEAR"]),
          z.literal(""),
        ])
        .optional(),
      language: z
        .union([z.enum(["SQL", "Python", "Java", "JavaScript", "External"]), z.literal("")])
        .optional(),
      metricType: z
        .union([
          z.enum([
            "COUNT",
            "SUM",
            "AVERAGE",
            "MEDIAN",
            "MIN",
            "MAX",
            "MODE",
            "STANDARD_DEVIATION",
            "VARIANCE",
            "RATIO",
            "PERCENTAGE",
            "OTHER",
          ]),
          z.literal(""),
        ])
        .optional(),
      name: z
        .string()
        .trim()
        .min(1, "请输入名称")
        .max(128, "名称不能超过128个字符")
        .regex(METRIC_NAME_REGEX, "名称不能包含连续双冒号 ::"),
      unitOfMeasurement: z
        .union([
          z.enum([
            "COUNT",
            "DOLLARS",
            "EVENTS",
            "REQUESTS",
            "SIZE",
            "TIMESTAMP",
            "TRANSACTIONS",
            "PERCENTAGE",
            "OTHER",
          ]),
          z.literal(""),
        ])
        .optional(),
    })
    .superRefine((values, context) => {
      if (values.unitOfMeasurement === "OTHER" && !values.customUnitOfMeasurement?.trim()) {
        context.addIssue({
          code: "custom",
          message: "请输入自定义计量单位",
          path: ["customUnitOfMeasurement"],
        });
      }
    })
);

const { handleSubmit, resetForm, setFieldValue, values } = useForm<MetricFormValues>({
  initialValues: defaultValues(),
  validationSchema: formSchema,
});

const isEdit = computed(() => Boolean(editingRecord.value));
const title = computed(() => (isEdit.value ? "编辑指标" : "新增指标"));
const editorLanguage = computed(() =>
  codeMirrorLanguage((values.language || "SQL") as MetricLanguage)
);

const onSubmit = handleSubmit(async (formValues) => {
  if (saveLoading.value) {
    return;
  }

  saveLoading.value = true;
  try {
    const payload = normalizeMetricPayload(formValues, {
      forCreate: !editingRecord.value,
    });
    const saved = editingRecord.value
      ? await metadataClient.api.metrics.updateMetric(editingRecord.value, payload)
      : await metadataClient.api.metrics.createMetric(payload as CreateMetric);

    toast.success(isEdit.value ? "指标已更新" : "指标已创建");
    emit("saved", saved);
    closeDialog({ force: true });
  } catch (error) {
    toast.error(
      error instanceof Error ? error.message : isEdit.value ? "更新指标失败" : "创建指标失败"
    );
  } finally {
    saveLoading.value = false;
  }
});

function normalizeMetricPayload(
  values: MetricFormValues,
  options: { forCreate: boolean }
): CreateMetric {
  const code = values.code.trim();
  const language = values.language || undefined;
  const metricExpression =
    code || language
      ? {
          code: code || undefined,
          language,
        }
      : undefined;

  return {
    certification: certificationDraft.value?.tag
      ? {
          appliedDate: Date.now(),
          expiryDate: Date.now() + 90 * 24 * 60 * 60 * 1000,
          tagLabel: normalizeMetricTagForSubmit(certificationDraft.value.tag),
        }
      : undefined,
    customUnitOfMeasurement:
      values.unitOfMeasurement === "OTHER"
        ? normalizeOptionalString(values.customUnitOfMeasurement)
        : undefined,
    description: normalizeOptionalString(values.description),
    displayName: normalizeOptionalString(values.displayName),
    domains: domainDraft.value
      ? options.forCreate
        ? [
            domainDraft.value.reference.fullyQualifiedName ||
              domainDraft.value.reference.name ||
              domainDraft.value.value,
          ]
        : [domainDraft.value.reference]
      : undefined,
    granularity: values.granularity || undefined,
    metricExpression,
    metricType: values.metricType || undefined,
    name: values.name.trim(),
    owners: referencesFromOptions(ownerDraft.value),
    tags: normalizeMetricTagArray([
      ...tagDraft.value.map((option) => option.tag),
      ...glossaryDraft.value.map((option) => option.tag),
      ...(tierDraft.value ? [tierDraft.value.tag] : []),
    ]),
    unitOfMeasurement: values.unitOfMeasurement || undefined,
  };
}

function defaultValues(): MetricFormValues {
  return {
    code: "",
    customUnitOfMeasurement: "",
    description: "",
    displayName: "",
    granularity: "",
    language: "SQL",
    metricType: "",
    name: "",
    unitOfMeasurement: "",
  };
}

function valuesFromMetric(metric: Metric): MetricFormValues {
  return {
    code: metric.metricExpression?.code ?? "",
    customUnitOfMeasurement: metric.customUnitOfMeasurement ?? "",
    description: metric.description ?? "",
    displayName: metric.displayName ?? "",
    granularity: metric.granularity ?? "",
    language: metric.metricExpression?.language ?? "SQL",
    metricType: metric.metricType ?? "",
    name: metric.name,
    unitOfMeasurement: metric.unitOfMeasurement ?? "",
  };
}

function normalizeOptionalString(value?: string) {
  const trimmed = value?.trim();
  return trimmed ? trimmed : undefined;
}

function openCreateDialog() {
  editingRecord.value = undefined;
  resetForm({ values: defaultValues() });
  resetMetadataDrafts();
  open.value = true;
  void loadCertificationOptions();
}

function openEditDialog(metric: Metric) {
  editingRecord.value = metric;
  resetForm({ values: valuesFromMetric(metric) });
  resetMetadataDrafts(metric);
  open.value = true;
  void loadCertificationOptions();
}

function closeDialog(options: { force?: boolean } = {}) {
  handleOpenChange(false, options);
}

function handleOpenChange(value: boolean, options: { force?: boolean } = {}) {
  if (!value && saveLoading.value && !options.force) {
    return;
  }

  open.value = value;
  if (!value) {
    editingRecord.value = undefined;
    resetForm({ values: defaultValues() });
    resetMetadataDrafts();
  }
}

function optionFromValue<T extends string>(value: unknown, options: MetricOption<T>[]) {
  return options.find((option) => option.value === value) ?? null;
}

function singleOptionValue<T extends string>(option: MetricOption<T> | MetricOption<T>[] | null) {
  return Array.isArray(option) ? undefined : option?.value;
}

function resetMetadataDrafts(metric?: Metric) {
  ownerDraft.value = optionsFromReferences(metric?.owners);
  domainDraft.value = domainOptionFromReferences(metric?.domains);
  tagDraft.value = tagOptionsFromLabels(classificationTags(metric));
  glossaryDraft.value = tagOptionsFromLabels(glossaryTags(metric));
  tierDraft.value = tierTagOption(metric);
  certificationDraft.value = certificationTagOption(metric);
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

function classificationTags(metric?: Metric) {
  return normalizeMetricTagLabels(
    (metric?.tags ?? []).filter(
      (tag) =>
        tag.source !== "Glossary" &&
        !tag.tagFQN?.startsWith("Tier.") &&
        !tag.tagFQN?.toLowerCase().startsWith("certification.")
    )
  );
}

function glossaryTags(metric?: Metric) {
  return normalizeMetricTagLabels((metric?.tags ?? []).filter((tag) => tag.source === "Glossary"));
}

function tierTagOption(metric?: Metric) {
  const normalizedTier = normalizeMetricTagLabel(
    (metric?.tags ?? []).find((tag) => tag.tagFQN?.startsWith("Tier."))
  );
  return normalizedTier
    ? {
        label: normalizedTier.displayName || normalizedTier.name || normalizedTier.tagFQN,
        tag: normalizedTier,
        value: normalizedTier.tagFQN,
      }
    : null;
}

function certificationTagOption(metric?: Metric) {
  const normalizedCertification = normalizeMetricTagLabel(metricCertificationTag(metric));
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

function metricCertificationTag(metric?: Metric) {
  const certification = metric?.certification;
  if (certification && typeof certification === "object") {
    if ("tagLabel" in certification) {
      return certification.tagLabel as TagLabel;
    }
    if ("tagFQN" in certification) {
      return certification as TagLabel;
    }
  }
  return (metric?.tags ?? []).find((tag) => {
    const source = tag.source?.toLowerCase();
    const fqn = tag.tagFQN?.toLowerCase() ?? "";
    return source === "certification" || fqn.startsWith("certification.");
  });
}

function normalizeMetricTagLabel(tag?: TagLabel | null): TagLabel | undefined {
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

function normalizeMetricTagLabels(tags?: Array<TagLabel | null | undefined>): TagLabel[] {
  return (tags ?? [])
    .map((tag) => normalizeMetricTagLabel(tag))
    .filter((tag): tag is TagLabel => Boolean(tag));
}

function normalizeMetricTagArray(tags: Array<TagLabel | undefined>) {
  const normalizedTags = tags
    .filter((tag): tag is TagLabel => Boolean(tag?.tagFQN))
    .map(normalizeMetricTagForSubmit);
  return normalizedTags.length ? normalizedTags : undefined;
}

function normalizeMetricTagForSubmit(tag: TagLabel): TagLabel {
  return normalizeTagForSubmit(tag);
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

function domainOptionFromReferences(references?: EntityReference[]) {
  return optionsFromReferences(references, "fqn")[0] ?? null;
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-4xl flex-col gap-0 p-0 sm:max-w-4xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>
          {{ isEdit ? `更新指标「${metricDisplayName(editingRecord)}」的口径、类型和计算表达式。` : "创建用于治理统计口径和计算逻辑的业务指标。" }}
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="metric-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid items-start gap-4 md:grid-cols-2">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>名称</span>
                  </FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 daily_active_users" :disabled="isEdit || saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>显示名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 日活跃用户数" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="granularity" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>粒度</FormLabel>
                  <FormControl>
                    <UniversalSelect
                      clearable
                      placeholder="请选择粒度"
                      :disabled="saveLoading"
                      :model-value="optionFromValue(value, metricGranularityOptions)"
                      :options="metricGranularityOptions"
                      @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="metricType" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>指标类型</FormLabel>
                  <FormControl>
                    <UniversalSelect
                      clearable
                      placeholder="请选择指标类型"
                      :disabled="saveLoading"
                      :model-value="optionFromValue(value, metricTypeOptions)"
                      :options="metricTypeOptions"
                      @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="language" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>语言</FormLabel>
                  <FormControl>
                    <UniversalSelect
                      clearable
                      placeholder="请选择表达式语言"
                      :disabled="saveLoading"
                      :model-value="optionFromValue(value, metricLanguageOptions)"
                      :options="metricLanguageOptions"
                      @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="unitOfMeasurement" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>计量单位</FormLabel>
                  <FormControl>
                    <UniversalSelect
                      clearable
                      placeholder="请选择计量单位"
                      :disabled="saveLoading"
                      :model-value="optionFromValue(value, unitOfMeasurementOptions)"
                      :options="unitOfMeasurementOptions"
                      @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <FormField name="customUnitOfMeasurement" v-if="values.unitOfMeasurement === 'OTHER'" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>自定义计量单位</span>
                </FormLabel>
                <FormControl>
                  <Input v-bind="componentField" placeholder="例如 orders_per_user" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div class="grid gap-4 md:grid-cols-2 items-start">
              <div class="grid gap-2">
                <Label>域</Label>
                <DomainPicker clearable placeholder="选择域" v-model="domainDraft" :disabled="saveLoading || editingRecord?.deleted" />
              </div>

              <div class="grid gap-2">
                <Label>所有者</Label>
                <UserPicker multiple placeholder="选择所有者" v-model="ownerDraft" :disabled="saveLoading || editingRecord?.deleted" />
              </div>
            </div>

            <div class="grid gap-4 md:grid-cols-2 items-start">
              <div class="grid gap-2">
                <Label>分级</Label>
                <TierSelectPicker placeholder="选择分级" v-model="tierDraft" :disabled="saveLoading || editingRecord?.deleted" />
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
                  :disabled="saveLoading || certificationLoading || editingRecord?.deleted"
                  :loading="certificationLoading"
                  :options="certificationOptions" />
              </div>
            </div>

            <div class="grid gap-2">
              <Label>标签</Label>
              <TagPicker placeholder="选择标签" v-model="tagDraft" :disabled="saveLoading || editingRecord?.deleted" />
            </div>

            <div class="grid gap-2">
              <Label>术语</Label>
              <GlossaryTermPicker placeholder="选择术语" v-model="glossaryDraft" :disabled="saveLoading || editingRecord?.deleted" />
            </div>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-18" placeholder="说明指标业务口径、统计范围或使用场景" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="code" :validate-on-blur="false">
              <FormItem>
                <FormLabel>代码</FormLabel>
                <FormControl>
                  <CodeMirrorEditor
                    height="220px"
                    placeholder="输入指标计算表达式，默认使用 SQL"
                    :disabled="saveLoading"
                    :language="editorLanguage"
                    :model-value="values.code"
                    @update:model-value="(value) => setFieldValue('code', value)" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saveLoading" @click="closeDialog">取消</Button>
          <Button type="submit" :disabled="saveLoading">
            <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
            {{ isEdit ? "保存" : "创建" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
