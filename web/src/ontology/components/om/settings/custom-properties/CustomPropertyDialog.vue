<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-[620px] flex-col gap-0 p-0 sm:max-w-[620px]">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ dialogTitle }}</DialogTitle>
        <DialogDescription>
          {{ isEdit ? "更新自定义属性的展示信息和源项目允许编辑的配置。" : "创建当前实体类型可用的自定义属性定义。" }}
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="custom-property-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive" v-if="propertyTypeLoadError && !isEdit">
              属性类型加载失败，无法创建新属性。
            </div>

            <FormField name="name" v-slot="{ componentField }" :rules="validateName" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>名称</span>
                </FormLabel>
                <FormControl>
                  <Input v-bind="componentField" placeholder="例如 businessOwner" :disabled="isEdit || saving" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="displayName" v-slot="{ componentField }" :rules="validateDisplayName" :validate-on-blur="false">
              <FormItem>
                <FormLabel>显示名称</FormLabel>
                <FormControl>
                  <Input v-bind="componentField" placeholder="用于界面展示的可读名称" :disabled="saving" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField
              name="propertyType"
              v-if="!isEdit"
              v-slot="{ value, handleChange }"
              :rules="validatePropertyType"
              :validate-on-blur="false"
              :validate-on-model-update="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>类型</span>
                </FormLabel>
                <FormControl>
                  <UniversalSelect
                    clearable
                    placeholder="请选择属性类型"
                    :disabled="saving || propertyTypeLoading || propertyTypeLoadError"
                    :loading="propertyTypeLoading"
                    :model-value="optionFromValue(value, propertyTypeOptions)"
                    :options="propertyTypeOptions"
                    @update:model-value="(option) => handlePropertyTypeChange(option, handleChange)" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div class="grid gap-5" v-else>
              <div class="grid gap-2">
                <span class="text-sm font-medium">类型</span>
                <div class="flex h-9 items-center rounded-md border bg-muted/40 px-3 text-sm">
                  {{ propertyTypeLabel }}
                </div>
              </div>
              <div class="grid gap-2" v-if="typeDetail.name === 'tableColumn'">
                <span class="text-sm font-medium">应用于</span>
                <div class="flex h-9 items-center">
                  <Badge class="rounded-md" variant="outline">表格列</Badge>
                </div>
              </div>
            </div>

            <div class="grid gap-2" v-if="!isEdit && typeDetail.name === 'tableColumn'">
              <span class="text-sm font-medium">应用于</span>
              <div class="flex h-9 items-center">
                <Badge class="rounded-md" variant="outline">表格列</Badge>
              </div>
            </div>

            <FormField name="enumConfig" v-if="showEnumConfig" v-slot="{ value, handleChange }" :rules="validateEnumConfig" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>枚举值</span>
                </FormLabel>
                <FormControl>
                  <TagInput placeholder="输入后按 Enter 添加" :disabled="saving" :model-value="arrayValue(value)" @update:model-value="handleChange" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="multiSelect" v-if="showEnumConfig" v-slot="{ value, handleChange }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>多选</FormLabel>
                <div class="flex h-9 items-center gap-2">
                  <Switch :model-value="value === true" :disabled="saving" @update:model-value="(checked: boolean) => handleChange(checked)" />
                  <span class="text-sm text-muted-foreground">允许为一个资产选择多个枚举值</span>
                </div>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="formatConfig" v-if="showFormatConfig" v-slot="{ value, handleChange }" :rules="validateFormatConfig" :validate-on-blur="false">
              <FormItem>
                <FormLabel>格式</FormLabel>
                <FormControl>
                  <UniversalSelect
                    clearable
                    placeholder="请选择格式，留空使用默认格式"
                    :disabled="saving"
                    :model-value="optionFromValue(value, formatOptions)"
                    :options="formatOptions"
                    @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField
              name="entityReferenceConfig"
              v-if="showEntityReferenceConfig"
              v-slot="{ value, handleChange }"
              :rules="validateEntityReferenceConfig"
              :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>实体引用类型</span>
                </FormLabel>
                <FormControl>
                  <UniversalSelect
                    multiple
                    placeholder="请选择实体引用类型"
                    :disabled="saving"
                    :model-value="optionsFromValues(value, entityReferenceOptions)"
                    :options="entityReferenceOptions"
                    @update:model-value="(options) => handleEntityReferenceChange(options, handleChange)" />
                </FormControl>
                <p class="pl-1 text-xs text-muted-foreground" v-if="isEdit">无法更新已有值，只能添加新值。</p>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="columns" v-if="showTableConfig" v-slot="{ value, handleChange }" :rules="validateColumns" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>列</span>
                </FormLabel>
                <FormControl>
                  <TagInput
                    placeholder="输入列名后按 Enter 添加，最多 3 个"
                    :disabled="saving"
                    :max-count="3"
                    :model-value="arrayValue(value)"
                    @update:model-value="handleChange" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="description" v-slot="{ componentField }" :rules="validateDescription" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>描述</span>
                </FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-16" placeholder="说明该属性的用途、取值规则和适用场景" :disabled="saving" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="saving" @click="closeDialog">取消</Button>
          <Button type="submit" :disabled="saving || (!isEdit && propertyTypeLoadError)">
            <Loader2Icon class="size-4 animate-spin" v-if="saving" />
            {{ isEdit ? "保存" : "创建" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { Loader2Icon, XIcon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { computed, defineComponent, h, type PropType, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { Badge } from "@/components/ui/badge";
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
import {
  type CustomProperty,
  type CustomPropertyPayload,
  type MetadataType,
  metadataClient,
} from "@/ontology/api/om";
import {
  type CustomPropertySelectOption,
  entityReferenceOptions,
  PROPERTY_TYPES_WITH_ENTITY_REFERENCE,
  PROPERTY_TYPES_WITH_FORMAT,
  SUPPORTED_FORMAT_MAP,
  TABLE_TYPE_CUSTOM_PROPERTY,
} from "./custom-property-options";
import {
  buildCustomPropertyPayload,
  buildEditedCustomProperty,
  CUSTOM_PROPERTY_NAME_REGEX,
  type CustomPropertyFormSubmitValues,
  mergeExistingEntityReferenceConfig,
  propertyTypeDisplayName,
  uniqueTrimmed,
} from "./custom-property-utils";

type DialogMode = "add" | "edit";

interface PropertyTypeOption extends CustomPropertySelectOption {
  key: string;
}

interface FormValues {
  columns: string[];
  description: string;
  displayName: string;
  entityReferenceConfig: string[];
  enumConfig: string[];
  formatConfig: string;
  multiSelect: boolean;
  name: string;
  propertyType: string;
}

const props = defineProps<{
  customProperty?: CustomProperty;
  mode: DialogMode;
  open: boolean;
  saving?: boolean;
  typeDetail: MetadataType;
}>();

const emit = defineEmits<{
  submit: [property: CustomProperty | CustomPropertyPayload];
  "update:open": [open: boolean];
}>();

const propertyTypes = ref<MetadataType[]>([]);
const propertyTypeLoading = ref(false);
const propertyTypeLoadError = ref(false);

const isEdit = computed(() => props.mode === "edit");
const dialogTitle = computed(() =>
  isEdit.value ? `编辑属性 ${props.customProperty?.name ?? ""}`.trim() : "添加属性"
);
const propertyTypeOptions = computed<PropertyTypeOption[]>(() =>
  propertyTypes.value
    .filter((type) => Boolean(type.id))
    .map((type) => ({
      key: type.name,
      label: propertyTypeDisplayName(type.displayName || type.name),
      value: type.id as string,
    }))
);
const selectedPropertyTypeOption = computed(() =>
  propertyTypeOptions.value.find((option) => option.value === values.propertyType)
);
const propertyTypeKey = computed(() =>
  isEdit.value ? props.customProperty?.propertyType.name : selectedPropertyTypeOption.value?.key
);
const propertyTypeLabel = computed(() =>
  propertyTypeDisplayName(
    props.customProperty?.propertyType.displayName || props.customProperty?.propertyType.name
  )
);
const hasExistingEditableConfig = computed(
  () => !isEdit.value || props.customProperty?.customPropertyConfig !== undefined
);
const showEnumConfig = computed(
  () => propertyTypeKey.value === "enum" && hasExistingEditableConfig.value
);
const showFormatConfig = computed(
  () =>
    !isEdit.value &&
    Boolean(propertyTypeKey.value && PROPERTY_TYPES_WITH_FORMAT.includes(propertyTypeKey.value))
);
const showEntityReferenceConfig = computed(() =>
  Boolean(
    hasExistingEditableConfig.value &&
      propertyTypeKey.value &&
      PROPERTY_TYPES_WITH_ENTITY_REFERENCE.includes(propertyTypeKey.value)
  )
);
const showTableConfig = computed(
  () => !isEdit.value && propertyTypeKey.value === TABLE_TYPE_CUSTOM_PROPERTY
);
const formatOptions = computed<CustomPropertySelectOption[]>(() =>
  (SUPPORTED_FORMAT_MAP[propertyTypeKey.value ?? ""] ?? []).map((value) => ({
    label: value,
    value,
  }))
);
const existingEntityReferenceConfig = computed(
  () => props.customProperty?.customPropertyConfig?.config
);

const { handleSubmit, resetForm, setFieldValue, values } = useForm<FormValues>({
  initialValues: defaultFormValues(),
});

const onSubmit = handleSubmit((formValues) => {
  const normalized: CustomPropertyFormSubmitValues = {
    ...formValues,
    columns: uniqueTrimmed(formValues.columns),
    displayName: formValues.displayName.trim(),
    entityReferenceConfig: uniqueTrimmed(formValues.entityReferenceConfig),
    enumConfig: uniqueTrimmed(formValues.enumConfig),
    name: formValues.name.trim(),
    propertyTypeName: propertyTypeKey.value,
  };

  const property = isEdit.value
    ? buildEditedCustomProperty(props.customProperty as CustomProperty, normalized)
    : buildCustomPropertyPayload(normalized);

  emit("submit", property);
});

watch(
  () => props.open,
  (open) => {
    if (!open) {
      return;
    }

    resetForm({ values: formValuesFromProps() });
    if (!isEdit.value) {
      void fetchPropertyTypes();
    }
  }
);

watch(propertyTypeKey, () => {
  if (!props.open || isEdit.value) {
    return;
  }

  setFieldValue("enumConfig", []);
  setFieldValue("multiSelect", false);
  setFieldValue("formatConfig", "");
  setFieldValue("entityReferenceConfig", []);
  setFieldValue("columns", []);
});

async function fetchPropertyTypes() {
  propertyTypeLoading.value = true;
  propertyTypeLoadError.value = false;
  try {
    const response = await metadataClient.api.settingsCustomProperties.getTypeListByCategory(
      "field",
      50
    );
    propertyTypes.value = response.data ?? [];
  } catch (error) {
    propertyTypeLoadError.value = true;
    toast.error(error instanceof Error ? error.message : "属性类型加载失败");
  } finally {
    propertyTypeLoading.value = false;
  }
}

function formValuesFromProps(): FormValues {
  if (!isEdit.value || !props.customProperty) {
    return defaultFormValues();
  }

  const config = props.customProperty.customPropertyConfig?.config;
  const enumConfig =
    config && typeof config === "object" && !Array.isArray(config) ? (config.values ?? []) : [];

  return {
    columns: [],
    description: props.customProperty.description ?? "",
    displayName: props.customProperty.displayName ?? "",
    entityReferenceConfig: Array.isArray(config) ? config : [],
    enumConfig,
    formatConfig: "",
    multiSelect:
      config && typeof config === "object" && !Array.isArray(config)
        ? Boolean(config.multiSelect)
        : false,
    name: props.customProperty.name,
    propertyType: props.customProperty.propertyType.id,
  };
}

function defaultFormValues(): FormValues {
  return {
    columns: [],
    description: "",
    displayName: "",
    entityReferenceConfig: [],
    enumConfig: [],
    formatConfig: "",
    multiSelect: false,
    name: "",
    propertyType: "",
  };
}

function handleOpenChange(nextOpen: boolean) {
  if (!nextOpen && props.saving) {
    return;
  }
  emit("update:open", nextOpen);
}

function closeDialog() {
  handleOpenChange(false);
}

function handlePropertyTypeChange(
  option: CustomPropertySelectOption | CustomPropertySelectOption[] | null,
  handleChange: (value: string, shouldValidate?: boolean) => void
) {
  handleChange(singleOptionValue(option) ?? "", false);
}

function handleEntityReferenceChange(
  options: CustomPropertySelectOption | CustomPropertySelectOption[] | null,
  handleChange: (value: string[]) => void
) {
  const nextValues = multipleOptionValues(options);
  handleChange(
    isEdit.value
      ? mergeExistingEntityReferenceConfig(nextValues, existingEntityReferenceConfig.value)
      : nextValues
  );
}

function validateName(value: unknown) {
  const text = String(value ?? "").trim();
  if (!text) {
    return "请输入名称";
  }
  if (text.length > 256) {
    return "名称不能超过 256 个字符";
  }
  if (!CUSTOM_PROPERTY_NAME_REGEX.test(text)) {
    return "名称必须以字母或数字开头，且不能包含 /、~、双引号等特殊字符";
  }
  return true;
}

function validateDisplayName(value: unknown) {
  const text = String(value ?? "").trim();
  return text.length <= 256 || "显示名称不能超过 256 个字符";
}

function validatePropertyType(value: unknown) {
  return Boolean(String(value ?? "").trim()) || "请选择属性类型";
}

function validateDescription(value: unknown) {
  return Boolean(String(value ?? "").trim()) || "请输入描述";
}

function validateEnumConfig(value: unknown) {
  return arrayValue(value).length > 0 || "请至少输入一个枚举值";
}

function validateEntityReferenceConfig(value: unknown) {
  return arrayValue(value).length > 0 || "请至少选择一个实体引用类型";
}

function validateColumns(value: unknown) {
  const columns = arrayValue(value);
  if (columns.length === 0) {
    return "请至少输入一个列名";
  }
  if (columns.length > 3) {
    return "列最多允许 3 个";
  }
  return true;
}

function validateFormatConfig(value: unknown) {
  const text = String(value ?? "").trim();
  if (!text) {
    return true;
  }
  return formatOptions.value.some((option) => option.value === text) ? true : "请选择支持的格式";
}

function optionFromValue<T extends string>(
  value: unknown,
  options: CustomPropertySelectOption<T>[]
) {
  return options.find((option) => option.value === value) ?? null;
}

function optionsFromValues<T extends string>(
  value: unknown,
  options: CustomPropertySelectOption<T>[]
) {
  const values = arrayValue(value);
  return options.filter((option) => values.includes(option.value));
}

function singleOptionValue<T extends string>(
  option: CustomPropertySelectOption<T> | CustomPropertySelectOption<T>[] | null
) {
  return Array.isArray(option) ? undefined : option?.value;
}

function multipleOptionValues<T extends string>(
  options: CustomPropertySelectOption<T> | CustomPropertySelectOption<T>[] | null
) {
  return Array.isArray(options) ? options.map((option) => option.value) : [];
}

function arrayValue(value: unknown) {
  return Array.isArray(value) ? uniqueTrimmed(value.map((item) => String(item))) : [];
}

const TagInput = defineComponent({
  emits: ["update:modelValue"],
  name: "CustomPropertyTagInput",
  props: {
    disabled: Boolean,
    maxCount: {
      default: undefined,
      type: Number,
    },
    modelValue: {
      default: () => [],
      type: Array as PropType<string[]>,
    },
    placeholder: {
      default: "输入后按 Enter 添加",
      type: String,
    },
  },
  setup(tagProps, { emit }) {
    const draft = ref("");

    function update(nextValues: string[]) {
      emit("update:modelValue", uniqueTrimmed(nextValues));
    }

    function addDraft() {
      const nextValue = draft.value.trim();
      if (!nextValue) {
        return;
      }
      if (
        tagProps.maxCount &&
        tagProps.modelValue.length >= tagProps.maxCount &&
        !tagProps.modelValue.includes(nextValue)
      ) {
        return;
      }
      update([...tagProps.modelValue, nextValue]);
      draft.value = "";
    }

    function removeValue(value: string) {
      update(tagProps.modelValue.filter((item) => item !== value));
    }

    function handleKeydown(event: KeyboardEvent) {
      if (event.key !== "Enter" && event.key !== ",") {
        return;
      }

      event.preventDefault();
      addDraft();
    }

    return () =>
      h(
        "div",
        {
          class: "flex min-h-9 w-full flex-wrap items-center gap-1 rounded-md border px-2 py-1.5",
        },
        [
          ...tagProps.modelValue.map((value) =>
            h(
              Badge,
              {
                class: "rounded-md pr-1",
                key: value,
                variant: "secondary",
              },
              () => [
                value,
                !tagProps.disabled
                  ? h(
                      "button",
                      {
                        "aria-label": `移除 ${value}`,
                        class: "ml-1 rounded-sm text-muted-foreground hover:text-destructive",
                        onClick: () => removeValue(value),
                        type: "button",
                      },
                      () => h(XIcon, { class: "size-3" })
                    )
                  : undefined,
              ]
            )
          ),
          h("input", {
            class:
              "min-w-32 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-50",
            disabled:
              tagProps.disabled ||
              (Boolean(tagProps.maxCount) &&
                tagProps.modelValue.length >= Number(tagProps.maxCount)),
            onBlur: addDraft,
            onInput: (event: Event) => {
              draft.value = (event.target as HTMLInputElement).value;
            },
            onKeydown: handleKeydown,
            placeholder: tagProps.modelValue.length === 0 ? tagProps.placeholder : "",
            value: draft.value,
          }),
        ]
      );
  },
});
</script>
