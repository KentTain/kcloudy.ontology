<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { useForm } from "vee-validate";
import { watch } from "vue";
import * as z from "zod";

import { Select } from "@/components";
import { FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Switch } from "@/components/ui/switch";

type ScheduleMode = "on-demand" | "schedule";
type SchedulePeriod = "custom" | "day" | "hour" | "month" | "week";

interface SelectOption {
  label: string;
  name?: string;
  value: string;
}

interface ScheduleState {
  cron?: string;
  dom: string;
  dow: string;
  hour: string;
  min: string;
  selectedPeriod: SchedulePeriod;
}

interface ScheduleValues {
  raiseOnError: boolean;
  retries: number;
}

const props = defineProps<{
  cronPreview: string;
  dayInMonthOptions: SelectOption[];
  hourOptions: SelectOption[];
  minuteOptions: SelectOption[];
  modelValue: ScheduleValues;
  periodOptions: SelectOption[];
  scheduleError: string;
  scheduleMode: ScheduleMode;
  scheduleState: ScheduleState;
  schedulerModes: Array<{
    description: string;
    title: string;
    value: ScheduleMode;
  }>;
  saving: boolean;
  showCustomCron: boolean;
  showHourSelect: boolean;
  showMinuteSelect: boolean;
  showMonthSelect: boolean;
  showWeekSelect: boolean;
  weekOptions: SelectOption[];
}>();

const emit = defineEmits<{
  "update:modelValue": [value: ScheduleValues];
  updateMode: [value: ScheduleMode];
  updateScheduleState: [value: Partial<ScheduleState>];
}>();

const formSchema = toTypedSchema(
  z.object({
    raiseOnError: z.boolean(),
    retries: z.coerce.number().int("请输入整数").min(0, "重试次数不能小于 0"),
  })
);

const { resetForm, validate, values } = useForm<ScheduleValues>({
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
      raiseOnError: value.raiseOnError === true,
      retries: Number(value.retries ?? 0),
    });
  },
  { deep: true }
);

async function validateForm() {
  const result = await validate();
  return result.valid;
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
  Input,
  RadioGroup,
  RadioGroupItem,
  Switch,
  values,
  validateForm,
];
</script>

<template>
  <div class="grid gap-5">
    <RadioGroup
      class="grid gap-3 md:grid-cols-2"
      :disabled="saving"
      :model-value="scheduleMode"
      @update:model-value="(value) => emit('updateMode', value as ScheduleMode)">
      <label
        v-for="option in schedulerModes"
        :key="option.value"
        :class="[
          'flex min-h-18 cursor-pointer items-start gap-3 rounded-md border p-3 transition-colors',
          scheduleMode === option.value ? 'border-primary/60 bg-primary/5 shadow-xs' : 'border-border bg-background hover:bg-muted/40',
          saving ? 'cursor-not-allowed opacity-60' : '',
        ]"
        :for="`agent-schedule-mode-${option.value}`">
        <RadioGroupItem class="mt-1" :disabled="saving" :id="`agent-schedule-mode-${option.value}`" :value="option.value" />
        <span class="min-w-0 flex-1">
          <span class="block text-sm font-medium">{{ option.title }}</span>
          <span class="mt-1 block text-xs leading-5 text-muted-foreground">{{ option.description }}</span>
        </span>
      </label>
    </RadioGroup>

    <div class="grid gap-4 rounded-md border bg-muted/20 p-4" v-if="scheduleMode === 'schedule'">
      <div class="grid gap-4 md:grid-cols-3">
        <FormField name="selectedPeriod" v-slot="{}" :validate-on-blur="false">
          <FormItem>
            <FormLabel>每个</FormLabel>
            <FormControl>
              <Select
                trigger-class="h-9 w-full"
                :disabled="saving"
                :model-value="scheduleState.selectedPeriod"
                :options="periodOptions"
                :searchable="false"
                @update:model-value="(value) => emit('updateScheduleState', { selectedPeriod: value as SchedulePeriod })" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField name="hour" v-if="showHourSelect" v-slot="{}" :validate-on-blur="false">
          <FormItem>
            <FormLabel>小时</FormLabel>
            <FormControl>
              <Select
                trigger-class="h-9 w-full"
                :disabled="saving"
                :model-value="scheduleState.hour"
                :options="hourOptions"
                :searchable="false"
                @update:model-value="(value) => emit('updateScheduleState', { hour: String(value) })" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField name="minute" v-if="showMinuteSelect" v-slot="{}" :validate-on-blur="false">
          <FormItem>
            <FormLabel>分钟</FormLabel>
            <FormControl>
              <Select
                trigger-class="h-9 w-full"
                :disabled="saving"
                :model-value="scheduleState.min"
                :options="minuteOptions"
                :searchable="false"
                @update:model-value="(value) => emit('updateScheduleState', { min: String(value) })" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>
      </div>

      <FormField name="dow" v-if="showWeekSelect" v-slot="{}" :validate-on-blur="false">
        <FormItem>
          <FormControl>
            <RadioGroup
              class="flex items-center gap-2"
              :disabled="saving"
              :model-value="scheduleState.dow"
              @update:model-value="(value) => emit('updateScheduleState', { dow: String(value) })">
              <label
                v-for="option in weekOptions"
                :key="option.value"
                :class="[
                  'flex h-9 w-10 cursor-pointer items-center justify-center rounded-md border text-sm font-medium transition-colors',
                  scheduleState.dow === option.value ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-background hover:bg-muted',
                  saving ? 'cursor-not-allowed opacity-60' : '',
                ]"
                :for="`agent-week-day-${option.value}`"
                :title="option.name">
                <RadioGroupItem class="sr-only" :disabled="saving" :id="`agent-week-day-${option.value}`" :value="option.value" />
                {{ option.label }}
              </label>
            </RadioGroup>
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>

      <FormField name="dom" v-if="showMonthSelect" v-slot="{}" :validate-on-blur="false">
        <FormItem>
          <FormControl>
            <RadioGroup
              class="grid grid-cols-7 gap-2 sm:grid-cols-10"
              :disabled="saving"
              :model-value="scheduleState.dom"
              @update:model-value="(value) => emit('updateScheduleState', { dom: String(value) })">
              <label
                v-for="option in dayInMonthOptions"
                :key="option.value"
                :class="[
                  'flex h-9 cursor-pointer items-center justify-center rounded-md border text-sm font-medium transition-colors',
                  scheduleState.dom === option.value ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-background hover:bg-muted',
                  saving ? 'cursor-not-allowed opacity-60' : '',
                ]"
                :for="`agent-month-day-${option.value}`">
                <RadioGroupItem class="sr-only" :disabled="saving" :id="`agent-month-day-${option.value}`" :value="option.value" />
                {{ option.label }}
              </label>
            </RadioGroup>
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>

      <FormField name="cron" v-if="showCustomCron" v-slot="{}" :validate-on-blur="false">
        <FormItem>
          <FormLabel><span class="text-destructive">*</span><span>Cron</span></FormLabel>
          <FormControl>
            <Input
              placeholder="0 0 * * *"
              :disabled="saving"
              :model-value="scheduleState.cron ?? ''"
              @update:model-value="(value) => emit('updateScheduleState', { cron: String(value) })" />
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>
      <p class="text-sm text-muted-foreground" v-if="cronPreview">{{ cronPreview }}</p>
    </div>

    <div class="grid gap-4 md:grid-cols-2">
      <FormField name="retries" v-slot="{ componentField }" :validate-on-blur="false">
        <FormItem>
          <FormLabel>重试次数</FormLabel>
          <FormControl>
            <Input v-bind="componentField" min="0" type="number" :disabled="saving" />
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>

      <FormField name="raiseOnError" v-slot="{ value, handleChange }" :validate-on-blur="false">
        <FormItem>
          <FormLabel>遇错终止</FormLabel>
          <FormControl>
            <div class="flex h-9 items-center gap-2">
              <Switch :disabled="saving" :model-value="value === true" @update:model-value="(checked) => handleChange(checked === true)" />
              <span class="text-sm text-muted-foreground">错误时抛出异常</span>
            </div>
          </FormControl>
          <FormMessage />
        </FormItem>
      </FormField>
    </div>
    <p class="text-sm text-destructive" v-if="scheduleError">{{ scheduleError }}</p>
  </div>
</template>
