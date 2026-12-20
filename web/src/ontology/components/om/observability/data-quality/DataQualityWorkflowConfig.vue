<script lang="ts" setup>
import { computed } from "vue";
import { Select } from "@/components";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Switch } from "@/components/ui/switch";
import type { TestCase } from "@/ontology/api/om";
import {
  type DataQualityWorkflowState,
  describeCron,
  getCronFromWorkflow,
  normalizeWorkflowCronState,
  type SchedulePeriod,
  validateCron,
} from "./data-quality-workflow";
import TestCasePicker from "./package-suite/TestCasePicker.vue";

const props = withDefaults(
  defineProps<{
    modelValue: DataQualityWorkflowState;
    allowTestCaseScope?: boolean;
    canCreate?: boolean;
    disabledReason?: string;
    excludeIds?: string[];
    includeIds?: string[];
    selectAllTestCases?: boolean;
    selectedTestCaseMap?: Map<string, TestCase>;
    testCaseEntityLink?: string;
    testCaseSuiteId?: string;
    title?: string;
  }>(),
  {
    allowTestCaseScope: false,
    canCreate: true,
    disabledReason: "",
    excludeIds: () => [],
    includeIds: () => [],
    selectAllTestCases: true,
    title: "新建工作流",
  }
);

const emit = defineEmits<{
  "update:modelValue": [value: DataQualityWorkflowState];
  "update:excludeIds": [value: string[]];
  "update:includeIds": [value: string[]];
  "update:selectAllTestCases": [value: boolean];
  "update:selectedTestCaseMap": [value: Map<string, TestCase>];
  "update:selectedTestCases": [value: TestCase[]];
}>();

const periodOptions = [
  { label: "小时", value: "hour" },
  { label: "日", value: "day" },
  { label: "周", value: "week" },
  { label: "月", value: "month" },
  { label: "自定义", value: "custom" },
] satisfies Array<{ label: string; value: SchedulePeriod }>;

const weekOptions = [
  { label: "日", name: "周日", value: "0" },
  { label: "一", name: "周一", value: "1" },
  { label: "二", name: "周二", value: "2" },
  { label: "三", name: "周三", value: "3" },
  { label: "四", name: "周四", value: "4" },
  { label: "五", name: "周五", value: "5" },
  { label: "六", name: "周六", value: "6" },
];

const dayInMonthOptions = Array.from({ length: 31 }, (_, index) => ({
  label: String(index + 1),
  value: String(index + 1),
}));
const minuteOptions = rangeOptions(60);
const hourOptions = rangeOptions(24);

const currentCron = computed(() => getCronFromWorkflow(props.modelValue).trim());
const cronPreview = computed(() => describeCron(currentCron.value));
const cronError = computed(() =>
  props.modelValue.enabled && props.modelValue.selectedPeriod === "custom"
    ? validateCron(currentCron.value)
    : ""
);

function rangeOptions(size: number) {
  return Array.from({ length: size }, (_, value) => ({
    label: `0${value}`.slice(-2),
    value: String(value),
  }));
}

function update(values: Partial<DataQualityWorkflowState>) {
  const next = normalizeWorkflowCronState(props.modelValue, values);
  emit("update:modelValue", next);
}
</script>

<template>
  <section class="grid gap-4 rounded-md border p-4">
    <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
      <div class="min-w-0 space-y-1">
        <h3 class="text-sm font-semibold">{{ title }}</h3>
        <p class="text-xs leading-5 text-muted-foreground">创建 TestSuite 类型 ingestion 采集任务，并按调度运行检查项。</p>
      </div>
      <div class="flex shrink-0 items-center gap-2">
        <Switch :disabled="!canCreate" :model-value="modelValue.enabled" @update:model-value="(value: boolean) => update({ enabled: value })" />
        <span class="text-sm font-medium">是否新建工作流</span>
      </div>
    </div>

    <p class="rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground" v-if="!canCreate && disabledReason">
      {{ disabledReason }}
    </p>
    <div class="grid gap-4" v-if="modelValue.enabled && canCreate">
      <div class="grid gap-2">
        <Label for="dq-pipeline-name">工作流名称</Label>
        <Input
          id="dq-pipeline-name"
          placeholder="为空时自动生成"
          :model-value="modelValue.pipelineName"
          @update:model-value="(value) => update({ pipelineName: String(value) })" />
      </div>

      <div class="grid gap-3 rounded-md border border-dashed p-3" v-if="allowTestCaseScope">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p class="text-sm font-medium">运行范围</p>
            <p class="text-xs text-muted-foreground">默认运行当前检查组中的全部检查项，可手动选择部分检查项。</p>
          </div>
          <div class="flex items-center gap-2">
            <Switch :model-value="selectAllTestCases" @update:model-value="(value: boolean) => emit('update:selectAllTestCases', value)" />
            <span class="text-sm">选择全部检查项</span>
          </div>
        </div>
        <TestCasePicker
          hide-select-all-matching
          v-if="!selectAllTestCases"
          :entity-link="testCaseEntityLink"
          :exclude-ids="excludeIds"
          :include-ids="includeIds"
          :select-all="false"
          :selected-test-case-map="selectedTestCaseMap"
          :test-suite-id="testCaseSuiteId"
          @update:exclude-ids="(value) => emit('update:excludeIds', value)"
          @update:include-ids="(value) => emit('update:includeIds', value)"
          @update:select-all="(value) => emit('update:selectAllTestCases', value)"
          @update:selected-test-case-map="(value) => emit('update:selectedTestCaseMap', value)"
          @update:selected-test-cases="(value) => emit('update:selectedTestCases', value)" />
      </div>

      <div class="grid gap-4 rounded-md border bg-muted/20 p-4">
        <div class="grid gap-4 md:grid-cols-3">
          <div class="grid gap-2">
            <Label for="dq-schedule-period">每个</Label>
            <Select
              id="dq-schedule-period"
              trigger-class="h-9 w-full"
              :model-value="modelValue.selectedPeriod"
              :options="periodOptions"
              :searchable="false"
              @update:model-value="(value) => update({ selectedPeriod: value as SchedulePeriod })" />
          </div>

          <div class="grid gap-2" v-if="['day', 'week', 'month'].includes(modelValue.selectedPeriod)">
            <Label for="dq-schedule-hour">小时</Label>
            <Select
              id="dq-schedule-hour"
              trigger-class="h-9 w-full"
              :model-value="modelValue.hour"
              :options="hourOptions"
              :searchable="false"
              @update:model-value="(value) => update({ hour: String(value) })" />
          </div>

          <div class="grid gap-2" v-if="['hour', 'day', 'week', 'month'].includes(modelValue.selectedPeriod)">
            <Label for="dq-schedule-minute">分钟</Label>
            <Select
              id="dq-schedule-minute"
              trigger-class="h-9 w-full"
              :model-value="modelValue.min"
              :options="minuteOptions"
              :searchable="false"
              @update:model-value="(value) => update({ min: String(value) })" />
          </div>
        </div>

        <div class="grid gap-2" v-if="modelValue.selectedPeriod === 'week'">
          <Label>日</Label>
          <RadioGroup class="flex items-center gap-2" :model-value="modelValue.dow" @update:model-value="(value) => update({ dow: String(value) })">
            <label
              v-for="option in weekOptions"
              :key="option.value"
              :class="[
                'flex h-9 w-10 cursor-pointer items-center justify-center rounded-md border text-sm font-medium transition-colors',
                modelValue.dow === option.value ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-background hover:bg-muted',
              ]"
              :for="`dq-week-day-${option.value}`"
              :title="option.name">
              <RadioGroupItem class="sr-only" :id="`dq-week-day-${option.value}`" :value="option.value" />
              {{ option.label }}
            </label>
          </RadioGroup>
        </div>

        <div class="grid gap-2" v-if="modelValue.selectedPeriod === 'month'">
          <Label>日期</Label>
          <RadioGroup
            class="grid grid-cols-7 gap-2 sm:grid-cols-10"
            :model-value="modelValue.dom"
            @update:model-value="(value) => update({ dom: String(value) })">
            <label
              v-for="option in dayInMonthOptions"
              :key="option.value"
              :class="[
                'flex h-9 cursor-pointer items-center justify-center rounded-md border text-sm font-medium transition-colors',
                modelValue.dom === option.value ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-background hover:bg-muted',
              ]"
              :for="`dq-month-day-${option.value}`">
              <RadioGroupItem class="sr-only" :id="`dq-month-day-${option.value}`" :value="option.value" />
              {{ option.label }}
            </label>
          </RadioGroup>
        </div>

        <div class="grid gap-2" v-if="modelValue.selectedPeriod === 'custom'">
          <Label for="dq-custom-cron">
            <span class="text-destructive">*</span>
            <span>Cron</span>
          </Label>
          <Input id="dq-custom-cron" placeholder="0 0 * * *" :model-value="modelValue.cron" @update:model-value="(value) => update({ cron: String(value) })" />
          <p class="text-xs text-destructive" v-if="cronError">{{ cronError }}</p>
        </div>

        <p class="text-sm text-muted-foreground" v-if="cronPreview">{{ cronPreview }}</p>
      </div>

      <div class="grid gap-3 md:grid-cols-2">
        <label class="flex items-center gap-2 rounded-md border p-3">
          <Switch :model-value="modelValue.enableDebugLog" @update:model-value="(value: boolean) => update({ enableDebugLog: value })" />
          <span class="text-sm font-medium">启用调试日志</span>
        </label>
        <label class="flex items-center gap-2 rounded-md border p-3">
          <Switch :model-value="modelValue.raiseOnError" @update:model-value="(value: boolean) => update({ raiseOnError: value })" />
          <span class="text-sm font-medium">错时提示</span>
        </label>
      </div>
    </div>
  </section>
</template>
