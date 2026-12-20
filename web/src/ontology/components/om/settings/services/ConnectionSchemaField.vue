<template>
  <div class="grid gap-3 rounded-md border p-3" v-if="field.oneOfOptions?.length">
    <FieldHeader :field="field" />
    <Select
      :aria-describedby="fieldError ? fieldErrorMessageId : undefined"
      :aria-invalid="hasFieldError"
      :model-value="selectedOneOfValue"
      :options="field.oneOfOptions"
      :placeholder="`请选择${field.label}`"
      :searchable="false"
      :trigger-class="selectTriggerClass"
      @update:model-value="handleOneOfChange" />
    <ConnectionSchemaField
      v-for="childField in oneOfChildFields"
      :key="childField.path.join('.')"
      :data="data"
      :errors="errors"
      :field="childField"
      @update:data="emitData" />
    <p class="text-sm text-destructive" v-if="fieldError" :id="fieldErrorMessageId">{{ fieldError }}</p>
  </div>

  <div class="grid gap-3 rounded-md" v-else-if="field.type === 'object'" :aria-invalid="hasFieldError">
    <FieldHeader :field="field" />
    <template v-if="objectChildFields.length">
      <ConnectionSchemaField
        v-for="childField in objectChildFields"
        :key="childField.path.join('.')"
        :data="data"
        :errors="errors"
        :field="childField"
        @update:data="emitData" />
    </template>
    <div class="grid gap-2" v-else-if="hasAdditionalProperties">
      <div
        class="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_2.25rem] items-center gap-2"
        v-for="([ entryKey, entryValue ], index) in objectEntries"
        :key="`${field.path.join('.')}.${entryKey}.${index}`">
        <Input placeholder="Key" :model-value="entryKey" @update:model-value="(value) => handleObjectEntryKeyChange(index, String(value ?? ''))" />
        <Input placeholder="Value" :model-value="entryValue" @update:model-value="(value) => handleObjectEntryValueChange(entryKey, String(value ?? ''))" />
        <Button class="size-9" size="icon" type="button" variant="ghost" @click="removeObjectEntry(entryKey)">
          <Trash2Icon class="size-4" />
        </Button>
      </div>
      <Button class="w-fit" type="button" variant="outline" @click="addObjectEntry">
        <PlusIcon class="size-4" />
        添加参数
      </Button>
    </div>
    <Textarea
      placeholder="JSON object"
      v-else
      :aria-describedby="fieldError ? fieldErrorMessageId : undefined"
      :aria-invalid="hasFieldError"
      :class="['min-h-24 font-mono text-xs', controlErrorClass]"
      :model-value="jsonTextValue"
      @update:model-value="handleJsonTextChange" />
    <p class="text-sm text-destructive" v-if="fieldError" :id="fieldErrorMessageId">{{ fieldError }}</p>
  </div>

  <div class="grid gap-2" v-else>
    <FieldHeader :field="field" />
    <Select
      v-if="field.type === 'enum'"
      :aria-describedby="fieldError ? fieldErrorMessageId : undefined"
      :aria-invalid="hasFieldError"
      :model-value="primitiveValue === undefined ? null : String(primitiveValue)"
      :options="field.enumOptions ?? []"
      :placeholder="`请选择${field.label}`"
      :searchable="false"
      :trigger-class="selectTriggerClass"
      @update:model-value="handlePrimitiveChange" />
    <div class="flex h-9 items-center gap-2" v-else-if="field.type === 'boolean'">
      <Checkbox
        :aria-describedby="fieldError ? fieldErrorMessageId : undefined"
        :aria-invalid="hasFieldError"
        :model-value="primitiveValue === true"
        @update:model-value="handleBooleanChange" />
      <span class="text-sm text-muted-foreground">启用</span>
    </div>
    <Textarea
      placeholder="每行或逗号分隔一个值"
      v-else-if="field.type === 'array'"
      :aria-describedby="fieldError ? fieldErrorMessageId : undefined"
      :aria-invalid="hasFieldError"
      :class="['min-h-20 font-mono text-xs', controlErrorClass]"
      :model-value="arrayTextValue"
      @update:model-value="handleArrayTextChange" />
    <Input
      v-else
      :aria-describedby="fieldError ? fieldErrorMessageId : undefined"
      :aria-invalid="hasFieldError"
      :class="controlErrorClass"
      :model-value="primitiveValue === undefined ? '' : String(primitiveValue)"
      :placeholder="field.label"
      :type="field.type === 'password' ? 'password' : field.type === 'number' ? 'number' : 'text'"
      @update:model-value="handlePrimitiveChange" />
    <p class="text-sm text-destructive" v-if="fieldError" :id="fieldErrorMessageId">{{ fieldError }}</p>
  </div>
</template>

<script lang="ts" setup>
import { CircleHelpIcon, PlusIcon, Trash2Icon } from "lucide-vue-next";
import { computed, defineComponent, h, ref } from "vue";
import { Select, SmartTooltip } from "@/components";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  type ConnectionSchemaField,
  getSchemaDefaultData,
  getValueByPath,
  normalizeArrayInput,
  parseArrayValue,
  parseObjectEntryValue,
  schemaToFields,
  selectedOneOfSchema,
  setValueByPath,
  stringifyObjectEntryValue,
  supportsAdditionalProperties,
} from "./connection-schema-utils";

const props = defineProps<{
  data: Record<string, unknown>;
  errors: Record<string, string>;
  field: ConnectionSchemaField;
}>();

const emit = defineEmits<{
  "update:data": [value: Record<string, unknown>];
}>();

const selectedOneOfValueOverride = ref<string | null>(null);

const FieldHeader = defineComponent({
  name: "ConnectionSchemaFieldHeader",
  props: {
    field: {
      required: true,
      type: Object as () => ConnectionSchemaField,
    },
  },
  setup(headerProps) {
    return () =>
      h("div", { class: "grid gap-1" }, [
        h(Label, { class: "inline-flex items-center gap-1 text-sm font-normal" }, () => [
          headerProps.field.required ? h("span", { class: "text-destructive" }, "*") : null,
          h("span", headerProps.field.label),
          headerProps.field.description
            ? h(
                SmartTooltip,
                {
                  class:
                    "inline-flex size-4 cursor-help items-center justify-center rounded-full text-muted-foreground",
                  content: headerProps.field.description,
                  contentSide: "top",
                },
                () => h(CircleHelpIcon, { class: "size-3.5" })
              )
            : null,
        ]),
      ]);
  },
});

const fieldPathKey = computed(() => props.field.path.join("."));
const fieldInputId = computed(() => `connection-schema-field-${props.field.path.join("-")}`);
const fieldErrorMessageId = computed(() => `${fieldInputId.value}-message`);
const fieldError = computed(() => props.errors[fieldPathKey.value]);
const hasFieldError = computed(() => Boolean(fieldError.value));
const controlErrorClass = computed(() =>
  hasFieldError.value
    ? "border-destructive focus-visible:border-destructive focus-visible:ring-destructive/20"
    : ""
);
const selectTriggerClass = computed(() =>
  ["h-9 w-full", controlErrorClass.value].filter(Boolean).join(" ")
);
const primitiveValue = computed(() => getValueByPath(props.data, props.field.path));
const objectChildFields = computed(() => schemaToFields(props.field.schema, props.field.path));
const hasAdditionalProperties = computed(() => supportsAdditionalProperties(props.field.schema));
const objectEntries = computed(() =>
  Object.entries(
    primitiveValue.value &&
      typeof primitiveValue.value === "object" &&
      !Array.isArray(primitiveValue.value)
      ? (primitiveValue.value as Record<string, unknown>)
      : {}
  ).map(([key, value]) => [key, stringifyObjectEntryValue(value)] as const)
);
const selectedOneOfOption = computed(() => {
  if (selectedOneOfValueOverride.value) {
    const match = props.field.oneOfOptions?.find(
      (option) => option.value === selectedOneOfValueOverride.value
    );
    if (match) {
      return match;
    }
  }

  const value = primitiveValue.value;
  if (value && typeof value === "object") {
    const schema = selectedOneOfSchema(props.field.schema, value);
    const match = props.field.oneOfOptions?.find((option) => option.schema === schema);
    if (match) {
      return match;
    }
  }
  return props.field.oneOfOptions?.[0];
});
const selectedOneOfValue = computed(() => selectedOneOfOption.value?.value ?? null);
const oneOfChildFields = computed(() =>
  selectedOneOfOption.value
    ? schemaToFields(selectedOneOfOption.value.schema, props.field.path)
    : []
);
const arrayTextValue = computed(() => parseArrayValue(primitiveValue.value));
const jsonTextValue = computed(() =>
  primitiveValue.value && typeof primitiveValue.value === "object"
    ? JSON.stringify(primitiveValue.value, null, 2)
    : String(primitiveValue.value ?? "")
);

function emitData(value: Record<string, unknown>) {
  emit("update:data", value);
}

function updateValue(value: unknown) {
  emit("update:data", setValueByPath(props.data, props.field.path, value));
}

function handlePrimitiveChange(value: string | number | null) {
  if (props.field.type === "number") {
    updateValue(value === null || value === "" ? undefined : Number(value));
    return;
  }
  updateValue(value);
}

function handleBooleanChange(value: boolean | "indeterminate") {
  updateValue(value === true);
}

function handleArrayTextChange(value: string | number) {
  updateValue(normalizeArrayInput(String(value)));
}

function handleJsonTextChange(value: string | number) {
  const raw = String(value);
  try {
    updateValue(raw ? JSON.parse(raw) : undefined);
  } catch {
    updateValue(raw);
  }
}

function handleOneOfChange(value: string | number | null) {
  const option = props.field.oneOfOptions?.find((item) => item.value === value);
  selectedOneOfValueOverride.value = option?.value ?? null;
  updateValue(option ? getSchemaDefaultData(option.schema) : {});
}

function handleObjectEntryKeyChange(index: number, nextKey: string) {
  const current = Object.fromEntries(
    objectEntries.value.map(([key, value]) => [key, parseObjectEntryValue(value)])
  );
  const previousKey = objectEntries.value[index]?.[0];
  if (!previousKey || !nextKey || previousKey === nextKey) {
    return;
  }
  current[nextKey] = current[previousKey];
  delete current[previousKey];
  updateValue(current);
}

function handleObjectEntryValueChange(key: string, value: string) {
  const current = Object.fromEntries(
    objectEntries.value.map(([entryKey, entryValue]) => [
      entryKey,
      parseObjectEntryValue(entryValue),
    ])
  );
  current[key] = parseObjectEntryValue(value);
  updateValue(current);
}

function addObjectEntry() {
  const current = Object.fromEntries(
    objectEntries.value.map(([key, value]) => [key, parseObjectEntryValue(value)])
  );
  let index = Object.keys(current).length + 1;
  let key = `key${index}`;
  while (key in current) {
    index += 1;
    key = `key${index}`;
  }
  current[key] = "";
  updateValue(current);
}

function removeObjectEntry(key: string) {
  const current = Object.fromEntries(
    objectEntries.value.map(([entryKey, entryValue]) => [
      entryKey,
      parseObjectEntryValue(entryValue),
    ])
  );
  delete current[key];
  updateValue(current);
}

void [
  Select,
  SmartTooltip,
  Button,
  Checkbox,
  FieldHeader,
  Input,
  Label,
  PlusIcon,
  Textarea,
  Trash2Icon,
  addObjectEntry,
  arrayTextValue,
  controlErrorClass,
  emitData,
  fieldError,
  fieldErrorMessageId,
  handleArrayTextChange,
  handleBooleanChange,
  handleJsonTextChange,
  handleObjectEntryKeyChange,
  handleObjectEntryValueChange,
  handleOneOfChange,
  handlePrimitiveChange,
  hasAdditionalProperties,
  hasFieldError,
  jsonTextValue,
  objectChildFields,
  objectEntries,
  oneOfChildFields,
  primitiveValue,
  removeObjectEntry,
  selectedOneOfValue,
  selectTriggerClass,
];
</script>
