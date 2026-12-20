<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>{{ isEdit ? "编辑类" : "新建类" }}</DialogTitle>
        <DialogDescription>
          OWL 类写入工作区持久图，父类可多选形成继承层级（rdfs:subClassOf）。
        </DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="onSubmit">
        <FormField v-slot="{ componentField }" name="name" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 名称</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 Customer" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="label" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 显示名</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 客户" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="comment" :validate-on-blur="false">
          <FormItem>
            <FormLabel>注释</FormLabel>
            <FormControl>
              <Textarea
                v-bind="componentField"
                class="min-h-16"
                placeholder="类的业务含义与使用说明"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="parentClass" :validate-on-blur="false">
          <FormItem>
            <FormLabel>父类</FormLabel>
            <FormControl>
              <UniversalSelect
                v-model="selectedParents"
                multiple
                clearable
                label-key="label"
                value-key="id"
                empty-text="暂无可选类"
                placeholder="选择父类（可多选）"
                :options="parentOptions"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="glossaryTerms">
          <FormItem>
            <FormLabel>业务术语</FormLabel>
            <FormControl>
              <GlossaryTermPicker
                empty-text="暂无可选术语"
                placeholder="绑定业务术语（可多选）"
                :disabled="saving"
                v-model="selectedTerms" />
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
import { useForm } from "vee-validate";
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
  createWorkspaceClass,
  updateWorkspaceClass,
  type WorkspaceClass,
  type WorkspaceClassPayload,
} from "@/ontology/api/governance/workspaceModel";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";

defineOptions({ name: "WorkspaceClassFormDialog" });

const emit = defineEmits<{ saved: [] }>();

const props = defineProps<{
  /** 类选项（供父类下拉），面板传入已加载列表 */
  classOptions: WorkspaceClass[];
}>();

const open = ref(false);
const saving = ref(false);
const isEdit = ref(false);
const editing = ref<WorkspaceClass | null>(null);
const selectedParents = ref<WorkspaceClass[]>([]);
const selectedTerms = ref<TagLabelOption[]>([]);

const schema = z.object({
  name: z.string().min(1, "名称必填"),
  label: z.string().min(1, "显示名必填"),
  comment: z.string().optional(),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: { name: "", label: "", comment: "" },
});

const parentOptions = computed(() =>
  props.classOptions.filter((item) => item.id !== editing.value?.id)
);

function openCreateDialog() {
  isEdit.value = false;
  editing.value = null;
  selectedParents.value = [];
  selectedTerms.value = [];
  form.resetForm({ values: { name: "", label: "", comment: "" } });
  open.value = true;
}

function termsToOptions(terms: NonNullable<WorkspaceClass["glossaryTerms"]>): TagLabelOption[] {
  return terms.map((term) => ({
    label: term.name || term.fqn || term.id,
    raw: { id: term.id },
    tag: { name: term.name ?? term.id, source: "Glossary", tagFQN: term.fqn ?? term.id },
    value: term.fqn ?? term.id,
  }));
}

function openEditDialog(target: WorkspaceClass) {
  isEdit.value = true;
  editing.value = target;
  selectedParents.value = props.classOptions.filter((item) => target.parentClass.includes(item.id));
  selectedTerms.value = termsToOptions(target.glossaryTerms ?? []);
  form.resetForm({
    values: { name: target.name, label: target.label, comment: target.comment ?? "" },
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
    const payload: WorkspaceClassPayload = {
      name: values.name,
      label: values.label,
      comment: values.comment || null,
      parentClass: selectedParents.value.map((item) => item.id),
      glossaryTerms: selectedTerms.value
        .map((option) => (option.raw as { id?: string } | undefined)?.id)
        .filter((id): id is string => Boolean(id))
        .map((id) => ({ id })),
    };
    if (isEdit.value && editing.value) {
      await updateWorkspaceClass(editing.value.id, {
        ...payload,
        expectedVersion: editing.value.version,
      });
    } else {
      await createWorkspaceClass(payload);
    }
    toast.success(isEdit.value ? "类已更新" : "类已创建");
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
