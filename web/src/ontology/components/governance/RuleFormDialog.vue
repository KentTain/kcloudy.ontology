<script setup lang="ts">
/**
 * 推理规则表单弹窗（T16）：新建/编辑工作区推理规则。
 * 名称/语言（SPARQL 可执行；JENARULE、SWRL 仅定义态存储）/内容（CONSTRUCT）
 * /描述/状态。编辑携带 expectedVersion 乐观锁；changed 事件回传父面板刷新。
 */

import { computed, ref, watch } from "vue";

import { Button, Input, Modal, Select, Textarea } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  createWorkspaceRule,
  updateWorkspaceRule,
  type WorkspaceRule,
} from "@/ontology/api/governance/workspaceRules";

const props = defineProps<{
  open: boolean;
  /** 编辑目标（null = 新建） */
  rule: WorkspaceRule | null;
}>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "changed"): void;
}>();

const languageOptions = [
  { value: "SPARQL", label: "SPARQL（CONSTRUCT，可执行）" },
  { value: "JENARULE", label: "Jena 规则（仅存储）" },
  { value: "SWRL", label: "SWRL（仅存储）" },
];

const statusOptions = [
  { value: "DRAFT", label: "草稿（DRAFT）" },
  { value: "ACTIVE", label: "激活（ACTIVE）" },
];

const form = ref({
  name: "",
  language: "SPARQL",
  content: "",
  description: "",
  status: "DRAFT",
});
const submitting = ref(false);
const formError = ref("");

const isEdit = computed(() => props.rule !== null);

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    formError.value = "";
    form.value = props.rule
      ? {
          name: props.rule.name,
          language: props.rule.language,
          content: props.rule.content ?? "",
          description: props.rule.description ?? "",
          status: props.rule.status,
        }
      : { name: "", language: "SPARQL", content: "", description: "", status: "DRAFT" };
  }
);

async function submit() {
  formError.value = "";
  if (!form.value.name.trim()) {
    formError.value = "请填写规则名称";
    return;
  }
  if (!form.value.content.trim()) {
    formError.value = "请填写规则内容";
    return;
  }
  submitting.value = true;
  try {
    if (isEdit.value && props.rule) {
      await updateWorkspaceRule(props.rule.id, {
        name: form.value.name.trim(),
        language: form.value.language,
        content: form.value.content,
        description: form.value.description.trim() || null,
        status: form.value.status,
        expectedVersion: props.rule.version,
      });
      notifySuccess(`规则已更新: ${form.value.name.trim()}`);
    } else {
      await createWorkspaceRule({
        name: form.value.name.trim(),
        language: form.value.language,
        content: form.value.content,
        description: form.value.description.trim() || null,
        status: form.value.status,
      });
      notifySuccess(`规则已创建: ${form.value.name.trim()}`);
    }
    emit("update:open", false);
    emit("changed");
  } catch (error) {
    formError.value = getErrorMessage(error, "保存失败");
    notifyError(formError.value);
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    :title="isEdit ? '编辑推理规则' : '新建推理规则'"
    size="lg"
    @update:model-value="(value) => emit('update:open', value)"
  >
    <div class="space-y-3 py-2" data-testid="rule-form-dialog">
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div class="sm:col-span-1">
          <label class="mb-1 block text-xs font-medium">规则名称 *</label>
          <Input
            v-model="form.name"
            placeholder="热门账户标注"
            data-testid="rule-form-name"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">语言</label>
          <Select
            v-model="form.language"
            :options="languageOptions"
            data-testid="rule-form-language"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">状态</label>
          <Select
            v-model="form.status"
            :options="statusOptions"
            data-testid="rule-form-status"
          />
        </div>
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">规则内容 *</label>
        <Textarea
          v-model="form.content"
          class="min-h-40 font-mono text-xs"
          placeholder="PREFIX ex: <http://ex/>&#10;CONSTRUCT { ?s ex:tag &quot;hot&quot; } WHERE { ?s a ex:HotAccount }"
          data-testid="rule-form-content"
        />
        <p class="mt-1 text-xs text-muted-foreground">
          SPARQL 规则须为 CONSTRUCT 查询（不支持 FROM 子句）；派生三元组经试运行确认后写入工作区图。
        </p>
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">描述</label>
        <Input
          v-model="form.description"
          placeholder="规则语义说明"
          data-testid="rule-form-description"
        />
      </div>
      <p v-if="formError" class="text-sm text-destructive" data-testid="rule-form-error">
        {{ formError }}
      </p>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <Button
          variant="outline"
          size="sm"
          data-testid="rule-form-cancel"
          @click="emit('update:open', false)"
        >
          取消
        </Button>
        <Button size="sm" :disabled="submitting" data-testid="rule-form-submit" @click="submit">
          {{ submitting ? "保存中..." : isEdit ? "保存修改" : "创建规则" }}
        </Button>
      </div>
    </template>
  </Modal>
</template>
