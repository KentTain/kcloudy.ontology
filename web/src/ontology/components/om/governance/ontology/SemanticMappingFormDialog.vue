<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>{{ isEdit ? "编辑映射" : "新建映射" }}</DialogTitle>
        <DialogDescription>
          将字段（列/指标 FQN）映射到工作区本体属性，建议采纳推荐后按评审流（DRAFT → REVIEW → ACCEPTED）流转。
        </DialogDescription>
      </DialogHeader>

      <form class="grid gap-4" @submit="onSubmit">
        <FormField v-slot="{ componentField }" name="sourceField" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 源字段</FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="例如 db.schema.table.column" :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="targetProperty" :validate-on-blur="false">
          <FormItem>
            <FormLabel><span class="text-destructive">*</span> 目标属性</FormLabel>
            <FormControl>
              <UniversalSelect
                v-model="selectedProperty"
                clearable
                empty-text="暂无可选属性"
                placeholder="选择工作区本体属性"
                :options="propertySelectOptions"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{}" name="status" :validate-on-blur="false">
          <FormItem>
            <FormLabel>状态</FormLabel>
            <FormControl>
              <UniversalSelect
                v-model="selectedStatus"
                empty-text="暂无状态"
                :options="STATUS_OPTIONS"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="confidence" :validate-on-blur="false">
          <FormItem>
            <FormLabel>置信度（0-1，可选）</FormLabel>
            <FormControl>
              <Input
                v-bind="componentField"
                type="number"
                min="0"
                max="1"
                step="0.05"
                placeholder="例如 0.85"
                :disabled="saving" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <DialogFooter>
          <Button type="button" variant="outline" :disabled="saving" @click="close">取消</Button>
          <!-- type=button + @click：jsdom 下原生 form submit 不触发（SkosImportDialog 先例） -->
          <Button type="button" :disabled="saving" @click="onSubmit">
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
import {
  createWorkspaceMapping,
  type MappingStatus,
  updateWorkspaceMapping,
  type WorkspaceMapping,
  type WorkspaceMappingPayload,
} from "@/ontology/api/governance/workspaceMappings";
import type { WorkspaceProperty } from "@/ontology/api/governance/workspaceModel";

defineOptions({ name: "SemanticMappingFormDialog" });

const emit = defineEmits<{ saved: [] }>();

const props = defineProps<{
  /** 属性选项（供目标属性下拉），面板传入已加载列表 */
  propertyOptions: WorkspaceProperty[];
  /** 默认源字段前缀（新建时预填表 FQN；缺省由用户手输） */
  tableFqn?: string;
}>();

// 状态收敛为前端行为：表单仅可落 草稿/评审中，采纳与驳回走审核动作；
// 已采纳映射再编辑默认回「评审中」（重新过审）
const STATUS_OPTIONS: { label: string; value: MappingStatus }[] = [
  { label: "草稿", value: "DRAFT" },
  { label: "评审中", value: "REVIEW" },
];

const open = ref(false);
const saving = ref(false);
const isEdit = ref(false);
const editing = ref<WorkspaceMapping | null>(null);
const selectedProperty = ref<WorkspaceProperty | null>(null);
const selectedStatus = ref<{ label: string; value: MappingStatus }>(STATUS_OPTIONS[0]!);

const schema = z.object({
  sourceField: z.string().min(1, "源字段必填"),
  confidence: z
    .string()
    .optional()
    .refine((value) => !value || (Number(value) >= 0 && Number(value) <= 1), "置信度须在 0-1 之间"),
});

const form = useForm({
  validationSchema: toTypedSchema(schema),
  initialValues: { sourceField: "", confidence: "" },
});

const propertySelectOptions = computed(
  () =>
    props.propertyOptions.map((item) => ({
      label: item.label,
      value: item.uri,
      property: item,
    })) as unknown as WorkspaceProperty[]
);

/** UniversalSelect 单选 emit 的是选项对象；目标属性取 value（= 属性 uri） */
function selectedPropertyUri(option: unknown): string | undefined {
  const raw = option as { value?: string } | undefined;
  return raw?.value;
}

function openCreateDialog(preField?: string) {
  isEdit.value = false;
  editing.value = null;
  selectedProperty.value = null;
  selectedStatus.value = STATUS_OPTIONS[0]!;
  form.resetForm({
    values: {
      sourceField: preField || (props.tableFqn ? `${props.tableFqn}.` : ""),
      confidence: "",
    },
  });
  open.value = true;
}

function openEditDialog(target: WorkspaceMapping) {
  isEdit.value = true;
  editing.value = target;
  // 回显必须用与下拉一致的选项对象形态（{label, value: uri, property}），
  // 否则保存时 selectedPropertyUri 取不到 value、payload 丢 targetProperty
  selectedProperty.value =
    propertySelectOptions.value.find(
      (option) =>
        option.value === target.targetProperty ||
        option.property.id === target.targetPropertyId
    ) ?? null;
  // DRAFT/REVIEW 命中选项回显；已采纳/已驳回再编辑默认回评审中（重新过审）
  selectedStatus.value =
    STATUS_OPTIONS.find((option) => option.value === target.status) ?? STATUS_OPTIONS[1]!;
  form.resetForm({
    values: { sourceField: target.sourceField, confidence: target.confidence?.toString() ?? "" },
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
  if (!selectedProperty.value) {
    toast.error("请选择目标属性");
    return;
  }
  saving.value = true;
  try {
    // selectedProperty 可能 truthy 但 .value 缺失（清空选择 emit 异常形态）——
    // payload 丢 targetProperty 键 → 后端 422（监视轮实证 5 发），发前兜底提示
    const targetPropertyUri = selectedPropertyUri(selectedProperty.value);
    if (!targetPropertyUri) {
      toast.error("请选择目标属性");
      saving.value = false;
      return;
    }
    const payload: WorkspaceMappingPayload = {
      sourceField: values.sourceField,
      targetProperty: targetPropertyUri,
      status: selectedStatus.value.value,
      confidence: values.confidence ? Number(values.confidence) : null,
    };
    if (isEdit.value && editing.value) {
      await updateWorkspaceMapping(editing.value.id, {
        ...payload,
        expectedVersion: editing.value.version,
      });
    } else {
      await createWorkspaceMapping(payload);
    }
    toast.success(isEdit.value ? "映射已更新" : "映射已创建");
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
