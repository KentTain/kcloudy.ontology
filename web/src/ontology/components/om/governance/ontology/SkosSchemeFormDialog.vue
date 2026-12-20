<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>{{ isEdit ? "编辑体系" : "新建体系" }}</DialogTitle>
        <DialogDescription>
          SKOS ConceptScheme 写入工作区持久图，用于组织一组相关概念（skos:inScheme）。
        </DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="onSubmit">
        <FormField v-slot="{ componentField }" name="prefLabel" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 显示名</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 客户域" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="description" :validate-on-blur="false">
          <FormItem>
            <FormLabel>描述</FormLabel>
            <FormControl>
              <Textarea
                v-bind="componentField"
                class="min-h-16"
                placeholder="体系的业务含义与使用说明"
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
import { ref } from "vue";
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
  createWorkspaceConceptScheme,
  type SkosStatus,
  updateWorkspaceConceptScheme,
  type WorkspaceConceptScheme,
  type WorkspaceConceptSchemePayload,
} from "@/ontology/api/governance/workspaceSkos";

defineOptions({ name: "SkosSchemeFormDialog" });

const emit = defineEmits<{ saved: [] }>();

const statusOptions = [
  { label: "草稿", value: "DRAFT" },
  { label: "已发布", value: "PUBLISHED" },
];

const open = ref(false);
const saving = ref(false);
const isEdit = ref(false);
const editing = ref<WorkspaceConceptScheme | null>(null);

const schema = z.object({
  prefLabel: z.string().min(1, "显示名必填"),
  description: z.string().optional(),
  status: z.enum(["DRAFT", "PUBLISHED"]),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: { prefLabel: "", description: "", status: "DRAFT" as SkosStatus },
});

function openCreateDialog() {
  isEdit.value = false;
  editing.value = null;
  form.resetForm({ values: { prefLabel: "", description: "", status: "DRAFT" } });
  open.value = true;
}

function openEditDialog(target: WorkspaceConceptScheme) {
  isEdit.value = true;
  editing.value = target;
  form.resetForm({
    values: {
      prefLabel: target.prefLabel,
      description: target.description ?? "",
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
    const payload: WorkspaceConceptSchemePayload = {
      prefLabel: values.prefLabel,
      description: values.description || null,
      status: values.status,
    };
    if (isEdit.value && editing.value) {
      await updateWorkspaceConceptScheme(editing.value.id, {
        ...payload,
        expectedVersion: editing.value.version,
      });
    } else {
      await createWorkspaceConceptScheme(payload);
    }
    toast.success(isEdit.value ? "体系已更新" : "体系已创建");
    open.value = false;
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "保存失败");
  } finally {
    saving.value = false;
  }
});

defineExpose({ openCreateDialog, openEditDialog });
</script>
