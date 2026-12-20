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
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  type MetadataAsset,
  metadataClient,
  type SearchOption,
  type TestCase,
  type TestCaseParameterDefinition,
  type TestDefinition,
} from "@/ontology/api/om";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import DataQualityWorkflowConfig from "../DataQualityWorkflowConfig.vue";
import { createParameterValues, generateEntityLink, generateTestName } from "../data-quality-utils";
import {
  createAndDeployTestSuitePipeline,
  createDefaultWorkflowState,
  type DataQualityWorkflowState,
  hasTestSuitePipeline,
  validateWorkflow,
} from "../data-quality-workflow";
import TestCaseParameterForm from "./TestCaseParameterForm.vue";

type TestLevel = "TABLE" | "COLUMN" | "COLUMN_DIMENSION";
type DefinitionOption = SearchOption & { data: TestDefinition };
type TestCaseFormValues = {
  computePassedFailedRowCount: boolean;
  description: string;
  dimensionColumns: SearchOption[];
  glossaryTerms: TagLabelOption[];
  params: Record<string, unknown>;
  selectedColumn: SearchOption | null;
  selectedDefinition: TestDefinition | null;
  selectedLevel: TestLevel;
  selectedTable: SearchOption | null;
  tags: TagLabelOption[];
  testName: string;
  topDimensions: number;
  useDynamicAssertion: boolean;
  workflow: DataQualityWorkflowState;
  workflowExcludeIds: string[];
  workflowIncludeIds: string[];
  workflowSelectAllTestCases: boolean;
  workflowSelectedTestCases: TestCase[];
};

const dialogOpen = defineModel<boolean>("open", { default: false });

const emit = defineEmits<{
  created: [];
}>();

const levelOptions = [
  {
    description: "测试应用在整张表上。",
    label: "表级别",
    value: "TABLE",
  },
  {
    description: "测试应用在某一列上。",
    label: "列级别",
    value: "COLUMN",
  },
  {
    description: "测试应用在列及其维度组合上。",
    label: "维度级别",
    value: "COLUMN_DIMENSION",
  },
] satisfies Array<{ description: string; label: string; value: TestLevel }>;

const formSchema = toTypedSchema(
  z
    .object({
      computePassedFailedRowCount: z.boolean(),
      description: z.string().max(4000, "描述不能超过 4000 个字符"),
      dimensionColumns: z.array(z.custom<SearchOption>()),
      glossaryTerms: z.array(z.custom<TagLabelOption>()),
      params: z.record(z.string(), z.unknown()),
      selectedColumn: z.custom<SearchOption>().nullable(),
      selectedDefinition: z.custom<TestDefinition>().nullable(),
      selectedLevel: z.enum(["TABLE", "COLUMN", "COLUMN_DIMENSION"]),
      selectedTable: z.custom<SearchOption>().nullable(),
      tags: z.array(z.custom<TagLabelOption>()),
      testName: z
        .string()
        .trim()
        .min(1, "请输入检查项名称")
        .max(256, "检查项名称不能超过 256 个字符")
        .regex(/^[A-Za-z0-9_]+$/, "检查项名称只能包含字母、数字和下划线"),
      topDimensions: z.coerce.number(),
      useDynamicAssertion: z.boolean(),
      workflow: z.custom<DataQualityWorkflowState>(),
      workflowExcludeIds: z.array(z.string()),
      workflowIncludeIds: z.array(z.string()),
      workflowSelectAllTestCases: z.boolean(),
      workflowSelectedTestCases: z.array(z.custom<TestCase>()),
    })
    .superRefine((values, context) => {
      if (!values.selectedTable?.value) {
        context.addIssue({
          code: "custom",
          message: "请选择数据表",
          path: ["selectedTable"],
        });
      }
      if (values.selectedLevel !== "TABLE" && !values.selectedColumn?.value) {
        context.addIssue({
          code: "custom",
          message: "请选择列",
          path: ["selectedColumn"],
        });
      }
      if (values.selectedLevel === "COLUMN_DIMENSION") {
        if (values.dimensionColumns.length === 0) {
          context.addIssue({
            code: "custom",
            message: "请选择维度列",
            path: ["dimensionColumns"],
          });
        }
        if (Number(values.topDimensions) < 1 || Number(values.topDimensions) > 50) {
          context.addIssue({
            code: "custom",
            message: "Top Dimensions 必须在 1 到 50 之间",
            path: ["topDimensions"],
          });
        }
      }
      if (!values.selectedDefinition) {
        context.addIssue({
          code: "custom",
          message: "请选择测试类型",
          path: ["selectedDefinition"],
        });
      }
      if (existingTestNames.value.includes(values.testName.trim())) {
        context.addIssue({
          code: "custom",
          message: "检查项名称已存在",
          path: ["testName"],
        });
      }
      const workflowError = validateWorkflow(values.workflow);
      if (workflowError) {
        context.addIssue({
          code: "custom",
          message: workflowError,
          path: ["workflow"],
        });
      }
      if (values.workflow.enabled && !canCreatePipeline.value) {
        context.addIssue({
          code: "custom",
          message: pipelineDisabledReason.value || "当前表无法创建工作流",
          path: ["workflow"],
        });
      }
      if (
        values.workflow.enabled &&
        !values.workflowSelectAllTestCases &&
        values.workflowIncludeIds.length === 0
      ) {
        context.addIssue({
          code: "custom",
          message: "请选择工作流运行的检查项，或启用全部检查项",
          path: ["workflow"],
        });
      }
    })
);

const defaultFormValues = (): TestCaseFormValues => ({
  computePassedFailedRowCount: false,
  description: "",
  dimensionColumns: [],
  glossaryTerms: [],
  params: {},
  selectedColumn: null,
  selectedDefinition: null,
  selectedLevel: "TABLE",
  selectedTable: null,
  tags: [],
  testName: "",
  topDimensions: 10,
  useDynamicAssertion: false,
  workflow: createDefaultWorkflowState(false),
  workflowExcludeIds: [],
  workflowIncludeIds: [],
  workflowSelectAllTestCases: true,
  workflowSelectedTestCases: [],
});

const {
  handleSubmit,
  resetForm: resetValidatedForm,
  setFieldError,
  setFieldValue,
  values: form,
} = useForm<TestCaseFormValues>({
  initialValues: defaultFormValues(),
  validationSchema: formSchema,
});

const tableOptions = ref<SearchOption[]>([]);
const definitionOptions = ref<DefinitionOption[]>([]);
const tableLoading = ref(false);
const definitionLoading = ref(false);
const submitting = ref(false);
const selectedTableData = ref<MetadataAsset | null>(null);
const existingTestNames = ref<string[]>([]);
const isNameEdited = ref(false);
const canCreatePipeline = ref(false);
const pipelineDisabledReason = ref("请选择表后配置工作流");

const columnOptions = computed<SearchOption[]>(() =>
  (selectedTableData.value?.columns ?? []).map((column) => ({
    data: column as unknown as MetadataAsset,
    label: column.dataType ? `${column.name} (${column.dataType})` : column.name,
    value: column.name,
  }))
);
const selectedColumnType = computed(
  () =>
    selectedTableData.value?.columns?.find((column) => column.name === form.selectedColumn?.value)
      ?.dataType
);
const selectedDefinition = computed(() => form.selectedDefinition);
const isCustomQuerySelected = computed(() => isCustomQueryDefinition(form.selectedDefinition));
const workflowEntityLink = computed(() =>
  form.selectedTable?.value ? generateEntityLink(form.selectedTable.value) : undefined
);
const selectedTableTestSuiteId = computed(() => selectedTableData.value?.testSuite?.id);
const hasExistingTestSuite = computed(() => Boolean(selectedTableTestSuiteId.value));
const shouldShowWorkflowConfig = computed(() =>
  Boolean(form.selectedTable?.value && canCreatePipeline.value)
);

watch(
  () => form.selectedLevel,
  () => {
    setFieldValue("selectedColumn", null);
    setFieldValue("dimensionColumns", []);
    setFieldValue("selectedDefinition", null);
    setFieldValue("params", {});
    setFieldValue("computePassedFailedRowCount", false);
    setFieldValue("useDynamicAssertion", false);
    void searchDefinitions("");
    updateGeneratedName();
    clearFormValidation();
  }
);

watch(
  () => form.selectedTable,
  async (table) => {
    setFieldValue("selectedColumn", null);
    setFieldValue("dimensionColumns", []);
    setFieldValue("selectedDefinition", null);
    setFieldValue("params", {});
    setFieldValue("computePassedFailedRowCount", false);
    setFieldValue("workflowSelectedTestCases", []);
    setFieldValue("workflowIncludeIds", []);
    setFieldValue("workflowExcludeIds", []);
    setFieldValue("workflowSelectAllTestCases", true);
    selectedTableData.value = null;
    canCreatePipeline.value = false;
    pipelineDisabledReason.value = "请选择表后配置工作流";
    if (table?.value) {
      if (table.data) {
        selectedTableData.value = table.data;
      }
      updateGeneratedName();
      await loadTable(table.value);
      await Promise.all([searchDefinitions(""), loadExistingTests(table.value)]);
      await updatePipelineAvailability();
    }
    updateGeneratedName();
    clearFormValidation();
  }
);

watch(
  () => form.selectedColumn?.value,
  () => {
    setFieldValue("selectedDefinition", null);
    setFieldValue("params", {});
    void searchDefinitions("");
    updateGeneratedName();
    clearFieldError("selectedColumn");
  }
);

watch(
  () => form.selectedDefinition,
  () => {
    setFieldValue("computePassedFailedRowCount", false);
    setFieldValue("useDynamicAssertion", false);
    updateGeneratedName();
    clearFieldError("selectedDefinition");
  }
);

watch(shouldShowWorkflowConfig, (value) => {
  setFieldValue("workflow", createDefaultWorkflowState(value));
  if (!value) {
    setFieldValue("workflowSelectedTestCases", []);
    setFieldValue("workflowIncludeIds", []);
    setFieldValue("workflowExcludeIds", []);
    setFieldValue("workflowSelectAllTestCases", true);
  }
  clearFieldError("workflow");
});

watch(dialogOpen, (value) => {
  if (value) {
    void searchTables("");
    void searchDefinitions("");
  } else {
    resetForm();
  }
});

async function searchTables(query: string) {
  tableLoading.value = true;
  try {
    const response = await metadataClient.api.explore.search<MetadataAsset>({
      fetchSource: true,
      index: "table",
      query: query ? `*${query}*` : "*",
      size: 20,
      trackTotalHits: true,
    });
    tableOptions.value = response.hits.hits
      .map((hit) => optionFromTable(hit._source))
      .filter((option): option is SearchOption => Boolean(option));
    if (tableOptions.value.length === 0 && !query.trim()) {
      const fallback = await metadataClient.api.dataQuality.listTables({
        page: 1,
        size: 20,
      });
      tableOptions.value = fallback.items
        .map((item) => optionFromTable(item))
        .filter((option): option is SearchOption => Boolean(option));
    }
  } catch {
    try {
      const fallback = await metadataClient.api.dataQuality.listTables({
        page: 1,
        size: 20,
      });
      tableOptions.value = fallback.items
        .map((item) => optionFromTable(item))
        .filter((option): option is SearchOption => Boolean(option));
    } catch {
      tableOptions.value = [];
    }
  } finally {
    tableLoading.value = false;
  }
}

function optionFromTable(table?: MetadataAsset): SearchOption | null {
  const fullyQualifiedName = table?.fullyQualifiedName;
  if (!fullyQualifiedName) return null;

  return {
    data: table,
    label: fullyQualifiedName,
    value: fullyQualifiedName,
  };
}

async function loadTable(fqn: string) {
  try {
    selectedTableData.value = await metadataClient.api.dataQuality.getTableByFqn(fqn);
    updateGeneratedName();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "表详情加载失败");
  }
}

async function loadExistingTests(tableFqn: string) {
  try {
    const response = await metadataClient.api.dataQuality.listTestCases({
      entityLink: generateEntityLink(tableFqn),
      includeAllTests: true,
      page: 1,
      size: 1000,
    });
    existingTestNames.value = response.items.map((item) => item.name);
  } catch {
    existingTestNames.value = [];
  }
}

async function updatePipelineAvailability() {
  const suiteFqn = selectedTableData.value?.testSuite?.fullyQualifiedName;
  if (!form.selectedTable?.value) {
    canCreatePipeline.value = false;
    pipelineDisabledReason.value = "请选择表后配置工作流";
    return;
  }
  if (!suiteFqn) {
    canCreatePipeline.value = true;
    pipelineDisabledReason.value = "";
    return;
  }
  try {
    const exists = await hasTestSuitePipeline(suiteFqn);
    canCreatePipeline.value = !exists;
    pipelineDisabledReason.value = exists
      ? "当前表检查组已存在 TestSuite 工作流，OpenMetadata 不会重复创建。"
      : "";
  } catch {
    canCreatePipeline.value = true;
    pipelineDisabledReason.value = "";
  }
}

async function searchDefinitions(query: string) {
  definitionLoading.value = true;
  try {
    const response = await metadataClient.api.testLibrary.listTestDefinitions({
      enabled: true,
      entityType: form.selectedLevel === "TABLE" ? "TABLE" : "COLUMN",
      page: 1,
      size: 100,
      supportedDataType: form.selectedLevel === "TABLE" ? undefined : selectedColumnType.value,
      supportedService: selectedTableData.value?.serviceType,
      testPlatform: "OpenMetadata",
    });
    const keyword = query.trim().toLowerCase();
    definitionOptions.value = response.items
      .filter((definition) => {
        if (!keyword) return true;
        return [definition.name, definition.displayName, definition.description]
          .filter(Boolean)
          .join(" ")
          .toLowerCase()
          .includes(keyword);
      })
      .map((definition) => ({
        data: definition,
        label: definition.displayName || definition.name,
        value: definition.fullyQualifiedName || definition.name,
      }));
    return definitionOptions.value;
  } catch {
    definitionOptions.value = [];
    return [];
  } finally {
    definitionLoading.value = false;
  }
}

function onDefinitionChange(option: (SearchOption & { data: TestDefinition }) | null) {
  clearParameterErrors();
  setFieldValue("selectedDefinition", option?.data ?? null);
  setFieldValue("params", {});
  clearFieldError("selectedDefinition");
}

async function useCustomQuery() {
  let option = findCustomQueryOption();
  if (!option) {
    await searchDefinitions("");
    option = findCustomQueryOption();
  }
  if (!option) {
    toast.error("未找到 tableCustomSQLQuery 测试定义，无法使用自定义查询");
    return;
  }
  onDefinitionChange(option);
}

function selectNormalTestType() {
  onDefinitionChange(null);
}

function findCustomQueryOption() {
  return definitionOptions.value.find((item) => {
    return isCustomQueryDefinition(item.data) || isCustomQueryName(item.value);
  });
}

function isCustomQueryDefinition(definition?: TestDefinition | null) {
  return isCustomQueryName(definition?.name) || isCustomQueryName(definition?.fullyQualifiedName);
}

function isCustomQueryName(value?: string) {
  return value === "tableCustomSQLQuery" || Boolean(value?.endsWith(".tableCustomSQLQuery"));
}

function updateGeneratedName() {
  if (isNameEdited.value || !form.selectedDefinition || !form.selectedTable) return;
  setFieldValue(
    "testName",
    generateTestName({
      column: form.selectedColumn?.value,
      tableName: selectedTableData.value?.name ?? form.selectedTable.label,
      testDefinition: form.selectedDefinition,
      testLevel: form.selectedLevel,
    })
  );
}

function validateParameters(fields: TestCaseParameterDefinition[]) {
  clearParameterErrors();
  let valid = true;
  for (const field of fields) {
    const name = field.name ?? "";
    const value = form.params[name];
    if (field.required && isEmptyParameterValue(value, field)) {
      setParameterError(name, `请填写${field.displayName || field.name}`);
      valid = false;
      continue;
    }
    if (field.validationRule?.parameterField) {
      const compareValue = Number(form.params[field.validationRule.parameterField]);
      const currentValue = Number(value);
      if (!Number.isFinite(compareValue) || !Number.isFinite(currentValue)) continue;
      if (field.validationRule.rule === "GREATER_THAN_OR_EQUALS" && compareValue > currentValue) {
        setParameterError(
          name,
          `${field.displayName || field.name} 必须大于或等于 ${field.validationRule.parameterField}`
        );
        valid = false;
      }
      if (field.validationRule.rule === "LESS_THAN_OR_EQUALS" && compareValue < currentValue) {
        setParameterError(
          name,
          `${field.displayName || field.name} 必须小于或等于 ${field.validationRule.parameterField}`
        );
        valid = false;
      }
      if (field.validationRule.rule === "EQUALS" && compareValue !== currentValue) {
        setParameterError(
          name,
          `${field.displayName || field.name} 必须等于 ${field.validationRule.parameterField}`
        );
        valid = false;
      }
      if (field.validationRule.rule === "NOT_EQUALS" && compareValue === currentValue) {
        setParameterError(
          name,
          `${field.displayName || field.name} 不能等于 ${field.validationRule.parameterField}`
        );
        valid = false;
      }
    }
  }
  return valid;
}

function isEmptyParameterValue(value: unknown, field: TestCaseParameterDefinition) {
  if (field.dataType === "BOOLEAN") return value === undefined || value === null;
  if (Array.isArray(value)) return value.every((item) => !String(item ?? "").trim());
  return value === undefined || value === null || String(value).trim() === "";
}

const submit = handleSubmit(async (formValues) => {
  if (!formValues.useDynamicAssertion && formValues.selectedDefinition) {
    const parametersValid = validateParameters(
      formValues.selectedDefinition.parameterDefinition ?? []
    );
    if (!parametersValid) {
      return;
    }
  }

  if (submitting.value) {
    return;
  }

  submitting.value = true;
  try {
    const tableFqn = formValues.selectedTable?.value ?? "";
    const created = await metadataClient.api.dataQuality.createTestCase({
      computePassedFailedRowCount: formValues.computePassedFailedRowCount,
      description: formValues.description || undefined,
      dimensionColumns:
        formValues.selectedLevel === "COLUMN_DIMENSION"
          ? formValues.dimensionColumns.map((item) => item.value)
          : undefined,
      entityLink: generateEntityLink(
        tableFqn,
        formValues.selectedLevel === "TABLE" ? undefined : formValues.selectedColumn?.value
      ),
      glossaryTerms: formValues.glossaryTerms.map((item) => item.tag),
      name: formValues.testName.trim(),
      params: formValues.useDynamicAssertion
        ? undefined
        : createParameterValues(formValues.params, formValues.selectedDefinition ?? undefined),
      tags: formValues.tags.map((item) => item.tag),
      testDefinition:
        formValues.selectedDefinition?.fullyQualifiedName ||
        formValues.selectedDefinition?.name ||
        "",
      topDimensions:
        formValues.selectedLevel === "COLUMN_DIMENSION"
          ? Number(formValues.topDimensions)
          : undefined,
    });
    await maybeCreateWorkflow(created, formValues);
    toast.success("检查项创建成功");
    dialogOpen.value = false;
    emit("created");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "检查项创建失败");
  } finally {
    submitting.value = false;
  }
});

function clearFieldError(key: keyof TestCaseFormValues) {
  setFieldError(key, undefined);
}

function clearFormValidation() {
  for (const key of [
    "dimensionColumns",
    "selectedColumn",
    "selectedDefinition",
    "selectedTable",
    "testName",
    "topDimensions",
    "workflow",
  ] satisfies Array<keyof TestCaseFormValues>) {
    clearFieldError(key);
  }
  clearParameterErrors();
}

function clearParameterError(name: string) {
  setParameterError(name, undefined);
}

function clearParameterErrors() {
  for (const field of form.selectedDefinition?.parameterDefinition ?? []) {
    if (field.name) {
      clearParameterError(field.name);
    }
  }
}

function setParameterError(name: string, message?: string) {
  setFieldError(parameterFieldName(name), message);
}

function parameterFieldName(name: string) {
  return `[params.${name}]` as Parameters<typeof setFieldError>[0];
}

async function maybeCreateWorkflow(created: TestCase, formValues: TestCaseFormValues) {
  if (!formValues.workflow.enabled || !canCreatePipeline.value) return;
  const testSuite = created.testSuite ?? selectedTableData.value?.testSuite;
  if (!testSuite?.id) {
    toast.error("检查项已创建，但缺少检查组信息，无法创建工作流");
    return;
  }
  try {
    const additionalNames = formValues.workflowSelectedTestCases
      .map((item) => item.name)
      .filter(Boolean);
    const testCases = formValues.workflowSelectAllTestCases
      ? undefined
      : [created.name, ...additionalNames];
    const { deployed } = await createAndDeployTestSuitePipeline({
      testCases,
      testSuite,
      workflow: formValues.workflow,
    });
    toast.success(deployed ? "工作流创建并部署成功" : "工作流创建成功，Airflow 不可用时未自动部署");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "检查项已创建，但工作流创建失败");
  }
}

function resetForm() {
  resetValidatedForm({ values: defaultFormValues() });
  isNameEdited.value = false;
  selectedTableData.value = null;
  existingTestNames.value = [];
  canCreatePipeline.value = false;
  pipelineDisabledReason.value = "请选择表后配置工作流";
}
</script>

<template>
  <Dialog v-model:open="dialogOpen">
    <DialogContent class="flex max-h-[90vh] max-w-3xl flex-col gap-0 p-0 sm:max-w-3xl overflow-hidden">
      <DialogHeader class="shrink-0 border-b px-6 py-5">
        <DialogTitle>添加检查项</DialogTitle>
        <DialogDescription>选择表、测试级别和测试类型，并配置测试参数与运行工作流。</DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" @submit.prevent="submit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <FormField name="selectedLevel" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>选择应该在哪个元素上执行测试</span>
                </FormLabel>
                <FormControl>
                  <RadioGroup class="grid gap-3 md:grid-cols-3" :model-value="value" @update:model-value="(next) => handleChange(next as TestLevel)">
                    <label
                      v-for="option in levelOptions"
                      :key="option.value"
                      :class="[
                        'flex min-h-18 cursor-pointer items-start gap-3 rounded-md border p-3 transition-colors',
                        value === option.value ? 'border-primary/60 bg-primary/5 shadow-xs' : 'border-border bg-background hover:bg-muted/40',
                      ]"
                      :for="`test-level-${option.value}`">
                      <RadioGroupItem class="mt-1" :id="`test-level-${option.value}`" :value="option.value" />
                      <span class="min-w-0 flex-1">
                        <span class="block text-sm font-medium">{{ option.label }}</span>
                        <span class="mt-1 block text-xs leading-5 text-muted-foreground">{{ option.description }}</span>
                      </span>
                    </label>
                  </RadioGroup>
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="selectedTable" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>选择数据表</span>
                </FormLabel>
                <FormControl>
                  <UniversalSelect
                    clearable
                    placeholder="搜索表"
                    :loading="tableLoading"
                    :model-value="value"
                    :options="tableOptions"
                    @search="searchTables"
                    @update:model-value="(option) => handleChange(option as SearchOption | null)" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="selectedColumn" v-if="form.selectedLevel !== 'TABLE'" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>选择列</span>
                </FormLabel>
                <FormControl>
                  <UniversalSelect
                    clearable
                    placeholder="选择列"
                    :model-value="value"
                    :options="columnOptions"
                    @update:model-value="(option) => handleChange(option as SearchOption | null)" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="dimensionColumns" v-if="form.selectedLevel === 'COLUMN_DIMENSION'" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>维度列</span>
                </FormLabel>
                <FormControl>
                  <UniversalSelect
                    multiple
                    placeholder="选择维度列"
                    :model-value="value"
                    :options="columnOptions.filter((item) => item.value !== form.selectedColumn?.value)"
                    @update:model-value="(options) => handleChange((options ?? []) as SearchOption[])" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="topDimensions" v-if="form.selectedLevel === 'COLUMN_DIMENSION'" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>Top Dimensions</FormLabel>
                <FormControl>
                  <Input v-bind="componentField" max="50" min="1" type="number" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="selectedDefinition" v-slot="{ value }" :validate-on-blur="false">
              <FormItem>
                <div class="flex flex-wrap items-center justify-between gap-3">
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>测试类型</span>
                  </FormLabel>
                  <Button
                    size="sm"
                    type="button"
                    variant="outline"
                    v-if="form.selectedLevel === 'TABLE'"
                    @click="isCustomQuerySelected ? selectNormalTestType() : useCustomQuery()">
                    {{ isCustomQuerySelected ? '选择普通测试类型' : '自定义查询' }}
                  </Button>
                </div>
                <FormControl v-if="!isCustomQuerySelected">
                  <UniversalSelect
                    clearable
                    placeholder="搜索测试定义"
                    :loading="definitionLoading"
                    :model-value="definitionOptions.find((item) => item.data === value || item.value === value?.fullyQualifiedName || item.value === value?.name) ?? null"
                    :options="definitionOptions"
                    @search="searchDefinitions"
                    @update:model-value="(option) => onDefinitionChange(option as DefinitionOption | null)" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <TestCaseParameterForm
              v-if="selectedDefinition?.parameterDefinition?.length"
              :columns="selectedTableData?.columns"
              :definition="selectedDefinition"
              :definitions="selectedDefinition.parameterDefinition"
              :model-value="form.params"
              @clear-error="clearParameterError"
              @update:model-value="(value) => setFieldValue('params', value)" />

            <FormField
              name="useDynamicAssertion"
              v-if="selectedDefinition?.supportsDynamicAssertion"
              v-slot="{ handleChange, value }"
              :validate-on-blur="false">
              <FormItem>
                <div class="flex items-start gap-2">
                  <FormControl>
                    <Switch :model-value="Boolean(value)" @update:model-value="(next: boolean) => handleChange(next)" />
                  </FormControl>
                  <div>
                    <FormLabel>动态断言</FormLabel>
                    <p class="text-xs text-muted-foreground">当前 OpenMetadata 基类未提供额外动态断言字段，开启后将跳过静态参数输入。</p>
                  </div>
                </div>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField
              name="computePassedFailedRowCount"
              v-if="selectedDefinition?.supportsRowLevelPassedFailed"
              v-slot="{ handleChange, value }"
              :validate-on-blur="false">
              <FormItem>
                <div class="flex items-center gap-2">
                  <FormControl>
                    <Switch :model-value="Boolean(value)" @update:model-value="(next: boolean) => handleChange(next)" />
                  </FormControl>
                  <FormLabel>计算通过 / 失败行数</FormLabel>
                </div>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="testName" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>名称</span>
                </FormLabel>
                <FormControl>
                  <Input
                    placeholder="自动生成，可手动修改"
                    :model-value="value"
                    @update:model-value="(next) => { isNameEdited = true; handleChange(String(next)); }" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-18" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="tags" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>标签</FormLabel>
                <FormControl>
                  <TagPicker placeholder="选择标签" :model-value="value" @update:model-value="(next) => handleChange(next)" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="glossaryTerms" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>术语</FormLabel>
                <FormControl>
                  <GlossaryTermPicker placeholder="选择术语" :model-value="value" @update:model-value="(next) => handleChange(next)" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="workflow" v-if="shouldShowWorkflowConfig" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormControl>
                  <DataQualityWorkflowConfig
                    :allow-test-case-scope="hasExistingTestSuite"
                    :can-create="canCreatePipeline"
                    :disabled-reason="pipelineDisabledReason"
                    :exclude-ids="form.workflowExcludeIds"
                    :include-ids="form.workflowIncludeIds"
                    :model-value="value"
                    :select-all-test-cases="form.workflowSelectAllTestCases"
                    :test-case-entity-link="workflowEntityLink"
                    :test-case-suite-id="selectedTableTestSuiteId"
                    @update:exclude-ids="(value) => setFieldValue('workflowExcludeIds', value)"
                    @update:include-ids="(value) => setFieldValue('workflowIncludeIds', value)"
                    @update:model-value="(next) => handleChange(next)"
                    @update:select-all-test-cases="(value) => setFieldValue('workflowSelectAllTestCases', value)"
                    @update:selected-test-cases="(value) => setFieldValue('workflowSelectedTestCases', value)" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
        </div>

        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="ghost" :disabled="submitting" @click="dialogOpen = false">取消</Button>
          <Button type="submit" :disabled="submitting">
            <Loader2Icon class="size-4 animate-spin" v-if="submitting" />
            创建
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
