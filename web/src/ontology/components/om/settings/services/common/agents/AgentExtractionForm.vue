<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { useForm } from "vee-validate";
import { watch } from "vue";
import * as z from "zod";

import { Select } from "@/components";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import CustomTagInput from "@/ontology/components/om/common/custom-tag-input/CustomTagInput.vue";

type FieldKind = "boolean" | "json" | "list" | "number" | "select" | "text" | "textarea";
type FilterSide = "excludes" | "includes";

interface SelectOption {
  label: string;
  value: string;
}

interface WorkflowField {
  description?: string;
  key: string;
  kind: FieldKind;
  label: string;
  max?: number;
  min?: number;
  options?: SelectOption[];
  placeholder?: string;
  required?: boolean;
}

interface WorkflowFieldGroup {
  fields: WorkflowField[];
  title: string;
}

interface FilterField {
  key: string;
  label: string;
}

interface ExtractionValues {
  botPat: string;
  displayName: string;
  enableDebugLog: boolean;
  name: string;
}

type TagInputValue = string[] | string;

const props = withDefaults(
  defineProps<{
    botPatConfigured?: boolean;
    dbtConfigType: string;
    dbtConfigTypeOptions: SelectOption[];
    filterFields: FilterField[];
    getBooleanField: (key: string) => boolean;
    getFilterText: (key: string, side: FilterSide) => string;
    getJsonDraft: (key: string) => string;
    getListField: (key: string) => string;
    getNumberField: (key: string) => number | string;
    getTextField: (key: string) => string;
    isEdit: boolean;
    jsonErrors: Record<string, string>;
    modelValue: ExtractionValues;
    saving: boolean;
    setBooleanField: (key: string, value: boolean) => void;
    setFilterText: (key: string, side: FilterSide, value: TagInputValue) => void;
    setJsonDraft: (key: string, value: string | number) => void;
    setListField: (key: string, value: TagInputValue) => void;
    setNumberField: (key: string, value: string | number) => void;
    setTextField: (key: string, value: string) => void;
    workflowError: string;
    workflowFieldGroups: WorkflowFieldGroup[];
  }>(),
  {
    botPatConfigured: false,
  }
);

const emit = defineEmits<{
  dbtConfigTypeChange: [value: string | number | null];
  "update:modelValue": [value: ExtractionValues];
}>();

const formSchema = toTypedSchema(
  z.object({
    botPat: z.string(),
    displayName: z.string().trim().min(1, "显示名称为必填项"),
    enableDebugLog: z.boolean(),
    name: z.string().trim().min(1, "名称为必填项"),
  })
);

const { resetForm, validate, values } = useForm<ExtractionValues>({
  initialValues: props.modelValue,
  validationSchema: formSchema,
});

watch(
  () => props.modelValue,
  (value) => resetForm({ values: value }),
  { deep: true }
);

watch(
  values,
  (value) => {
    emit("update:modelValue", {
      botPat: value.botPat ?? "",
      displayName: value.displayName ?? "",
      enableDebugLog: value.enableDebugLog === true,
      name: value.name ?? "",
    });
  },
  { deep: true }
);

async function validateForm() {
  const result = await validate();
  return result.valid;
}

function splitTags(value: string) {
  return value
    .split(/\n/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function normalizeTagValue(value: TagInputValue) {
  return Array.isArray(value) ? value : splitTags(value);
}

function getListArray(key: string) {
  return splitTags(props.getListField(key));
}

function setListArray(key: string, value: TagInputValue) {
  props.setListField(key, normalizeTagValue(value));
}

function getFilterArray(key: string, side: FilterSide) {
  return splitTags(props.getFilterText(key, side));
}

function setFilterArray(key: string, side: FilterSide, value: TagInputValue) {
  props.setFilterText(key, side, normalizeTagValue(value));
}

defineExpose({
  validateForm,
});

void [
  Select,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
  CustomTagInput,
  Input,
  Label,
  Switch,
  Textarea,
  values,
  validateForm,
  getListArray,
  setListArray,
  getFilterArray,
  setFilterArray,
];
</script>

<template>
  <div class="grid gap-4">
    <section class="grid gap-4">
      <div class="grid gap-4 md:grid-cols-2">
        <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span><span>名称</span></FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="pipeline 名称" :disabled="isEdit || saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span><span>显示名称</span></FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="用于列表展示" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>
      </div>

      <FormField name="botPat" v-slot="{ componentField }" :validate-on-blur="false">
        <FormItem>
          <FormLabel><span class="text-sm font-normal">执行凭证 PAT</span></FormLabel>
          <FormControl>
            <Input
              type="password"
              v-bind="componentField"
              :placeholder="botPatConfigured ? '已配置执行凭证，留空保持不变' : '粘贴服务账号 PAT（可选）'"
              :disabled="saving"
              autocomplete="new-password" />
          </FormControl>
          <p class="text-xs text-muted-foreground">
            代理执行时访问平台 API 所需的服务账号凭证，在
            <RouterLink class="text-primary underline-offset-2 hover:underline" to="/iam/bots">系统管理 · 服务账号</RouterLink>
            签发（明文仅签发时返回一次）。
          </p>
          <FormMessage />
        </FormItem>
      </FormField>

      <FormField name="enableDebugLog" v-slot="{ value, handleChange }" :validate-on-blur="false">
        <FormItem>
          <FormLabel>Debug 日志</FormLabel>
          <FormControl>
            <div class="flex h-9 items-center gap-2">
              <Switch :disabled="saving" :model-value="value === true" @update:model-value="(checked) => handleChange(checked === true)" />
              <span class="text-sm text-muted-foreground">启用 Debug 日志</span>
            </div>
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>

      <p class="text-sm text-destructive" v-if="workflowError">{{ workflowError }}</p>
    </section>

    <section class="grid gap-3" v-if="filterFields.length">
      <div class="grid gap-4 md:grid-cols-1">
        <div class="grid gap-3 rounded-md border p-4" v-for="filter in filterFields" :key="filter.key">
          <h4 class="text-sm font-medium">{{ filter.label }}</h4>
          <FormField v-slot="{}" :name="`filter.${filter.key}.includes`" :validate-on-blur="false">
            <FormItem>
              <FormLabel class="text-sm font-normal">包含正则</FormLabel>
              <FormControl>
                <CustomTagInput
                  clearable
                  placeholder="输入包含规则后按回车"
                  value-format="array"
                  :allow-duplicate="false"
                  :disabled="saving"
                  :model-value="getFilterArray(filter.key, 'includes')"
                  @update:model-value="(value) => setFilterArray(filter.key, 'includes', value)" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField v-slot="{}" :name="`filter.${filter.key}.excludes`" :validate-on-blur="false">
            <FormItem>
              <FormLabel class="text-sm font-normal">排除正则</FormLabel>
              <FormControl>
                <CustomTagInput
                  clearable
                  placeholder="输入排除规则后按回车"
                  value-format="array"
                  :allow-duplicate="false"
                  :disabled="saving"
                  :model-value="getFilterArray(filter.key, 'excludes')"
                  @update:model-value="(value) => setFilterArray(filter.key, 'excludes', value)" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
        </div>
      </div>
    </section>

    <section class="grid gap-3" v-for="group in workflowFieldGroups" :key="group.title">
      <h3 class="text-sm font-medium">{{ group.title }}</h3>
      <div class="grid gap-4 md:grid-cols-2">
        <FormField v-for="field in group.fields" :key="field.key" v-slot="{}" :name="`workflow.${field.key}`" :validate-on-blur="false">
          <FormItem
            :class="cn(
            ['json', 'list', 'textarea'].includes(field.kind) ? 'md:col-span-2' : '',
            field.kind === 'boolean' ? 'flex! gap-3 items-center' : '',
          )">
            <FormLabel>
              <span class="text-destructive" v-if="field.required">*</span>
              <span class="text-sm font-normal">{{ field.label }}</span>
            </FormLabel>
            <FormControl>
              <div class="flex h-9 items-center gap-2" v-if="field.kind === 'boolean'">
                <Switch
                  :disabled="saving"
                  :model-value="getBooleanField(field.key)"
                  @update:model-value="(checked) => setBooleanField(field.key, checked === true)" />
              </div>

              <Input
                class="w-full"
                type="number"
                v-else-if="field.kind === 'number'"
                :disabled="saving"
                :max="field.max"
                :min="field.min"
                :model-value="getNumberField(field.key)"
                @update:model-value="(value) => setNumberField(field.key, value)" />

              <Select
                trigger-class="h-9 w-full"
                v-else-if="field.kind === 'select'"
                :disabled="saving"
                :model-value="getTextField(field.key)"
                :options="field.options ?? []"
                :searchable="false"
                @update:model-value="(value) => setTextField(field.key, String(value))" />

              <Textarea
                class="min-h-18"
                v-else-if="field.kind === 'textarea'"
                :disabled="saving"
                :model-value="getTextField(field.key)"
                :placeholder="field.placeholder"
                @update:model-value="(value) => setTextField(field.key, String(value))" />

              <CustomTagInput
                clearable
                value-format="array"
                v-else-if="field.kind === 'list'"
                :allow-duplicate="false"
                :disabled="saving"
                :model-value="getListArray(field.key)"
                :placeholder="field.placeholder || '输入后按回车'"
                @update:model-value="(value) => setListArray(field.key, value)" />

              <div class="grid gap-2" v-else-if="field.kind === 'json'">
                <div class="grid gap-3" v-if="field.key === 'dbtConfigSource'">
                  <Select
                    trigger-class="h-9 w-full"
                    :disabled="saving"
                    :model-value="dbtConfigType"
                    :options="dbtConfigTypeOptions"
                    :searchable="false"
                    @update:model-value="(value) => emit('dbtConfigTypeChange', value)" />
                  <p class="text-xs text-muted-foreground">local/http/cloud 可直接填路径或账号信息；s3/gcs/azure 的安全配置按 JSON schema 写入。</p>
                </div>
                <Textarea
                  class="min-h-36 font-mono text-xs"
                  placeholder="{ }"
                  :disabled="saving"
                  :model-value="getJsonDraft(field.key)"
                  @update:model-value="(value) => setJsonDraft(field.key, value)" />
                <p class="text-xs text-destructive" v-if="jsonErrors[field.key]">{{ jsonErrors[field.key] }}</p>
              </div>

              <Input
                v-else
                :disabled="saving"
                :model-value="getTextField(field.key)"
                :placeholder="field.placeholder"
                @update:model-value="(value) => setTextField(field.key, String(value))" />
            </FormControl>
            <p class="text-xs text-muted-foreground" v-if="field.description">{{ field.description }}</p>
            <FormMessage />
          </FormItem>
        </FormField>
      </div>
    </section>
  </div>
</template>
