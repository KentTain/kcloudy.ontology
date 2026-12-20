<script setup lang="ts">
/**
 * 任务自动化规则设置弹窗（C14 D4：事件驱动任务）
 *
 * 规则列表（启停 Switch 即时 PUT；编辑回填；删除二次确认）+ 新建/编辑
 * 共用表单：触发（entityType + changeTypes 多选）/ 动作（taskType +
 * 受派策略，fixed 补充固定受派人）。changed 事件回传父页刷新。
 */

import { Trash2 } from "@lucide/vue";
import { ref, watch } from "vue";

import { Badge, Button, Input, Modal, Select, Switch } from "@/components";
import {
  confirmAction,
  getErrorMessage,
  notifyError,
  notifySuccess,
} from "@/framework/utils/feedback";
import {
  type AutomationRule,
  createAutomationRule,
  deleteAutomationRule,
  listAutomationRules,
  updateAutomationRule,
} from "@/ontology/api/collaboration/taskAutomation";

const props = defineProps<{ open: boolean }>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "changed"): void;
}>();

/** 变更类型（后端小写匹配，展示用中文标签） */
const CHANGE_TYPES = [
  { value: "created", label: "创建" },
  { value: "updated", label: "更新" },
  { value: "patched", label: "字段修改" },
  { value: "deleted", label: "删除" },
  { value: "restored", label: "恢复" },
];

const TASK_TYPES = [
  { value: "GlossaryApproval", label: "术语审批" },
  { value: "DescriptionUpdate", label: "描述更新" },
  { value: "TagUpdate", label: "标签更新" },
  { value: "RequestApproval", label: "请求审批" },
  { value: "Generic", label: "通用任务" },
];

const STRATEGIES = [
  { value: "reviewers", label: "实体审阅人" },
  { value: "owner", label: "实体负责人" },
  { value: "fixed", label: "固定受派人" },
];

const rules = ref<AutomationRule[]>([]);
const loading = ref(false);
const submitting = ref(false);
const actionError = ref("");
const editingRule = ref<AutomationRule | null>(null);

const form = ref({
  name: "",
  entityType: "glossaryTerm",
  changeTypes: ["created"] as string[],
  taskType: "GlossaryApproval",
  assigneeStrategy: "reviewers",
  fixedAssignees: "",
});

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    actionError.value = "";
    editingRule.value = null;
    void loadRules();
  }
);

async function loadRules() {
  loading.value = true;
  try {
    rules.value = await listAutomationRules();
  } catch (error) {
    notifyError(getErrorMessage(error, "规则加载失败"));
  } finally {
    loading.value = false;
  }
}

function resetForm() {
  form.value = {
    name: "",
    entityType: "glossaryTerm",
    changeTypes: ["created"],
    taskType: "GlossaryApproval",
    assigneeStrategy: "reviewers",
    fixedAssignees: "",
  };
}

function startEdit(rule: AutomationRule) {
  editingRule.value = rule;
  actionError.value = "";
  form.value = {
    name: rule.name,
    entityType: rule.entityType,
    changeTypes: [...rule.changeTypes],
    taskType: rule.taskType,
    assigneeStrategy: rule.assigneeStrategy,
    fixedAssignees: (rule.fixedAssignees ?? []).join(", "),
  };
}

function startCreate() {
  editingRule.value = null;
  actionError.value = "";
  resetForm();
}

function toggleChangeType(value: string) {
  const set = new Set(form.value.changeTypes);
  if (set.has(value)) set.delete(value);
  else set.add(value);
  form.value.changeTypes = [...set];
}

async function handleToggle(rule: AutomationRule, enabled: boolean) {
  actionError.value = "";
  try {
    await updateAutomationRule(rule.id, { enabled });
    rule.enabled = enabled;
    notifySuccess(enabled ? `规则已启用: ${rule.name}` : `规则已停用: ${rule.name}`);
    emit("changed");
  } catch (error) {
    actionError.value = getErrorMessage(error, "启停失败");
  }
}

async function handleSubmit() {
  if (!form.value.name.trim()) {
    actionError.value = "规则名称为必填";
    return;
  }
  if (!form.value.changeTypes.length) {
    actionError.value = "至少选择一种触发变更类型";
    return;
  }
  if (form.value.assigneeStrategy === "fixed" && !form.value.fixedAssignees.trim()) {
    actionError.value = "固定受派策略需填写受派人";
    return;
  }
  submitting.value = true;
  actionError.value = "";
  const fixed = form.value.fixedAssignees
    .split(/[,，]/)
    .map((item) => item.trim())
    .filter(Boolean);
  const body = {
    name: form.value.name.trim(),
    entityType: form.value.entityType.trim(),
    changeTypes: form.value.changeTypes,
    taskType: form.value.taskType,
    assigneeStrategy: form.value.assigneeStrategy,
    fixedAssignees: form.value.assigneeStrategy === "fixed" ? fixed : undefined,
  };
  try {
    if (editingRule.value) {
      await updateAutomationRule(editingRule.value.id, body);
      notifySuccess(`规则已更新: ${body.name}`);
    } else {
      await createAutomationRule(body);
      notifySuccess(`规则已创建: ${body.name}`);
    }
    startCreate();
    await loadRules();
    emit("changed");
  } catch (error) {
    actionError.value = getErrorMessage(error, editingRule.value ? "更新失败" : "创建失败");
  } finally {
    submitting.value = false;
  }
}

async function handleDelete(rule: AutomationRule) {
  const confirmed = await confirmAction(`确定删除规则「${rule.name}」？`);
  if (!confirmed) return;
  actionError.value = "";
  try {
    await deleteAutomationRule(rule.id);
    notifySuccess(`规则已删除: ${rule.name}`);
    if (editingRule.value?.id === rule.id) startCreate();
    await loadRules();
    emit("changed");
  } catch (error) {
    actionError.value = getErrorMessage(error, "删除失败");
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="任务自动化规则"
    size="lg"
    @update:model-value="(value) => emit('update:open', value)"
  >
    <div class="space-y-4 py-2">
      <!-- 规则列表 -->
      <div class="rounded-lg border" data-testid="automation-rule-list">
        <div v-if="loading" class="px-4 py-6 text-center text-sm text-muted-foreground">加载中...</div>
        <div v-else-if="!rules.length" class="px-4 py-6 text-center text-sm text-muted-foreground">
          暂无自动化规则
        </div>
        <div v-else class="max-h-56 divide-y overflow-auto">
          <div
            v-for="rule in rules"
            :key="rule.id"
            class="flex items-center justify-between gap-2 px-4 py-2 text-sm"
            :data-testid="`automation-rule-row-${rule.id}`"
          >
            <span class="min-w-0">
              <span class="truncate">{{ rule.name }}</span>
              <span class="ml-2 font-mono text-xs text-muted-foreground">{{ rule.entityType }}</span>
              <Badge variant="outline" class="ml-2 text-xs">{{ rule.taskType }}</Badge>
            </span>
            <span class="flex shrink-0 items-center gap-2">
              <label class="flex items-center gap-1 text-xs text-muted-foreground">
                <Switch
                  :model-value="rule.enabled"
                  :data-testid="`automation-toggle-${rule.id}`"
                  @update:model-value="(value: boolean) => handleToggle(rule, value)"
                />
                {{ rule.enabled ? "启用" : "停用" }}
              </label>
              <Button
                variant="ghost"
                size="sm"
                :data-testid="`automation-edit-${rule.id}`"
                @click="startEdit(rule)"
              >
                编辑
              </Button>
              <Button
                variant="ghost"
                size="sm"
                class="text-destructive"
                :data-testid="`automation-delete-${rule.id}`"
                @click="handleDelete(rule)"
              >
                <Trash2 class="mr-1 h-3.5" /> 删除
              </Button>
            </span>
          </div>
        </div>
      </div>

      <!-- 新建/编辑表单 -->
      <div class="space-y-2 rounded-lg border p-3" data-testid="automation-rule-form">
        <div class="flex items-center justify-between">
          <div class="text-sm font-medium">
            {{ editingRule ? `编辑规则: ${editingRule.name}` : "新建规则" }}
          </div>
          <Button v-if="editingRule" variant="ghost" size="sm" data-testid="automation-cancel-edit" @click="startCreate">
            取消编辑
          </Button>
        </div>
        <div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div>
            <label class="mb-1 block text-xs font-medium">规则名称 *</label>
            <Input v-model="form.name" placeholder="auto-approval" data-testid="automation-name" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">实体类型 *</label>
            <Input v-model="form.entityType" placeholder="glossaryTerm" data-testid="automation-entity-type" />
          </div>
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">触发变更类型 *</label>
          <div class="flex flex-wrap gap-2" data-testid="automation-change-types">
            <label
              v-for="item in CHANGE_TYPES"
              :key="item.value"
              class="flex items-center gap-1 rounded-md border px-2 py-1 text-xs"
            >
              <input
                type="checkbox"
                :checked="form.changeTypes.includes(item.value)"
                :data-testid="`automation-change-${item.value}`"
                @change="toggleChangeType(item.value)"
              />
              {{ item.label }}
            </label>
          </div>
        </div>
        <div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div>
            <label class="mb-1 block text-xs font-medium">任务类型</label>
            <div data-testid="automation-task-type">
              <Select
                v-model="form.taskType"
                :options="TASK_TYPES"
              />
            </div>
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">受派策略</label>
            <div data-testid="automation-strategy">
              <Select
                v-model="form.assigneeStrategy"
                :options="STRATEGIES"
              />
            </div>
          </div>
        </div>
        <div v-if="form.assigneeStrategy === 'fixed'">
          <label class="mb-1 block text-xs font-medium">固定受派人 *</label>
          <Input v-model="form.fixedAssignees" placeholder="u-1, u-2（逗号分隔）" data-testid="automation-fixed-assignees" />
        </div>
        <p v-if="actionError" class="text-sm text-destructive" data-testid="automation-error">
          {{ actionError }}
        </p>
        <div class="flex justify-end">
          <Button
            size="sm"
            :disabled="submitting"
            :data-testid="editingRule ? 'automation-update-button' : 'automation-create-button'"
            @click="handleSubmit"
          >
            {{ submitting ? "提交中..." : editingRule ? "更新规则" : "创建规则" }}
          </Button>
        </div>
      </div>
    </div>
  </Modal>
</template>
