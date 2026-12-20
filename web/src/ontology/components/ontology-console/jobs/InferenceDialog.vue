<template>
  <Dialog :open="open" @update:open="close">
    <DialogContent class="flex max-h-[85vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-2xl" @interact-outside="(event) => event.preventDefault()">
      <DialogHeader class="shrink-0 border-b px-6 py-5">
        <DialogTitle>提交推理任务</DialogTitle>
        <DialogDescription>
          当前应用：{{ applicationName || "未选择" }}。外部 RDF 输入与物化互斥；物化结果写入应用 -inferred 独立图（先清空再写）。
        </DialogDescription>
      </DialogHeader>
      <form class="flex min-h-0 flex-1 flex-col overflow-hidden" novalidate @submit="submitForm">
        <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-5">
          <FormField name="inferenceLevel" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>推理方案</FormLabel>
              <FormControl>
                <Select v-bind="componentField" :options="levelOptions" v-model="levelValue" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <div class="grid gap-4 sm:grid-cols-2">
            <FormField name="materialize" v-slot="{ value, handleChange }">
              <FormItem>
                <div class="flex items-center gap-3">
                  <Checkbox :model-value="value as boolean" @update:model-value="handleChange" />
                  <FormLabel class="m-0">物化推导结果（写入 -inferred 图）</FormLabel>
                </div>
              </FormItem>
            </FormField>
            <FormField name="maxMaterializedTriples" v-slot="{ componentField }">
              <FormItem>
                <FormLabel>物化上限（1-50000）</FormLabel>
                <FormControl><Input type="number" v-bind="componentField" :disabled="!materializeValue || busy" /></FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
          <FormField name="content" v-slot="{ componentField }" :validate-on-blur="false">
            <FormItem>
              <FormLabel>外部 RDF 内容（可选）</FormLabel>
              <FormControl>
                <Textarea placeholder="粘贴 Turtle/JSON-LD 内容进行外部推理预检（不写入工作区）" :rows="6" v-bind="componentField" :disabled="busy" />
              </FormControl>
              <FormMessage />
              <p class="text-xs text-muted-foreground" v-if="contentValue && materializeValue">外部输入时物化不可用（互斥）。</p>
            </FormItem>
          </FormField>
          <p class="text-sm text-destructive" role="alert" v-if="error">{{ error }}</p>
        </div>
        <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
          <Button type="button" variant="outline" :disabled="busy" @click="close(false)">取消</Button>
          <Button type="submit" :disabled="busy">{{ busy ? "提交中…" : "提交推理任务" }}</Button>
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
  Checkbox,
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
  Select,
  Textarea,
} from "@/components";
import { type OntologyJob, submitInferenceJob } from "@/ontology/api/governance/workspaceJobs";
import {
  useOntologyConfirm,
  useOntologyDraftGuard,
} from "@/ontology/components/ontology-console/use-ontology-workspace";

const props = defineProps<{
  open: boolean;
  applicationName: string;
  onSubmitted?: (job: OntologyJob) => void;
}>();
const emit = defineEmits<{ "update:open": [value: boolean] }>();
const submitting = ref(false);
const error = ref("");
const levelOptions = [
  { label: "RDFS 推理（继承层级）", value: "RDFS" },
  { label: "OWL Lite 推理", value: "OWL_LITE" },
  { label: "不推理（仅显式三元组）", value: "NONE" },
];
const levelValue = ref("RDFS");
const materializeValue = ref(false);
const contentValue = ref("");
const schema = toTypedSchema(
  z.object({
    inferenceLevel: z.enum(["NONE", "RDFS", "OWL_LITE"]),
    maxMaterializedTriples: z.coerce.number().int().min(1).max(50000),
  })
);
const { handleSubmit, resetForm, meta, isSubmitting } = useForm({
  initialValues: { inferenceLevel: "RDFS", maxMaterializedTriples: 5000 },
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
    if (open) {
      levelValue.value = "RDFS";
      materializeValue.value = false;
      contentValue.value = "";
      resetForm({ values: { inferenceLevel: "RDFS", maxMaterializedTriples: 5000 } });
    }
  }
);
const validateAndSubmit = handleSubmit(async (values) => {
  submitting.value = true;
  try {
    const job = await submitInferenceJob({
      inferenceLevel: values.inferenceLevel,
      materialize: materializeValue.value,
      maxMaterializedTriples: values.maxMaterializedTriples,
      content: contentValue.value || null,
    });
    props.onSubmitted?.(job);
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
  if (contentValue.value.trim() && materializeValue.value) {
    error.value = "外部 RDF 输入与物化互斥，请先关闭物化或清空外部内容。";
    return;
  }
  error.value = "";
  await validateAndSubmit();
}
async function close(open: boolean): Promise<void> {
  if (open || busy.value) return;
  if (dirty.value && !(await confirm("放弃推理任务", "未提交的配置将清除。是否继续？"))) return;
  emit("update:open", false);
}
</script>
