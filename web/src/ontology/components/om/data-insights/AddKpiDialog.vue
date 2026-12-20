<template>
  <Dialog :open="open" @update:open="handleOpenUpdate">
    <DialogContent class="sm:max-w-2xl">
      <DialogHeader>
        <DialogTitle>{{ dialogTitle }}</DialogTitle>
        <DialogDescription>{{ dialogDescription }}</DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="submit">
        <div class="grid gap-4 md:grid-cols-2">
          <FormField name="chartType" :validate-on-blur="false">
            <FormItem>
              <FormLabel>
                <span class="text-destructive">*</span>
                <span>选择图表</span>
              </FormLabel>
              <FormControl>
                <Select
                  empty-text="可创建的治理目标类型已全部存在"
                  placeholder="选择图表"
                  trigger-class="w-full"
                  :disabled="isEdit || !availableChartTypes.length"
                  :model-value="values.chartType"
                  :options="chartTypeOptions"
                  :searchable="false"
                  @update:model-value="handleChartType" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField name="metricType" :validate-on-blur="false">
            <FormItem>
              <FormLabel>
                <span class="text-destructive">*</span>
                <span>指标类型</span>
              </FormLabel>
              <FormControl>
                <Select
                  placeholder="选择指标类型"
                  trigger-class="w-full"
                  :disabled="isEdit"
                  :model-value="values.metricType"
                  :options="metricTypeOptions"
                  :searchable="false"
                  @update:model-value="handleMetricType" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField name="displayName" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>显示名称</FormLabel>
              <FormControl>
                <Input :placeholder="displayNamePlaceholder" v-bind="componentField" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField name="targetValue" :validate-on-blur="false">
            <FormItem>
              <FormLabel>
                <span class="text-destructive">*</span>
                <span>目标值</span>
              </FormLabel>
              <FormControl>
                <Input
                  min="0"
                  type="number"
                  :max="values.metricType === KpiTargetType.Percentage ? 100 : undefined"
                  :model-value="targetValueInput"
                  @update:model-value="handleTargetValue" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField name="startDate" :validate-on-blur="false">
            <FormItem>
              <FormLabel>
                <span class="text-destructive">*</span>
                <span>开始日期</span>
              </FormLabel>
              <FormControl>
                <Popover v-model:open="startCalendarOpen">
                  <PopoverTrigger as-child>
                    <Button class="w-full justify-start font-normal" type="button" variant="outline">
                      <CalendarDaysIcon class="size-4 text-muted-foreground" />
                      {{ values.startDate || "选择开始日期" }}
                    </Button>
                  </PopoverTrigger>
                  <PopoverContent align="start" class="w-auto p-0 z-51">
                    <Calendar
                      layout="month-and-year"
                      locale="zh-CN"
                      :default-placeholder="startDateValue"
                      :max-value="endDateValue"
                      :model-value="startDateValue"
                      @update:model-value="updateStartDate" />
                  </PopoverContent>
                </Popover>
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField name="endDate" :validate-on-blur="false">
            <FormItem>
              <FormLabel>
                <span class="text-destructive">*</span>
                <span>结束日期</span>
              </FormLabel>
              <FormControl>
                <Popover v-model:open="endCalendarOpen">
                  <PopoverTrigger as-child>
                    <Button class="w-full justify-start font-normal" type="button" variant="outline">
                      <CalendarDaysIcon class="size-4 text-muted-foreground" />
                      {{ values.endDate || "选择结束日期" }}
                    </Button>
                  </PopoverTrigger>
                  <PopoverContent align="start" class="w-auto p-0 z-51">
                    <Calendar
                      layout="month-and-year"
                      locale="zh-CN"
                      :default-placeholder="endDateValue"
                      :min-value="startDateValue"
                      :model-value="endDateValue"
                      @update:model-value="updateEndDate" />
                  </PopoverContent>
                </Popover>
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>

          <FormField name="description" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem class="md:col-span-2">
              <FormLabel>
                <span class="text-destructive">*</span>
                <span>描述</span>
              </FormLabel>
              <FormControl>
                <Textarea v-bind="componentField" class="min-h-24" placeholder="描述治理目标的目标和适用范围" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
        </div>

        <DialogFooter>
          <Button type="button" variant="outline" @click="handleOpenUpdate(false)">取消</Button>
          <Button type="submit" :disabled="submitting">
            {{ submitButtonText }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { parseDate } from "@internationalized/date";
import { toTypedSchema } from "@vee-validate/zod";
import { CalendarDaysIcon } from "lucide-vue-next";
import type { DateValue } from "reka-ui";
import { useForm } from "vee-validate";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { z } from "zod";
import { Select } from "@/components";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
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
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Textarea } from "@/components/ui/textarea";
import {
  type CreateKpiRequest,
  type Kpi,
  type KpiChartType,
  KpiTargetType,
  metadataClient,
} from "@/ontology/api/om";
import { endOfDateInput, startOfDateInput } from "@/ontology/composables/use-data-insights";
import {
  CHART_TYPE_LABELS,
  createKpiPatch,
  getAvailableKpiChartTypes,
  getDataInsightChartForKpi,
  getKpiChartType,
  getKpiMetricKey,
  kpiDisplayName,
  toKebabCase,
} from "./data-insights-utils";

type KpiFormValues = {
  chartType: KpiChartType;
  description: string;
  displayName: string;
  endDate: string;
  metricType: KpiTargetType;
  startDate: string;
  targetValue: number | string | undefined;
};

const props = defineProps<{
  kpi?: Kpi;
  kpis: Kpi[];
  open: boolean;
}>();

const emit = defineEmits<{
  "update:open": [open: boolean];
  "request-kpis": [];
  saved: [];
}>();

const startCalendarOpen = ref(false);
const endCalendarOpen = ref(false);
const submitting = ref(false);

const isEdit = computed(() => Boolean(props.kpi));
const availableChartTypes = computed(() =>
  isEdit.value
    ? (["description", "owner", "totalAssets", "glossaryTerms"] as const)
    : getAvailableKpiChartTypes(props.kpis)
);
const chartTypeOptions = computed(() =>
  availableChartTypes.value.map((value) => ({
    label: CHART_TYPE_LABELS[value],
    value,
  }))
);
const metricTypeOptions = [
  {
    label: "百分比",
    value: KpiTargetType.Percentage,
  },
  {
    label: "数值",
    value: KpiTargetType.Number,
  },
];
const dialogTitle = computed(() => (isEdit.value ? "编辑治理目标" : "新增治理目标"));
const dialogDescription = computed(() =>
  props.kpi
    ? kpiDisplayName(props.kpi)
    : "创建治理目标：覆盖率为描述/Owner 覆盖百分比；总量为资产或术语登记数。"
);
const displayNamePlaceholder = computed(() => (props.kpi ? kpiDisplayName(props.kpi) : "可选"));
const submitButtonText = computed(() => {
  if (submitting.value) {
    return isEdit.value ? "保存中..." : "创建中...";
  }
  return isEdit.value ? "保存" : "创建治理目标";
});

const requiredNumber = z.preprocess(
  (value) => (value === "" || value === undefined ? undefined : Number(value)),
  z.number().min(0, "目标值必须大于等于 0")
);

const formSchema = toTypedSchema(
  z
    .object({
      chartType: z.enum(["description", "owner", "totalAssets", "glossaryTerms"]),
      description: z.string().trim().min(1, "请输入治理目标描述"),
      displayName: z.string().optional(),
      endDate: z.string().min(1, "请选择结束日期"),
      metricType: z.enum([KpiTargetType.Percentage, KpiTargetType.Number]),
      startDate: z.string().min(1, "请选择开始日期"),
      targetValue: requiredNumber,
    })
    .superRefine((values, ctx) => {
      if (
        values.startDate &&
        values.endDate &&
        endOfDateInput(values.endDate) < startOfDateInput(values.startDate)
      ) {
        ctx.addIssue({
          code: "custom",
          message: "结束日期不能早于开始日期",
          path: ["endDate"],
        });
      }

      if (values.metricType === KpiTargetType.Percentage && Number(values.targetValue) > 100) {
        ctx.addIssue({
          code: "custom",
          message: "百分比目标值不能超过 100",
          path: ["targetValue"],
        });
      }
    })
);

const { handleSubmit, resetForm, setFieldError, setFieldValue, values } = useForm<KpiFormValues>({
  initialValues: defaultFormValues(),
  validationSchema: formSchema,
});

const startDateValue = computed(() => dateStringToValue(values.startDate));
const endDateValue = computed(() => dateStringToValue(values.endDate));
const targetValueInput = computed(() =>
  typeof values.targetValue === "number" || typeof values.targetValue === "string"
    ? values.targetValue
    : ""
);

function defaultFormValues(): KpiFormValues {
  return {
    chartType: availableChartTypes.value[0] ?? "description",
    description: "",
    displayName: "",
    endDate: "",
    metricType: KpiTargetType.Percentage,
    startDate: "",
    targetValue: 80,
  };
}

function formValuesFromKpi(kpi: Kpi): KpiFormValues {
  return {
    chartType: getKpiChartType(kpi),
    description: kpi.description ?? "",
    displayName: kpi.displayName ?? "",
    endDate: toDateInput(kpi.endDate),
    metricType: kpi.metricType ?? KpiTargetType.Percentage,
    startDate: toDateInput(kpi.startDate),
    targetValue: Number(kpi.targetValue ?? 0),
  };
}

function toDateInput(value?: number) {
  return value ? new Date(value).toISOString().slice(0, 10) : "";
}

function dateStringToValue(value?: string) {
  try {
    return value ? parseDate(value) : undefined;
  } catch {
    return undefined;
  }
}

function resetKpiForm(kpi = props.kpi) {
  resetForm({
    values: kpi ? formValuesFromKpi(kpi) : defaultFormValues(),
  });
  submitting.value = false;
}

function handleOpenUpdate(value: boolean) {
  emit("update:open", value);
  if (!value) {
    resetKpiForm();
  }
}

function updateStartDate(value: DateValue | undefined) {
  if (!value) {
    return;
  }

  const nextStart = value.toString();
  setFieldValue("startDate", nextStart);
  if (values.endDate && endOfDateInput(values.endDate) < startOfDateInput(nextStart)) {
    setFieldValue("endDate", "");
  }
  startCalendarOpen.value = false;
}

function updateEndDate(value: DateValue | undefined) {
  if (!value) {
    return;
  }

  const nextEnd = value.toString();
  setFieldValue("endDate", nextEnd);
  if (values.startDate && endOfDateInput(nextEnd) < startOfDateInput(values.startDate)) {
    setFieldValue("startDate", nextEnd);
  }
  endCalendarOpen.value = false;
}

function handleChartType(value: string | number | null) {
  if (isEdit.value) {
    return;
  }
  if (value === "description" || value === "owner") {
    setFieldValue("chartType", value);
  }
}

function handleMetricType(value: string | number | null) {
  if (isEdit.value) {
    return;
  }
  if (value === KpiTargetType.Number || value === KpiTargetType.Percentage) {
    setFieldValue("metricType", value);
  }
}

function handleTargetValue(value: string | number) {
  setFieldValue("targetValue", value === "" ? undefined : Number(value));
}

watch(
  () => [props.open, props.kpi] as const,
  ([open]) => {
    if (!open) {
      return;
    }

    if (!props.kpi) {
      emit("request-kpis");
    }
    resetKpiForm();
  },
  { immediate: true }
);

watch(availableChartTypes, (types) => {
  if (isEdit.value) {
    return;
  }
  if (!values.chartType || !types.includes(values.chartType)) {
    setFieldValue("chartType", types[0] ?? "description");
  }
});

const submit = handleSubmit(async (formValues) => {
  if (props.kpi) {
    await updateKpi(formValues, props.kpi);
    return;
  }

  await createKpi(formValues);
});

async function createKpi(formValues: KpiFormValues) {
  if (!availableChartTypes.value.length) {
    setFieldError("chartType", "可创建的治理目标类型已全部存在");
    return;
  }
  if (!availableChartTypes.value.includes(formValues.chartType)) {
    setFieldError("chartType", "请选择可创建的治理目标类型");
    return;
  }

  submitting.value = true;
  try {
    const displayName =
      formValues.displayName?.trim() ||
      `${CHART_TYPE_LABELS[formValues.chartType]} ${formValues.metricType}`;
    const metricKey = getKpiMetricKey(formValues.chartType);
    const payload: CreateKpiRequest = {
      description: formValues.description.trim(),
      displayName,
      endDate: endOfDateInput(formValues.endDate),
      metric: metricKey,
      metricType: formValues.metricType,
      name: toKebabCase(`${displayName} ${formValues.metricType}`),
      startDate: startOfDateInput(formValues.startDate),
      targetValue: Number(formValues.targetValue),
    };
    // 覆盖率族目标绑系统图表；总量族目标不绑（评估按 metric 键直读快照）
    const chart = getDataInsightChartForKpi(formValues.chartType, formValues.metricType);
    if (chart) {
      payload.dataInsightChart = chart;
    }

    await metadataClient.api.kpi.create(payload);
    toast.success("治理目标已创建");
    emit("update:open", false);
    emit("saved");
    resetKpiForm();
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "治理目标创建失败");
  } finally {
    submitting.value = false;
  }
}

async function updateKpi(formValues: KpiFormValues, kpi: Kpi) {
  submitting.value = true;
  try {
    const patch = createKpiPatch(kpi, {
      description: formValues.description.trim(),
      displayName: formValues.displayName?.trim() ?? "",
      endDate: endOfDateInput(formValues.endDate),
      startDate: startOfDateInput(formValues.startDate),
      targetValue: Number(formValues.targetValue),
    });

    if (!patch.length) {
      emit("update:open", false);
      return;
    }

    await metadataClient.api.kpi.update(kpi.id, patch);
    toast.success("治理目标已更新");
    emit("update:open", false);
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "治理目标更新失败");
  } finally {
    submitting.value = false;
  }
}
</script>
