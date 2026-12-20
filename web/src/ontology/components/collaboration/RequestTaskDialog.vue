<script setup lang="ts">
/**
 * 发起任务弹窗（C10-B1 5.4）：对目标实体发起协作任务
 * 类型裁剪子集——描述更新 / 标签更新 / 审批请求 / 通用（glossaryTerm 追加术语审批）；
 * 建议值 payload.newValue（TagUpdate 逗号输入 → {tagFqn: "Confirmed"} 映射），
 * resolve Approved 时按应用矩阵落实体。门控 ontology:task:write 由挂载方负责。
 *
 * C10 余项 B1 尾巴（组 3）：按任务类型拉取管理面配置的附加字段（IntakeForms
 * 简化等价）动态渲染（control 6 型），提交值并入 payload.formValues。
 */

import { computed, ref, watch } from "vue";

import { Button, DateInput, Input, Modal, PeopleSelect, Select, Textarea } from "@/components";
import { getErrorMessage, notifySuccess } from "@/framework/utils/feedback";
import {
  buildEntityLink,
  createTask,
  listTaskFormFields,
  type TaskAssignee,
  type TaskFormField,
} from "@/ontology/api/collaboration/tasks";

interface Props {
  open: boolean;
  entityType: string;
  entityFqn: string;
  /** 缺省类型（如术语审批入口传 GlossaryApproval） */
  defaultType?: string;
}

const props = withDefaults(defineProps<Props>(), {
  defaultType: undefined,
});

const emit = defineEmits<{
  "update:open": [value: boolean];
  created: [];
}>();

/** 类型选项（glossaryTerm 追加术语审批） */
const TYPE_OPTIONS_BASE = [
  { value: "DescriptionUpdate", label: "描述更新" },
  { value: "TagUpdate", label: "标签更新" },
  { value: "RequestApproval", label: "审批请求" },
  { value: "Generic", label: "通用任务" },
];

const typeOptions = computed(() =>
  props.entityType === "glossaryTerm"
    ? [{ value: "GlossaryApproval", label: "术语审批" }, ...TYPE_OPTIONS_BASE]
    : TYPE_OPTIONS_BASE
);

const form = ref({
  type: "DescriptionUpdate",
  description: "",
  newValue: "",
  tags: "",
  assigneeIds: [] as string[],
  dueDate: "",
});
/** PeopleSelect change 事件携带的用户详情（补 assignee name） */
const selectedUsers = ref<{ id: string; name?: string }[]>([]);

/** 受派 change 落到 script（模板内联箭头函数不支持参数类型注解，vue-tsc 解析失败） */
function handleAssigneeChange(_ids: string[], users: { id: string; name?: string }[]) {
  selectedUsers.value = users;
}

const submitting = ref(false);
const formError = ref("");

// ========== 动态表单字段（IntakeForms 简化等价，组 3） ==========
const formFields = ref<TaskFormField[]>([]);
const formValues = ref<Record<string, string>>({});

async function loadFormFields(taskType: string) {
  try {
    const fields = await listTaskFormFields(taskType);
    formFields.value = Array.isArray(fields) ? fields : [];
  } catch {
    formFields.value = []; // 配置面不可用不阻塞发任务
  }
  formValues.value = {};
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      form.value = {
        type: props.defaultType ?? "DescriptionUpdate",
        description: "",
        newValue: "",
        tags: "",
        assigneeIds: [],
        dueDate: "",
      };
      selectedUsers.value = [];
      formError.value = "";
      void loadFormFields(form.value.type);
    }
  },
  // 直接以 open=true 挂载（测试/编程式打开）也要初始化缺省类型
  { immediate: true }
);

// 类型切换 → 重拉该类型的字段定义（重置已填值）
watch(
  () => form.value.type,
  (taskType) => void loadFormFields(taskType)
);

/** 动态字段值回写（各控件 emit 形状不一：number/null/区间数组归一为 string） */
function setFieldValue(name: string, value: string | number | string[] | null | undefined) {
  formValues.value = {
    ...formValues.value,
    [name]: Array.isArray(value) ? (value[0] ?? "") : String(value ?? ""),
  };
}

/** 校验必填动态字段；通过则返回剔除空值、number 转型的提交值 */
function collectFormValues(): Record<string, string | number> | null {
  const result: Record<string, string | number> = {};
  for (const field of formFields.value) {
    const raw = (formValues.value[field.name] ?? "").toString().trim();
    if (field.required && !raw) {
      formError.value = `请填写 ${field.label}`;
      return null;
    }
    if (!raw) continue;
    result[field.name] = field.control === "number" ? Number(raw) : raw;
  }
  return result;
}

/** TagUpdate 建议值：逗号分隔 tagFqn → {tagFqn: "Confirmed"} 映射（后端 merge 同形） */
const tagSuggestion = computed<Record<string, string>>(() =>
  Object.fromEntries(
    form.value.tags
      .split(",")
      .map((tag) => tag.trim())
      .filter(Boolean)
      .map((fqn) => [fqn, "Confirmed"])
  )
);

async function handleSubmit() {
  if (submitting.value) return;
  if (!form.value.type) {
    formError.value = "请选择任务类型";
    return;
  }
  const dynamicValues = collectFormValues();
  if (dynamicValues === null) return;
  submitting.value = true;
  formError.value = "";
  try {
    const payload: Record<string, unknown> = {};
    if (form.value.type === "DescriptionUpdate" && form.value.newValue.trim()) {
      payload.newValue = form.value.newValue.trim();
    } else if (form.value.type === "TagUpdate" && Object.keys(tagSuggestion.value).length) {
      payload.newValue = tagSuggestion.value;
    }
    if (Object.keys(dynamicValues).length) {
      payload.formValues = dynamicValues;
    }
    const nameById = new Map(selectedUsers.value.map((user) => [user.id, user.name]));
    const assignees: TaskAssignee[] = form.value.assigneeIds.map((id) => ({
      id,
      name: nameById.get(id),
    }));
    await createTask({
      type: form.value.type,
      about: buildEntityLink(props.entityType, props.entityFqn),
      description: form.value.description.trim() || undefined,
      assignees: assignees.length ? assignees : undefined,
      payload,
      dueDate: form.value.dueDate || undefined,
    });
    notifySuccess("任务已发起");
    emit("created");
    emit("update:open", false);
  } catch (error) {
    formError.value = getErrorMessage(error, "发起失败");
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="发起协作任务"
    data-testid="request-task-dialog"
    @update:model-value="(value: boolean) => emit('update:open', value)"
  >
    <div class="space-y-3 py-2" data-testid="request-task-form">
      <div class="text-xs text-muted-foreground">
        目标实体: {{ entityType }} / {{ entityFqn }}
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">任务类型 *</label>
        <Select v-model="form.type" :options="typeOptions" class="w-full" />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">任务说明</label>
        <Input v-model="form.description" placeholder="说明任务背景与要求" />
      </div>
      <div v-if="form.type === 'DescriptionUpdate'">
        <label class="mb-1 block text-xs font-medium">建议描述（newValue）</label>
        <Textarea
          v-model="form.newValue"
          class="min-h-20"
          placeholder="批准后将写入实体 description（处理时仍可修改）"
          data-testid="task-new-value-input"
        />
      </div>
      <div v-else-if="form.type === 'TagUpdate'">
        <label class="mb-1 block text-xs font-medium">建议标签（逗号分隔 tagFqn）</label>
        <Input
          v-model="form.tags"
          placeholder="如 PII.Confidential, Tier.Core"
          data-testid="task-tags-input"
        />
      </div>
      <!-- 动态表单字段（管理面按类型配置，IntakeForms 简化等价） -->
      <div
        v-for="field in formFields"
        :key="field.id"
        :data-testid="`task-form-field-${field.name}`"
      >
        <label class="mb-1 block text-xs font-medium">
          {{ field.label }}{{ field.required ? " *" : "" }}
        </label>
        <Textarea
          v-if="field.control === 'textarea'"
          class="min-h-16"
          :model-value="formValues[field.name] ?? ''"
          @update:model-value="(value) => setFieldValue(field.name, value)"
        />
        <Select
          v-else-if="field.control === 'select'"
          :options="field.options"
          :model-value="formValues[field.name] || undefined"
          class="w-full"
          @update:model-value="(value) => setFieldValue(field.name, value)"
        />
        <DateInput
          v-else-if="field.control === 'date'"
          :model-value="formValues[field.name] ?? ''"
          class="w-full"
          @update:model-value="(value) => setFieldValue(field.name, value)"
        />
        <PeopleSelect
          v-else-if="field.control === 'people'"
          :multiple="false"
          :model-value="formValues[field.name] || undefined"
          @update:model-value="(value: string | string[]) => setFieldValue(field.name, value)"
        />
        <Input
          v-else
          :model-value="formValues[field.name] ?? ''"
          :type="field.control === 'number' ? 'number' : 'text'"
          @update:model-value="(value) => setFieldValue(field.name, value)"
        />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">受派人</label>
        <PeopleSelect
          v-model="form.assigneeIds"
          multiple
          placeholder="选择受派人（resolve 权限 = 受派人 ∪ 发起人 ∪ 权限码）"
          @change="handleAssigneeChange"
        />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">截止时间</label>
        <DateInput v-model="form.dueDate" placeholder="选择截止日期" class="w-full" />
      </div>
      <p v-if="formError" class="text-xs text-destructive" data-testid="request-task-error">
        {{ formError }}
      </p>
      <p class="text-xs text-muted-foreground">
        状态机：Open → 批准/驳回（resolve）或 完成/取消（close），终态不可逆。
      </p>
    </div>
    <template #footer>
      <Button variant="outline" :disabled="submitting" @click="emit('update:open', false)">
        取消
      </Button>
      <Button :disabled="submitting" data-testid="submit-request-task" @click="handleSubmit">
        发起任务
      </Button>
    </template>
  </Modal>
</template>
