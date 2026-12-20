<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>{{ isEdit ? "编辑概念" : "新建概念" }}</DialogTitle>
        <DialogDescription>
          SKOS Concept 写入工作区持久图，归属体系（skos:inScheme），上级/下级构成层级。
        </DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="onSubmit">
        <FormField v-slot="{ componentField }" name="prefLabel" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 显示名</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 客户" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="altLabel" :validate-on-blur="false">
          <FormItem>
            <FormLabel>别名</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="多个别名用逗号分隔，例如 Customer, 用户" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="definition" :validate-on-blur="false">
          <FormItem>
            <FormLabel>定义</FormLabel>
            <FormControl>
              <Textarea
                v-bind="componentField"
                class="min-h-16"
                placeholder="概念的业务定义，多条定义按行分隔"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="scheme" :validate-on-blur="false">
          <FormItem>
            <FormLabel>所属体系</FormLabel>
            <FormControl>
              <UniversalSelect
                v-model="selectedScheme"
                clearable
                label-key="prefLabel"
                value-key="id"
                empty-text="暂无体系，请先创建体系"
                placeholder="选择所属体系"
                :options="schemeOptions"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="broader" :validate-on-blur="false">
          <FormItem>
            <FormLabel>上级概念</FormLabel>
            <FormControl>
              <UniversalSelect
                v-model="selectedBroader"
                multiple
                clearable
                label-key="prefLabel"
                value-key="id"
                empty-text="暂无可选概念"
                placeholder="选择上级概念（可多选）"
                :options="availableConceptOptions"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="narrower" :validate-on-blur="false">
          <FormItem>
            <FormLabel>下级概念</FormLabel>
            <FormControl>
              <UniversalSelect
                v-model="selectedNarrower"
                multiple
                clearable
                label-key="prefLabel"
                value-key="id"
                empty-text="暂无可选概念"
                placeholder="选择下级概念（可多选）"
                :options="availableConceptOptions"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField
          v-slot="{ componentField }: { componentField: ComponentFieldBindingObject<any> & { value?: any } }"
          name="status"
          :validate-on-blur="false">
          <FormItem>
            <FormLabel>状态</FormLabel>
            <FormControl>
              <UniversalSelect
                :model-value="statusOptions.find((option) => option.value === componentField.value)"
                :options="statusOptions"
                :disabled="saving"
                @update:model-value="componentField.onChange($event?.value ?? 'DRAFT')" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <DialogFooter>
          <Button type="button" variant="outline" :disabled="saving" @click="close">取消</Button>
          <Button type="submit" :disabled="saving">
            <Loader2Icon v-if="saving" class="size-4 animate-spin" />
            保存
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { toTypedSchema } from "@vee-validate/zod";
import { Loader2Icon } from "lucide-vue-next";
import { type ComponentFieldBindingObject, useForm } from "vee-validate";
import { computed, ref } from "vue";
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
import { Textarea } from "@/components/ui/textarea";
import {
  createWorkspaceConcept,
  type SkosStatus,
  updateWorkspaceConcept,
  type WorkspaceConcept,
  type WorkspaceConceptPayload,
  type WorkspaceConceptScheme,
} from "@/ontology/api/governance/workspaceSkos";

defineOptions({ name: "SkosConceptFormDialog" });

const emit = defineEmits<{ saved: [] }>();

const props = defineProps<{
  /** 体系选项（供所属体系下拉），面板传入已加载列表 */
  schemeOptions: WorkspaceConceptScheme[];
  /** 概念选项（供上级/下级下拉），面板传入已加载列表 */
  conceptOptions: WorkspaceConcept[];
}>();

const statusOptions = [
  { label: "草稿", value: "DRAFT" },
  { label: "已发布", value: "PUBLISHED" },
];

const open = ref(false);
const saving = ref(false);
const isEdit = ref(false);
const editing = ref<WorkspaceConcept | null>(null);
const selectedScheme = ref<WorkspaceConceptScheme | null>(null);
const selectedBroader = ref<WorkspaceConcept[]>([]);
const selectedNarrower = ref<WorkspaceConcept[]>([]);

const schema = z.object({
  prefLabel: z.string().min(1, "显示名必填"),
  altLabel: z.string().optional(),
  definition: z.string().optional(),
  status: z.enum(["DRAFT", "PUBLISHED"]),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: { prefLabel: "", altLabel: "", definition: "", status: "DRAFT" as SkosStatus },
});

const availableConceptOptions = computed(() =>
  props.conceptOptions.filter((item) => item.id !== editing.value?.id)
);

function openCreateDialog() {
  isEdit.value = false;
  editing.value = null;
  selectedScheme.value = null;
  selectedBroader.value = [];
  selectedNarrower.value = [];
  form.resetForm({ values: { prefLabel: "", altLabel: "", definition: "", status: "DRAFT" } });
  open.value = true;
}

function openEditDialog(target: WorkspaceConcept) {
  isEdit.value = true;
  editing.value = target;
  selectedScheme.value = props.schemeOptions.find((item) => item.id === target.scheme) ?? null;
  selectedBroader.value = props.conceptOptions.filter((item) => target.broader.includes(item.id));
  selectedNarrower.value = props.conceptOptions.filter((item) => target.narrower.includes(item.id));
  form.resetForm({
    values: {
      prefLabel: target.prefLabel,
      altLabel: target.altLabel.join(", "),
      definition: target.definition.join("\n"),
      status: target.status,
    },
  });
  open.value = true;
}

function close() {
  open.value = false;
}

function handleOpenChange(value: boolean) {
  if (!value) {
    close();
  }
}

const onSubmit = form.handleSubmit(async (values) => {
  saving.value = true;
  try {
    const payload: WorkspaceConceptPayload = {
      prefLabel: values.prefLabel,
      altLabel: splitList(values.altLabel, ","),
      definition: splitList(values.definition, "\n"),
      scheme: selectedScheme.value?.id ?? null,
      broader: selectedBroader.value.map((item) => item.id),
      narrower: selectedNarrower.value.map((item) => item.id),
      status: values.status,
    };
    if (isEdit.value && editing.value) {
      await updateWorkspaceConcept(editing.value.id, {
        ...payload,
        expectedVersion: editing.value.version,
      });
    } else {
      await createWorkspaceConcept(payload);
    }
    toast.success(isEdit.value ? "概念已更新" : "概念已创建");
    open.value = false;
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存失败");
  } finally {
    saving.value = false;
  }
});

function splitList(raw: string | undefined, separator: string): string[] {
  if (!raw) {
    return [];
  }
  return raw
    .split(separator)
    .map((item) => item.trim())
    .filter(Boolean);
}

defineExpose({ openCreateDialog, openEditDialog });
</script>
