<script setup lang="ts">
/**
 * 任务表单字段配置弹窗（C10 余项 B1 尾巴·IntakeForms 简化等价，组 3）：
 * 按任务类型维护附加字段定义（control 6 型），RequestTaskDialog 读取后动态渲染，
 * 提交值并入任务 payload.formValues（OM TaskFormSchema 版本链+校验引擎的
 * 简化等价，design §0/§4）。门控 ontology:task:write 由挂载方负责。
 */

import { ClipboardList, Trash2 } from "@lucide/vue";
import { ref, watch } from "vue";

import { Badge, Button, Checkbox, Input, Modal, Select } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  createTaskFormField,
  deleteTaskFormField,
  listTaskFormFields,
  type TaskFormField,
} from "@/ontology/api/collaboration/tasks";

interface Props {
  open: boolean;
}

const props = defineProps<Props>();

const emit = defineEmits<{
  "update:open": [value: boolean];
}>();

const TASK_TYPES = [
  { value: "DescriptionUpdate", label: "描述更新" },
  { value: "TagUpdate", label: "标签更新" },
  { value: "RequestApproval", label: "审批请求" },
  { value: "GlossaryApproval", label: "术语审批" },
  { value: "Generic", label: "通用任务" },
];

const CONTROL_OPTIONS = [
  { value: "input", label: "单行文本" },
  { value: "textarea", label: "多行文本" },
  { value: "select", label: "下拉选择" },
  { value: "number", label: "数字" },
  { value: "date", label: "日期" },
  { value: "people", label: "人员" },
];

const CONTROL_LABELS: Record<string, string> = Object.fromEntries(
  CONTROL_OPTIONS.map((option) => [option.value, option.label])
);

const taskType = ref("Generic");
const fields = ref<TaskFormField[]>([]);
const addForm = ref({
  name: "",
  label: "",
  control: "input",
  required: false,
  options: "",
  sortOrder: 0,
});
const submitting = ref(false);
const formError = ref("");

async function load() {
  try {
    const rows = await listTaskFormFields(taskType.value);
    fields.value = Array.isArray(rows) ? rows : [];
  } catch {
    fields.value = [];
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) void load();
  },
  { immediate: true }
);
watch(taskType, () => void load());

async function handleAdd() {
  if (submitting.value) return;
  if (!addForm.value.name.trim() || !addForm.value.label.trim()) {
    formError.value = "请填写字段键名与标签";
    return;
  }
  if (addForm.value.control === "select" && !addForm.value.options.trim()) {
    formError.value = "下拉选择控件必须提供选项（逗号分隔）";
    return;
  }
  submitting.value = true;
  formError.value = "";
  try {
    await createTaskFormField({
      taskType: taskType.value,
      name: addForm.value.name.trim(),
      label: addForm.value.label.trim(),
      control: addForm.value.control,
      required: addForm.value.required,
      options:
        addForm.value.control === "select"
          ? addForm.value.options
              .split(",")
              .map((option) => option.trim())
              .filter(Boolean)
              .map((value) => ({ label: value, value }))
          : undefined,
      sortOrder: Number(addForm.value.sortOrder) || 0,
    });
    notifySuccess("字段已添加");
    addForm.value = {
      name: "",
      label: "",
      control: "input",
      required: false,
      options: "",
      sortOrder: 0,
    };
    await load();
  } catch (error) {
    formError.value = getErrorMessage(error, "添加失败");
  } finally {
    submitting.value = false;
  }
}

async function handleDelete(fieldId: string) {
  try {
    await deleteTaskFormField(fieldId);
    notifySuccess("字段已删除");
    await load();
  } catch (error) {
    notifyError(getErrorMessage(error, "删除失败"));
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="任务表单配置"
    class="max-w-2xl"
    @update:model-value="(value: boolean) => emit('update:open', value)"
  >
    <div class="space-y-3 py-2" data-testid="task-form-config-body">
      <div class="flex items-center gap-2">
        <ClipboardList class="h-4 w-4 text-muted-foreground" />
        <span class="text-xs text-muted-foreground">
          按任务类型配置附加字段，发起任务弹窗将动态渲染并随 payload.formValues 提交。
        </span>
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">任务类型</label>
        <Select v-model="taskType" :options="TASK_TYPES" class="w-full" />
      </div>

      <!-- 既有字段表 -->
      <div class="rounded-lg ring-1 ring-foreground/10">
        <div
          class="grid grid-cols-[1fr_1fr_88px_56px_64px_56px] items-center gap-2 border-b px-3 py-2 text-xs font-medium text-muted-foreground"
        >
          <span>标签</span>
          <span>键名</span>
          <span>控件</span>
          <span>必填</span>
          <span>排序</span>
          <span>操作</span>
        </div>
        <div
          v-for="field in fields"
          :key="field.id"
          :data-testid="`form-field-row-${field.id}`"
          class="grid grid-cols-[1fr_1fr_88px_56px_64px_56px] items-center gap-2 border-b px-3 py-2 text-sm last:border-b-0"
        >
          <span>{{ field.label }}</span>
          <span class="font-mono text-xs text-muted-foreground">{{ field.name }}</span>
          <span>{{ CONTROL_LABELS[field.control] ?? field.control }}</span>
          <span>
            <Badge v-if="field.required" variant="secondary" class="h-5 px-1.5 text-xs">必填</Badge>
            <span v-else class="text-xs text-muted-foreground">-</span>
          </span>
          <span class="text-xs text-muted-foreground">{{ field.sortOrder }}</span>
          <Button
            variant="ghost"
            size="sm"
            :data-testid="`form-field-delete-${field.id}`"
            @click="handleDelete(field.id)"
          >
            <Trash2 class="h-4 w-4 text-destructive" />
          </Button>
        </div>
        <p v-if="!fields.length" class="px-3 py-4 text-xs text-muted-foreground">
          该类型暂无附加字段
        </p>
      </div>

      <!-- 新增字段 -->
      <div class="space-y-2 rounded-lg bg-muted/40 p-3">
        <p class="text-xs font-medium">添加字段</p>
        <div class="grid grid-cols-2 gap-2">
          <div>
            <label class="mb-1 block text-xs font-medium">键名 *</label>
            <Input v-model="addForm.name" placeholder="英文键名（如 reason）" data-testid="form-field-name-input" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">标签 *</label>
            <Input v-model="addForm.label" placeholder="展示标签（如 变更原因）" data-testid="form-field-label-input" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">控件</label>
            <Select v-model="addForm.control" :options="CONTROL_OPTIONS" class="w-full" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">排序号</label>
            <Input
              :model-value="String(addForm.sortOrder)"
              type="number"
              @update:model-value="(value: string | number) => (addForm.sortOrder = Number(value) || 0)"
            />
          </div>
          <div v-if="addForm.control === 'select'">
            <label class="mb-1 block text-xs font-medium">选项（逗号分隔）*</label>
            <Input v-model="addForm.options" placeholder="高, 中, 低" data-testid="form-field-options-input" />
          </div>
          <div class="flex items-center gap-2">
            <Checkbox v-model="addForm.required" />
            <label class="text-xs">必填</label>
          </div>
        </div>
        <p v-if="formError" class="text-xs text-destructive" data-testid="form-field-error">
          {{ formError }}
        </p>
      </div>
    </div>
    <template #footer>
      <Button variant="outline" :disabled="submitting" @click="emit('update:open', false)">
        关闭
      </Button>
      <Button :disabled="submitting" data-testid="form-field-add-submit" @click="handleAdd">
        添加字段
      </Button>
    </template>
  </Modal>
</template>
