<template>
  <Dialog :open="open" @update:open="close">
    <DialogContent class="flex max-h-[85vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-xl" @interact-outside="(event) => event.preventDefault()">
      <DialogHeader class="shrink-0 border-b px-6 py-5">
        <DialogTitle>从底座资产创建实例</DialogTitle>
        <DialogDescription>
          当前应用：{{ applicationName || "未选择" }}。以表 FQN 为业务键复制表的描述与负责人，不读取业务数据库行。
        </DialogDescription>
      </DialogHeader>
      <form class="flex min-h-0 flex-1 flex-col overflow-hidden" novalidate @submit="submitForm">
        <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-5">
          <FormField name="tableFqn" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>数据表 <span class="text-destructive">*</span></FormLabel>
              <FormControl>
                <UniversalSelect
                  label-key="label"
                  value-key="value"
                  :disabled="submitting || tablesLoading || !tableOptions.length"
                  :loading="tablesLoading"
                  :model-value="tableOptions.find((option) => option.value === componentField.modelValue) ?? null"
                  :options="tableOptions"
                  placeholder="选择数据表"
                  @update:model-value="componentField.onChange(selectOptionValue($event))"
                />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField name="class" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>目标本体类 <span class="text-destructive">*</span></FormLabel>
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
          <p class="text-sm text-destructive" role="alert" v-if="error">{{ error }}</p>
        </div>
        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="submitting" @click="close(false)">取消</Button>
          <Button type="submit" :disabled="submitting">{{ submitting ? "提交中…" : "创建资产实例" }}</Button>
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
  tableOptions: { label: string; value: string }[];
  tablesLoading: boolean;
  onSubmit: (payload: { class: string; tableFqn: string }) => Promise<void>;
}>();
const emit = defineEmits<{ "update:open": [value: boolean] }>();
const submitting = ref(false);
const error = ref("");

/** UniversalSelect 选中项取值（模板内联 TS 断言 vue-tsc 解析失败，收进脚本） */
function selectOptionValue(value: unknown): string {
  if (Array.isArray(value)) value = value[0];
  return (value as { value?: string } | null | undefined)?.value ?? "";
}

const schema = toTypedSchema(
  z.object({
    class: z.string().min(1, "请选择目标本体类"),
    tableFqn: z.string().min(1, "请选择数据表"),
  })
);
const { handleSubmit, resetForm, meta, isSubmitting } = useForm({
  initialValues: { class: "", tableFqn: "" },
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
    if (open) resetForm({ values: { class: "", tableFqn: "" } });
  }
);
const validateAndSubmit = handleSubmit(async (values) => {
  submitting.value = true;
  try {
    await props.onSubmit({ class: values.class, tableFqn: values.tableFqn });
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
  if (dirty.value && !(await confirm("放弃创建资产实例", "未提交的选择将清除。是否继续？"))) return;
  emit("update:open", false);
}
</script>
