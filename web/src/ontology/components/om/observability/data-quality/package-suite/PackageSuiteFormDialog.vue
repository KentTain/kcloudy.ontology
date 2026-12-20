<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { useForm } from "vee-validate";
import { ref, shallowRef, watch } from "vue";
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
import { Textarea } from "@/components/ui/textarea";
import { metadataClient, type TestCase, type TestCaseSelectionFilter } from "@/ontology/api/om";
import DataQualityWorkflowConfig from "@/ontology/components/om/observability/data-quality/DataQualityWorkflowConfig.vue";
import {
  createAndDeployTestSuitePipeline,
  createDefaultWorkflowState,
  type DataQualityWorkflowState,
  validateWorkflow,
} from "@/ontology/components/om/observability/data-quality/data-quality-workflow";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import TestCasePicker from "./TestCasePicker.vue";

type PackageSuiteFormValues = {
  description: string;
  excludeIds: string[];
  includeIds: string[];
  name: string;
  selectAll: boolean;
  selectedTestCases: TestCase[];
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
const userStore = useMetadataUserStore();

const formSchema = toTypedSchema(
  z
    .object({
      description: z.string().max(4000, "描述不能超过 4000 个字符"),
      excludeIds: z.array(z.string()),
      includeIds: z.array(z.string()),
      name: z
        .string()
        .trim()
        .min(1, "请输入包检查组名称")
        .max(256, "包检查组名称不能超过 256 个字符")
        .regex(/^[A-Za-z0-9_.-]+$/, "包检查组名称只能包含字母、数字、下划线、点和短横线"),
      selectAll: z.boolean(),
      selectedTestCases: z.array(z.custom<TestCase>()),
      workflow: z.custom<DataQualityWorkflowState>(),
      workflowExcludeIds: z.array(z.string()),
      workflowIncludeIds: z.array(z.string()),
      workflowSelectAllTestCases: z.boolean(),
      workflowSelectedTestCases: z.array(z.custom<TestCase>()),
    })
    .superRefine((values, context) => {
      if (!values.selectAll && values.includeIds.length === 0) {
        context.addIssue({
          code: "custom",
          message: "请至少选择一个检查项，或启用选择全部匹配结果",
          path: ["includeIds"],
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
      if (
        values.workflow.enabled &&
        !values.workflowSelectAllTestCases &&
        values.workflowIncludeIds.length > 0 &&
        values.workflowSelectedTestCases.length === 0
      ) {
        context.addIssue({
          code: "custom",
          message: "请选择工作流运行的检查项",
          path: ["workflow"],
        });
      }
    })
);

const defaultFormValues = (): PackageSuiteFormValues => ({
  description: "",
  excludeIds: [],
  includeIds: [],
  name: "",
  selectAll: false,
  selectedTestCases: [],
  workflow: createDefaultWorkflowState(false),
  workflowExcludeIds: [],
  workflowIncludeIds: [],
  workflowSelectAllTestCases: true,
  workflowSelectedTestCases: [],
});

const {
  handleSubmit,
  resetForm: resetValidatedForm,
  setFieldValue,
  values: form,
} = useForm<PackageSuiteFormValues>({
  initialValues: defaultFormValues(),
  validationSchema: formSchema,
});
const submitting = ref(false);
const selectedTestCaseMap = shallowRef(new Map<string, TestCase>());
const selectionFilter = ref<TestCaseSelectionFilter>();
const workflowSelectedTestCaseMap = shallowRef(new Map<string, TestCase>());

watch(dialogOpen, (value) => {
  if (!value) {
    resetForm();
  }
});

function setSelectedTestCaseMap(next: Map<string, TestCase>) {
  selectedTestCaseMap.value = next;
  setFieldValue("selectedTestCases", [...next.values()]);
}

function setWorkflowSelectedTestCaseMap(next: Map<string, TestCase>) {
  workflowSelectedTestCaseMap.value = next;
  setFieldValue("workflowSelectedTestCases", [...next.values()]);
}

const submit = handleSubmit(async (formValues) => {
  if (submitting.value) {
    return;
  }

  submitting.value = true;
  try {
    const currentUser =
      userStore.user ?? (await userStore.fetchCurrentUser().catch(() => undefined));
    const suite = await metadataClient.api.dataQuality.createPackageSuite({
      description: formValues.description || undefined,
      name: formValues.name.trim(),
      owners: currentUser?.id ? [{ id: currentUser.id, type: "user" }] : undefined,
    });
    if (!suite.id) {
      throw new Error("包检查组创建成功但缺少 ID，无法绑定检查项");
    }
    await metadataClient.api.dataQuality.addTestCasesToLogicalSuiteBulk(suite.id, {
      excludeIds: formValues.excludeIds,
      filter: selectionFilter.value,
      includeIds: formValues.includeIds,
      selectAll: formValues.selectAll,
    });
    await maybeCreateWorkflow(suite, formValues);
    toast.success("包检查组创建成功");
    dialogOpen.value = false;
    emit("created");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "包检查组创建失败");
  } finally {
    submitting.value = false;
  }
});

async function maybeCreateWorkflow(
  suite: Awaited<ReturnType<typeof metadataClient.api.dataQuality.createPackageSuite>>,
  formValues: PackageSuiteFormValues
) {
  if (!formValues.workflow.enabled) return;
  try {
    const testCases = formValues.workflowSelectAllTestCases
      ? undefined
      : formValues.workflowSelectedTestCases.map((item) => item.name).filter(Boolean);
    const { deployed } = await createAndDeployTestSuitePipeline({
      testCases,
      testSuite: suite,
      workflow: formValues.workflow,
    });
    toast.success(deployed ? "工作流创建并部署成功" : "工作流创建成功，Airflow 不可用时未自动部署");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "包检查组已创建，但工作流创建失败");
  }
}

function resetForm() {
  resetValidatedForm({ values: defaultFormValues() });
  selectedTestCaseMap.value = new Map();
  workflowSelectedTestCaseMap.value = new Map();
  selectionFilter.value = undefined;
}
</script>

<template>
  <Dialog v-model:open="dialogOpen">
    <DialogContent class="flex max-h-[90vh] max-w-4xl flex-col gap-0 p-0 sm:max-w-4xl overflow-hidden">
      <DialogHeader class="shrink-0 border-b px-6 py-5">
        <DialogTitle>添加包检查组</DialogTitle>
        <DialogDescription>创建逻辑检查组，选择要纳入包检查组的检查项，并按需创建运行工作流。</DialogDescription>
      </DialogHeader>

      <form class="flex min-h-0 flex-1 flex-col" @submit.prevent="submit">
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <div class="grid gap-5">
            <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>名称</span>
                </FormLabel>
                <FormControl>
                  <Input v-bind="componentField" placeholder="例如 critical_data_quality_suite" />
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

            <FormField name="includeIds" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormLabel>
                  <span class="text-destructive">*</span>
                  <span>选择检查项</span>
                </FormLabel>
                <FormControl>
                  <TestCasePicker
                    :exclude-ids="form.excludeIds"
                    :include-ids="value"
                    :select-all="form.selectAll"
                    :selected-test-case-map="selectedTestCaseMap"
                    @update:exclude-ids="(value) => setFieldValue('excludeIds', value)"
                    @update:include-ids="(value) => handleChange(value)"
                    @update:select-all="(value) => setFieldValue('selectAll', value)"
                    @update:selection-filter="(value) => (selectionFilter = value)"
                    @update:selected-test-case-map="setSelectedTestCaseMap" />
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>

            <FormField name="workflow" v-slot="{ handleChange, value }" :validate-on-blur="false">
              <FormItem>
                <FormControl>
                  <DataQualityWorkflowConfig
                    title="新建工作流"
                    :exclude-ids="form.workflowExcludeIds"
                    :include-ids="form.workflowIncludeIds"
                    :model-value="value"
                    :select-all-test-cases="form.workflowSelectAllTestCases"
                    :selected-test-case-map="workflowSelectedTestCaseMap"
                    @update:exclude-ids="(value) => setFieldValue('workflowExcludeIds', value)"
                    @update:include-ids="(value) => setFieldValue('workflowIncludeIds', value)"
                    @update:model-value="(next) => handleChange(next)"
                    @update:select-all-test-cases="(value) => setFieldValue('workflowSelectAllTestCases', value)"
                    @update:selected-test-case-map="setWorkflowSelectedTestCaseMap" />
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
