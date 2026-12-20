<template>
  <Dialog :open="open" @update:open="close">
    <DialogContent class="flex max-h-[85vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-xl" @interact-outside="(event) => event.preventDefault()">
      <DialogHeader class="shrink-0 border-b px-6 py-5">
        <DialogTitle>手工创建实例</DialogTitle>
        <DialogDescription>当前应用：{{ applicationName || "未选择" }}。目标类必填，属性须为 JSON 对象。</DialogDescription>
      </DialogHeader>
      <form class="flex min-h-0 flex-1 flex-col overflow-hidden" novalidate @submit="submitForm">
        <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-5">
          <FormField name="class" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>目标类 <span class="text-destructive">*</span></FormLabel>
              <FormControl>
                <UniversalSelect
                  label-key="label"
                  value-key="value"
                  :disabled="submitting || !classOptions.length"
                  :model-value="classOptions.find((option) => option.value === componentField.modelValue) ?? null"
                  :options="classOptions"
                  placeholder="选择目标本体类"
                  @update:model-value="componentField.onChange(selectOptionValue($event))"
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField name="businessKey" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>业务键</FormLabel>
              <FormControl><Input placeholder="可选；命中已存在实例时将冲突" v-bind="componentField" :disabled="submitting" /></FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField name="name" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>实例名称</FormLabel>
              <FormControl><Input placeholder="可选；缺省取业务键" v-bind="componentField" :disabled="submitting" /></FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField name="sourceSystem" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>来源系统</FormLabel>
              <FormControl><Input placeholder="可选" v-bind="componentField" :disabled="submitting" /></FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField name="propertiesText" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>属性 JSON 对象</FormLabel>
              <FormControl>
                <Textarea placeholder='例如 {"level": "VIP", "active": true}' :rows="6" v-bind="componentField" :disabled="submitting" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <p class="text-sm text-destructive" role="alert" v-if="error">{{ error }}</p>
        </div>
        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="submitting" @click="close(false)">取消</Button>
          <Button type="submit" :disabled="submitting">{{ submitting ? "提交中…" : "创建实例" }}</Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>
<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { useForm } from "vee-validate";
import { computed, ref, watch } from "vue";
import * as z from "zod";

import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
  Input,
  Textarea,
  UniversalSelect,
} from "@/components";
import {
  useOntologyConfirm,
  useOntologyDraftGuard,
} from "@/ontology/components/ontology-console/use-ontology-workspace";

const props = defineProps<{
  open: boolean;
  applicationName: string;
  classOptions: { label: string; value: string }[];
  onSubmit: (payload: Record<string, unknown>) => Promise<void>;
}>();

/** UniversalSelect 选中项取值（模板内联 TS 断言 vue-tsc 解析失败，收进脚本） */
function selectOptionValue(value: unknown): string {
  if (Array.isArray(value)) value = value[0];
  return (value as { value?: string } | null | undefined)?.value ?? "";
}
const emit = defineEmits<{ "update:open": [value: boolean] }>();
const submitting = ref(false);
const error = ref("");
const schema = toTypedSchema(
  z.object({
    businessKey: z.string().trim(),
    class: z.string().min(1, "请选择目标本体类"),
    name: z.string().trim(),
    propertiesText: z
      .string()
      .trim()
      .refine(
        (value) => {
          if (!value) return true;
          try {
            const parsed: unknown = JSON.parse(value);
            return typeof parsed === "object" && parsed !== null && !Array.isArray(parsed);
          } catch {
            return false;
          }
        },
        { message: "属性须为合法 JSON 对象" }
      ),
    sourceSystem: z.string().trim(),
  })
);
const { handleSubmit, resetForm, meta, isSubmitting } = useForm({
  initialValues: { businessKey: "", class: "", name: "", propertiesText: "", sourceSystem: "" },
  validationSchema: schema,
});
const dirty = computed(() => props.open && meta.value.dirty);
const busy = computed(() => submitting.value || isSubmitting.value);
const confirm = useOntologyConfirm();
useOntologyDraftGuard(dirty, busy);
watch(
  () => props.open,
  (open) => {
    error.value = "";
    if (open)
      resetForm({
        values: { businessKey: "", class: "", name: "", propertiesText: "", sourceSystem: "" },
      });
  }
);
const validateAndSubmit = handleSubmit(async (values) => {
  submitting.value = true;
  try {
    await props.onSubmit({
      businessKey: values.businessKey || null,
      class: values.class,
      name: values.name || null,
      properties: values.propertiesText
        ? (JSON.parse(values.propertiesText) as Record<string, unknown>)
        : {},
      sourceSystem: values.sourceSystem || null,
    });
    emit("update:open", false);
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause);
  } finally {
    submitting.value = false;
  }
});
async function submitForm(event: Event): Promise<void> {
  event.preventDefault();
  if (busy.value || !props.open) return;
  error.value = "";
  await validateAndSubmit();
}
async function close(open: boolean): Promise<void> {
  if (open || busy.value) return;
  if (dirty.value && !(await confirm("放弃创建实例", "未提交的输入将清除。是否继续？"))) return;
  emit("update:open", false);
}
</script>
