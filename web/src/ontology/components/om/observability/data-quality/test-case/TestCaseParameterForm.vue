<script lang="ts" setup>
import { CircleHelpIcon, PlusIcon, XIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { CodeMirrorEditor, Select, SmartTooltip, UniversalSelect } from "@/components";
import { Button } from "@/components/ui/button";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import {
  type MetadataAsset,
  metadataClient,
  type SearchOption,
  type TestCaseParameterDefinition,
  type TestDefinition,
} from "@/ontology/api/om";

const props = defineProps<{
  columns?: Array<{ dataType?: string; name: string }>;
  definition?: TestDefinition | null;
  definitions: TestCaseParameterDefinition[];
  modelValue: Record<string, unknown>;
}>();

const emit = defineEmits<{
  "clear-error": [name: string];
  "update:modelValue": [value: Record<string, unknown>];
}>();

const table2Options = ref<Array<SearchOption & { data?: MetadataAsset }>>([]);
const table2Columns = ref<Array<{ dataType?: string; name: string }>>([]);
const table2Loading = ref(false);

const dateTimeTypes = new Set(["DATE", "DATETIME", "TIME", "TIMESTAMP"]);
const tableDiffParamNames = new Set(["table2", "keyColumns", "table2.keyColumns", "useColumns"]);
const customQuerySelectParamNames = new Set(["strategy", "operator"]);

const isTableDiffDefinition = computed(() => {
  const value = props.definition?.fullyQualifiedName || props.definition?.name || "";
  return value === "tableDiff" || value.endsWith(".tableDiff");
});
const isCustomQueryDefinition = computed(() => {
  const value = props.definition?.fullyQualifiedName || props.definition?.name || "";
  return value === "tableCustomSQLQuery" || value.endsWith(".tableCustomSQLQuery");
});

watch(
  () => props.modelValue.table2,
  (value, previous) => {
    if (value !== previous) {
      updateValue("table2.keyColumns", []);
    }
  }
);

function updateValue(name: string, value: unknown) {
  emit("update:modelValue", {
    ...props.modelValue,
    [name]: value,
  });
  emit("clear-error", name);
}

function fieldLabel(field: TestCaseParameterDefinition) {
  return field.displayName || field.name || "参数";
}

function fieldDescription(field: TestCaseParameterDefinition) {
  return field.description?.trim() ?? "";
}

function fieldValue(name?: string) {
  return name ? props.modelValue[name] : undefined;
}

function arrayValue(name?: string) {
  const value = fieldValue(name);
  if (Array.isArray(value)) return value.map((item) => String(item));
  if (typeof value === "string" && value.trim()) {
    return value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
  }
  return [""];
}

function updateArrayItem(name: string, index: number, value: string) {
  const next = arrayValue(name);
  next[index] = value;
  updateValue(name, next);
}

function addArrayItem(name: string) {
  updateValue(name, [...arrayValue(name), ""]);
}

function removeArrayItem(name: string, index: number) {
  const next = arrayValue(name).filter((_, itemIndex) => itemIndex !== index);
  updateValue(name, next.length ? next : [""]);
}

function availableColumns(field: TestCaseParameterDefinition) {
  if (
    props.definition?.name === "tableRowInsertedCountToBeBetween" &&
    field.name === "columnName"
  ) {
    return (props.columns ?? []).filter((column) =>
      dateTimeTypes.has(String(column.dataType ?? "").toUpperCase())
    );
  }
  if (isTableDiffDefinition.value && field.name === "table2.keyColumns") {
    return table2Columns.value;
  }
  return props.columns ?? [];
}

function selectedColumnsFor(fieldName?: string) {
  if (!fieldName || !isTableDiffDefinition.value || !tableDiffParamNames.has(fieldName)) {
    return new Set<string>();
  }
  const peerNames =
    fieldName === "table2.keyColumns" ? ["table2.keyColumns"] : ["keyColumns", "useColumns"];
  const selected = peerNames
    .flatMap((name) => arrayValue(name))
    .filter((value) => value && value !== fieldValue(fieldName));
  return new Set(selected);
}

function updateTable2(option: (SearchOption & { data?: MetadataAsset }) | null) {
  updateValue("table2", option?.value ?? "");
  table2Columns.value = option?.data?.columns ?? [];
}

/** table2 更新落 script（模板内联 as 复杂交叉联合类型 vue-tsc 解析失败） */
function handleTable2Update(option: unknown) {
  updateTable2(option as (SearchOption & { data?: MetadataAsset }) | null);
}

async function searchTables(query: string) {
  table2Loading.value = true;
  try {
    const response = await metadataClient.api.explore.search<MetadataAsset>({
      fetchSource: true,
      index: "table",
      query: query ? `*${query}*` : "*",
      size: 20,
    });
    table2Options.value = response.hits.hits.map((hit) => ({
      data: hit._source,
      label: hit._source.fullyQualifiedName || hit._source.displayName || hit._source.name,
      value: hit._source.fullyQualifiedName || hit._source.name,
    }));
  } finally {
    table2Loading.value = false;
  }
}

function fieldErrorName(name?: string) {
  return `[params.${name ?? ""}]`;
}

function optionValues(field: TestCaseParameterDefinition) {
  return (field.optionValues ?? []).map((value) => ({
    label: String(value),
    value: String(value),
  }));
}

function shouldUseSelect(field: TestCaseParameterDefinition) {
  const name = String(field.name ?? field.displayName ?? "").toLowerCase();
  return (
    isCustomQueryDefinition.value &&
    customQuerySelectParamNames.has(name) &&
    Boolean(field.optionValues?.length)
  );
}
</script>

<template>
  <div class="grid gap-4">
    <FormField v-for="field in definitions" :key="field.name" :name="fieldErrorName(field.name)" :validate-on-blur="false">
      <FormItem>
        <FormLabel class="inline-flex items-center gap-1">
          <span class="text-destructive" v-if="field.required">*</span>
          <span>{{ fieldLabel(field) }}</span>
          <SmartTooltip
            class="inline-flex size-4 cursor-help items-center justify-center rounded-full text-muted-foreground"
            v-if="fieldDescription(field)"
            :content="fieldDescription(field)">
            <CircleHelpIcon class="size-3.5" />
          </SmartTooltip>
        </FormLabel>

        <FormControl>
          <UniversalSelect
            clearable
            placeholder="搜索第二张表"
            v-if="isTableDiffDefinition && field.name === 'table2'"
            :loading="table2Loading"
            :model-value="table2Options.find((item) => item.value === fieldValue(field.name)) ?? null"
            :options="table2Options"
            @search="searchTables"
            @update:model-value="handleTable2Update" />

          <Select
            placeholder="请选择"
            trigger-class="h-9 w-full"
            v-else-if="shouldUseSelect(field)"
            :model-value="String(fieldValue(field.name) ?? '') || null"
            :options="optionValues(field)"
            :searchable="false"
            @update:model-value="(value) => updateValue(field.name || '', value ?? '')" />

          <select
            class="border-input h-9 rounded-md border bg-transparent px-3 text-sm"
            v-else-if="field.optionValues?.length"
            :value="String(fieldValue(field.name) ?? '')"
            @change="(event) => updateValue(field.name || '', (event.target as HTMLSelectElement).value)">
            <option value="">请选择</option>
            <option v-for="option in field.optionValues" :key="String(option)" :value="String(option)">
              {{ option }}
            </option>
          </select>

          <select
            class="border-input h-9 rounded-md border bg-transparent px-3 text-sm"
            v-else-if="field.name === 'column' || field.name === 'columnName'"
            :value="String(fieldValue(field.name) ?? '')"
            @change="(event) => updateValue(field.name || '', (event.target as HTMLSelectElement).value)">
            <option value="">请选择列</option>
            <option v-for="column in availableColumns(field)" :key="column.name" :value="column.name">{{ column.name }}</option>
          </select>

          <CodeMirrorEditor
            height="180px"
            language="sql"
            placeholder="输入 SQL 表达式"
            v-else-if="field.name === 'sqlExpression'"
            :model-value="String(fieldValue(field.name) ?? '')"
            @update:model-value="(value) => updateValue(field.name || '', value)" />

          <div class="flex items-center gap-2" v-else-if="field.dataType === 'BOOLEAN'">
            <Switch :model-value="Boolean(fieldValue(field.name))" @update:model-value="(value: boolean) => updateValue(field.name || '', value)" />
          </div>

          <div
            class="grid gap-2"
            v-else-if="field.dataType === 'ARRAY' || field.dataType === 'SET' || (isTableDiffDefinition && ['keyColumns', 'table2.keyColumns', 'useColumns'].includes(String(field.name)))">
            <div class="flex items-center gap-2" v-for="(item, index) in arrayValue(field.name)" :key="`${field.name}-${index}`">
              <select
                class="border-input h-9 flex-1 rounded-md border bg-transparent px-3 text-sm"
                v-if="isTableDiffDefinition && ['keyColumns', 'table2.keyColumns', 'useColumns'].includes(String(field.name))"
                :disabled="field.name === 'table2.keyColumns' && !fieldValue('table2')"
                :value="item"
                @change="(event) => updateArrayItem(field.name || '', index, (event.target as HTMLSelectElement).value)">
                <option value="">请选择列</option>
                <option
                  v-for="column in availableColumns(field)"
                  :key="column.name"
                  :disabled="selectedColumnsFor(field.name).has(column.name)"
                  :value="column.name">
                  {{ column.name }}
                </option>
              </select>
              <Input
                class="flex-1"
                v-else
                :model-value="item"
                :placeholder="`输入${fieldLabel(field)}`"
                @update:model-value="(value) => updateArrayItem(field.name || '', index, String(value))" />
              <Button class="size-8" size="icon" type="button" variant="ghost" @click="removeArrayItem(field.name || '', index)">
                <XIcon class="size-4" />
              </Button>
            </div>
            <Button class="w-fit" size="sm" type="button" variant="outline" @click="addArrayItem(field.name || '')">
              <PlusIcon class="size-4" />
              添加
            </Button>
          </div>

          <Input
            v-else
            :model-value="String(fieldValue(field.name) ?? '')"
            :placeholder="`输入${fieldLabel(field)}`"
            :type="['NUMBER', 'INT', 'DECIMAL', 'DOUBLE', 'FLOAT'].includes(String(field.dataType)) ? 'number' : 'text'"
            @update:model-value="(value) => updateValue(field.name || '', value)" />
        </FormControl>
        <FormMessage />
      </FormItem>
    </FormField>
  </div>
</template>
