<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[90vh] max-w-4xl flex-col gap-0 p-0 sm:max-w-4xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>{{ isEdit ? "编辑测试定义" : "添加测试定义" }}</DialogTitle>
        <DialogDescription>
          {{ isEdit ? "更新测试定义的展示信息、适用范围和参数。" : "创建可复用的数据质量测试定义。" }}
        </DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" id="test-definition-form" @submit="onSubmit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <div class="grid gap-4 md:grid-cols-2 items-start">
              <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>名称</span>
                  </FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="例如 tableRowCountToBeBetween" :disabled="isEdit || saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>显示名称</FormLabel>
                  <FormControl>
                    <Input v-bind="componentField" placeholder="用于列表展示的可读名称" :disabled="saveLoading" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="entityType" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>
                    <span class="text-destructive">*</span>
                    <span>实体类型</span>
                  </FormLabel>
                  <FormControl>
                    <UniversalSelect
                      clearable
                      placeholder="请选择实体类型"
                      :disabled="saveLoading"
                      :model-value="optionFromValue(value, entityTypeOptions)"
                      :options="entityTypeOptions"
                      @update:model-value="(option) => handleChange(singleOptionValue(option))" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>

              <FormField name="dataQualityDimension" v-slot="{ value, handleChange }" :validate-on-blur="false">
                <FormItem>
                  <FormLabel>数据质量维度</FormLabel>
                  <FormControl>
                    <UniversalSelect
                      clearable
                      placeholder="请选择质量维度"
                      :disabled="saveLoading"
                      :model-value="optionFromValue(value, dataQualityDimensionOptions)"
                      :options="dataQualityDimensionOptions"
                      @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                  </FormControl>
                  <FormMessage />
                </FormItem>
              </FormField>
            </div>

            <FormField name="testPlatforms" v-slot="{ value, handleChange }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>测试平台</span>
                </FormLabel>
                <FormControl>
                  <UniversalSelect
                    multiple
                    placeholder="请选择测试平台"
                    :disabled="saveLoading"
                    :model-value="optionsFromValues(value, testPlatformOptions)"
                    :options="testPlatformOptions"
                    @update:model-value="(options) => handleChange(multipleOptionValues(options))" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="supportedDataTypes" v-slot="{ value, handleChange }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive" v-if="requiresSupportedDataTypes">*</span>
                  <span>支持数据类型</span>
                </FormLabel>
                <FormControl>
                  <UniversalSelect
                    multiple
                    placeholder="请选择支持的数据类型"
                    :disabled="saveLoading"
                    :model-value="optionsFromValues(value, dataTypeOptions)"
                    :options="dataTypeOptions"
                    @update:model-value="(options) => handleChange(multipleOptionValues(options))" />
                </FormControl>
                <p class="text-xs text-muted-foreground pl-1">选择 OpenMetadata 平台时至少需要一个支持数据类型。</p>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="supportedServices" v-slot="{ value, handleChange }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>支持服务</FormLabel>
                <FormControl>
                  <UniversalSelect
                    multiple
                    placeholder="留空表示全部服务"
                    :disabled="saveLoading"
                    :model-value="optionsFromValues(value, databaseServiceTypeOptions)"
                    :options="databaseServiceTypeOptions"
                    @update:model-value="(options) => handleChange(multipleOptionValues(options))" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>描述</FormLabel>
                <FormControl>
                  <Textarea v-bind="componentField" class="min-h-24" placeholder="说明这个测试定义的用途、判断条件或适用场景" :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="sqlExpression" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>SQL 查询</FormLabel>
                <FormControl>
                  <Textarea
                    v-bind="componentField"
                    class="min-h-28 font-mono text-xs"
                    placeholder="可使用 {table}、{column} 和 {{paramName}} 占位符"
                    :disabled="saveLoading" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <div class="grid gap-3">
              <div class="flex items-center justify-between gap-3">
                <div>
                  <h3 class="text-sm font-medium">参数定义</h3>
                  <p class="text-xs text-muted-foreground">为检查项创建时需要填写的参数配置名称、类型和是否必填。</p>
                </div>
                <Button size="sm" type="button" variant="outline" :disabled="saveLoading" @click="addParameter">
                  <PlusIcon class="size-4" />
                  添加参数
                </Button>
              </div>

              <div class="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground" v-if="parameterFields.length === 0">
                暂无参数定义
              </div>

              <div class="grid gap-3 rounded-md border p-3" v-for="(field, index) in parameterFields" :key="field.key">
                <div class="flex items-center justify-between gap-2">
                  <span class="text-sm font-medium">参数 {{ index + 1 }}</span>
                  <Button
                    size="icon"
                    type="button"
                    variant="ghost"
                    :aria-label="`删除参数 ${index + 1}`"
                    :disabled="saveLoading"
                    @click="removeParameter(index)">
                    <Trash2Icon class="size-4 text-destructive" />
                  </Button>
                </div>

                <div class="grid gap-3 md:grid-cols-2 items-start">
                  <FormField v-slot="{ componentField }" :name="`parameterDefinition[${index}].name`" :validate-on-blur="false">
                    <FormItem>
                      <FormLabel>
                        <span class="text-destructive">*</span>
                        <span>参数名</span>
                      </FormLabel>
                      <FormControl>
                        <Input v-bind="componentField" placeholder="例如 minValue" :disabled="saveLoading" />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  </FormField>

                  <FormField v-slot="{ componentField }" :name="`parameterDefinition[${index}].displayName`" :validate-on-blur="false">
                    <FormItem>
                      <FormLabel>显示名称</FormLabel>
                      <FormControl>
                        <Input v-bind="componentField" placeholder="例如 最小值" :disabled="saveLoading" />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  </FormField>

                  <FormField v-slot="{ value, handleChange }" :name="`parameterDefinition[${index}].dataType`" :validate-on-blur="false">
                    <FormItem>
                      <FormLabel>参数类型</FormLabel>
                      <FormControl>
                        <UniversalSelect
                          clearable
                          placeholder="请选择参数类型"
                          :disabled="saveLoading"
                          :model-value="optionFromValue(value, parameterDataTypeOptions)"
                          :options="parameterDataTypeOptions"
                          @update:model-value="(option) => handleChange(singleOptionValue(option) ?? '')" />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  </FormField>

                  <FormField v-slot="{ value, handleChange }" :name="`parameterDefinition[${index}].required`" :validate-on-blur="false">
                    <FormItem>
                      <FormLabel>是否必填</FormLabel>
                      <div class="flex h-9 items-center gap-2">
                        <Checkbox :disabled="saveLoading" :model-value="value === true" @update:model-value="(checked) => handleChange(checked === true)" />
                        <span class="text-sm text-muted-foreground">创建检查项时必填</span>
                      </div>
                      <FormMessage />
                    </FormItem>
                  </FormField>
                </div>

                <FormField v-slot="{ componentField }" :name="`parameterDefinition[${index}].description`" :validate-on-blur="false">
                  <FormItem>
                    <FormLabel>参数描述</FormLabel>
                    <FormControl>
                      <Textarea v-bind="componentField" class="min-h-16" placeholder="说明参数含义或取值范围" :disabled="saveLoading" />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                </FormField>
              </div>
            </div>

            <FormField name="enabled" v-if="isEdit" v-slot="{ value, handleChange }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>启用状态</FormLabel>
                <div class="flex h-9 items-center gap-2">
                  <Checkbox
                    :disabled="saveLoading || !canToggleEditingRecord"
                    :model-value="value === true"
                    @update:model-value="(checked) => handleChange(checked === true)" />
                  <span class="text-sm text-muted-foreground">
                    {{ canToggleEditingRecord ? "允许基于该定义创建检查项" : "外部测试定义不支持前端切换启用状态" }}
                  </span>
                </div>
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

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon, PlusIcon, Trash2Icon } from "lucide-vue-next";
import { useFieldArray, useForm } from "vee-validate";
import { computed, ref } from "vue";
import { toast } from "vue-sonner";
import * as z from "zod";
import { UniversalSelect } from "@/components";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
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
import { Textarea } from "@/components/ui/textarea";
import { metadataClient, type TestDefinition, type UpdateTestDefinition } from "@/ontology/api/om";
import {
  canToggleTestDefinition,
  databaseServiceTypeOptions,
  dataQualityDimensionOptions,
  dataTypeOptions,
  defaultTestDefinitionFormValues,
  entityTypeOptions,
  formValuesFromTestDefinition,
  normalizeFormValues,
  parameterDataTypeOptions,
  type TestDefinitionFormValues,
  type TestDefinitionParameterFormValue,
  type TestLibraryOption,
  testPlatformOptions,
} from "./test-library-options";

const emit = defineEmits<{
  saved: [testDefinition: TestDefinition];
}>();

const open = ref(false);
const saveLoading = ref(false);
const editingRecord = ref<TestDefinition>();

const formSchema = toTypedSchema(
  z
    .object({
      dataQualityDimension: z
        .union([
          z.enum([
            "Accuracy",
            "Completeness",
            "Consistency",
            "Integrity",
            "NoDimension",
            "SQL",
            "Uniqueness",
            "Validity",
          ]),
          z.literal(""),
        ])
        .optional(),
      description: z.string().max(4000, "描述不能超过4000个字符").optional(),
      displayName: z.string().trim().max(128, "显示名称不能超过128个字符").optional(),
      enabled: z.boolean(),
      entityType: z.enum(["TABLE", "COLUMN"], {
        message: "请选择实体类型",
      }),
      name: z.string().trim().min(1, "请输入名称").max(128, "名称不能超过128个字符"),
      parameterDefinition: z.array(
        z.object({
          dataType: z.string().optional(),
          description: z.string().max(1000, "参数描述不能超过1000个字符").optional(),
          displayName: z.string().trim().max(128, "参数显示名称不能超过128个字符").optional(),
          name: z.string().trim().min(1, "请输入参数名").max(128, "参数名不能超过128个字符"),
          required: z.boolean(),
        })
      ),
      sqlExpression: z.string().max(8000, "SQL 查询不能超过8000个字符").optional(),
      supportedDataTypes: z.array(z.string()),
      supportedServices: z.array(z.string()),
      testPlatforms: z
        .array(z.enum(["dbt", "Deequ", "GreatExpectations", "OpenMetadata", "Other", "Soda"]))
        .min(1, "请至少选择一个测试平台"),
    })
    .superRefine((values, context) => {
      if (values.testPlatforms.includes("OpenMetadata") && values.supportedDataTypes.length === 0) {
        context.addIssue({
          code: "custom",
          message: "OpenMetadata 平台至少需要选择一个支持数据类型",
          path: ["supportedDataTypes"],
        });
      }
    })
);

const { handleSubmit, resetForm, values } = useForm<TestDefinitionFormValues>({
  initialValues: defaultTestDefinitionFormValues(),
  validationSchema: formSchema,
});

const {
  fields: parameterFields,
  push: pushParameter,
  remove: removeParameter,
} = useFieldArray<TestDefinitionParameterFormValue>("parameterDefinition");

const isEdit = computed(() => Boolean(editingRecord.value));
const requiresSupportedDataTypes = computed(() => values.testPlatforms.includes("OpenMetadata"));
const canToggleEditingRecord = computed(() =>
  editingRecord.value ? canToggleTestDefinition(editingRecord.value) : true
);

const onSubmit = handleSubmit(async (formValues) => {
  if (saveLoading.value) {
    return;
  }

  saveLoading.value = true;
  try {
    const normalized = normalizeFormValues(formValues);
    const saved = editingRecord.value
      ? await metadataClient.api.testLibrary.updateTestDefinition(
          editingRecord.value,
          buildUpdatePayload(formValues, normalized)
        )
      : await createTestDefinition(normalized);

    toast.success(editingRecord.value ? "测试定义已更新" : "测试定义已创建");
    emit("saved", saved);
    closeDialog();
  } catch (error) {
    toast.error(
      error instanceof Error
        ? error.message
        : editingRecord.value
          ? "更新测试定义失败"
          : "创建测试定义失败"
    );
  } finally {
    saveLoading.value = false;
  }
});

async function createTestDefinition(payload: ReturnType<typeof normalizeFormValues>) {
  const { enabled: _enabled, ...createPayload } = payload;
  return metadataClient.api.testLibrary.createTestDefinition(createPayload);
}

function buildUpdatePayload(
  formValues: TestDefinitionFormValues,
  normalized: ReturnType<typeof normalizeFormValues>
): UpdateTestDefinition {
  return {
    dataQualityDimension: normalized.dataQualityDimension,
    description: normalized.description,
    displayName: normalized.displayName,
    enabled: normalized.enabled,
    entityType: normalized.entityType,
    parameterDefinition: normalized.parameterDefinition ?? [],
    sqlExpression: normalized.sqlExpression,
    supportedDataTypes: formValues.supportedDataTypes,
    supportedServices: formValues.supportedServices,
    testPlatforms: normalized.testPlatforms,
    validatorClass: normalized.validatorClass,
  };
}

function addParameter() {
  pushParameter({
    dataType: "",
    description: "",
    displayName: "",
    name: "",
    required: false,
  });
}

function closeDialog() {
  open.value = false;
  resetDialog();
}

function handleOpenChange(nextOpen: boolean) {
  if (!nextOpen && saveLoading.value) {
    return;
  }

  open.value = nextOpen;
  if (!nextOpen) {
    resetDialog();
  }
}

function resetDialog() {
  editingRecord.value = undefined;
  resetForm({
    values: defaultTestDefinitionFormValues(),
  });
}

function openCreateDialog() {
  editingRecord.value = undefined;
  resetForm({
    values: defaultTestDefinitionFormValues(),
  });
  open.value = true;
}

function openEditDialog(testDefinition: TestDefinition) {
  editingRecord.value = testDefinition;
  resetForm({
    values: formValuesFromTestDefinition(testDefinition),
  });
  open.value = true;
}

function optionFromValue<T extends string>(value: unknown, options: TestLibraryOption<T>[]) {
  return options.find((option) => option.value === value) ?? null;
}

function optionsFromValues<T extends string>(values: unknown, options: TestLibraryOption<T>[]) {
  if (!Array.isArray(values)) {
    return [];
  }

  return options.filter((option) => values.includes(option.value));
}

function singleOptionValue<T extends string>(
  option: TestLibraryOption<T> | TestLibraryOption<T>[] | null
) {
  return Array.isArray(option) ? undefined : option?.value;
}

function multipleOptionValues<T extends string>(
  options: TestLibraryOption<T> | TestLibraryOption<T>[] | null
) {
  return Array.isArray(options) ? options.map((option) => option.value) : [];
}

defineExpose({
  openCreateDialog,
  openEditDialog,
});
</script>
