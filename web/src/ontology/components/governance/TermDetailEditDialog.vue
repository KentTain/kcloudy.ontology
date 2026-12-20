<script setup lang="ts">
/**
 * 术语细节编辑弹窗（C10 余项 B5）：synonyms/reviewers/references 三字段
 * 编辑后经 JSON Patch 顶层键提交（原值缺失 add、已有 replace、清空 remove——C3 铁律）。
 */

import { ref, watch } from "vue";

import { Button, Input, Modal, PeopleSelect } from "@/components";
import { notifyError, notifySuccess } from "@/framework/utils/feedback";
import type { JsonPatchOperation } from "@/ontology/api/shared/entityEngine";
import { patchEntityByName } from "@/ontology/api/shared/entityEngine";
import type { GlossaryTerm } from "@/ontology/types";

const props = defineProps<{
  open: boolean;
  term: GlossaryTerm | null;
}>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "saved"): void;
}>();

/** 按原值有无推导 op（空值 + 原值存在 → remove；有值 → add/replace） */
function fieldOp(oldValue: unknown, newValue: unknown, key: string): JsonPatchOperation | null {
  const isEmpty = newValue == null || (Array.isArray(newValue) && newValue.length === 0);
  const oldExists = oldValue != null && (Array.isArray(oldValue) ? oldValue.length > 0 : true);
  if (isEmpty) {
    return oldExists ? { op: "remove", path: `/${key}` } : null;
  }
  return { op: oldExists ? "replace" : "add", path: `/${key}`, value: newValue };
}

const synonymText = ref("");
const reviewerIds = ref<string[]>([]);
const reviewerUsers = ref<{ id: string; name?: string }[]>([]);
const references = ref<{ name: string; endpoint?: string }[]>([]);
const submitting = ref(false);

/** 评审人 change 落到 script（模板内联箭头函数不支持参数类型注解，vue-tsc 解析失败） */
function handleReviewerChange(_ids: string[], users: { id: string; name?: string }[]) {
  reviewerUsers.value = users;
}

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    synonymText.value = (props.term?.synonyms ?? []).join(", ");
    reviewerIds.value = (props.term?.reviewers ?? []).map((r) => r.id);
    reviewerUsers.value = (props.term?.reviewers ?? []).map((r) => ({
      id: r.id,
      name: r.displayName || r.name,
    }));
    references.value = (props.term?.references ?? []).map((r) => ({ ...r }));
  },
  { immediate: true }
);

function addReference() {
  references.value.push({ name: "", endpoint: "" });
}

function removeReference(index: number) {
  references.value.splice(index, 1);
}

async function handleSubmit() {
  const term = props.term;
  if (!term || submitting.value) return;
  if (references.value.some((r) => !r.name.trim())) {
    notifyError("引用资源名称不能为空");
    return;
  }
  const synonyms = synonymText.value
    .split(/[,，]/)
    .map((s) => s.trim())
    .filter(Boolean);
  const reviewers = reviewerIds.value.map((id) => {
    const user = reviewerUsers.value.find((u) => u.id === id);
    return { id, name: user?.name || id, type: "user" };
  });
  const refs = references.value
    .filter((r) => r.name.trim())
    .map((r) => ({ name: r.name.trim(), endpoint: r.endpoint?.trim() || undefined }));

  const operations = [
    fieldOp(term.synonyms, synonyms, "synonyms"),
    fieldOp(term.reviewers, reviewers, "reviewers"),
    fieldOp(term.references, refs, "references"),
  ].filter((op): op is JsonPatchOperation => op !== null);
  if (!operations.length) {
    emit("update:open", false);
    return;
  }

  submitting.value = true;
  try {
    await patchEntityByName("glossaryTerms", term.fullyQualifiedName, operations);
    notifySuccess("术语细节已更新");
    emit("update:open", false);
    emit("saved");
  } catch (error) {
    notifyError(`更新失败: ${error instanceof Error ? error.message : String(error)}`);
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="编辑术语细节"
    data-testid="term-detail-edit-dialog"
    @update:model-value="(value: boolean) => emit('update:open', value)"
  >
    <div class="space-y-4">
      <div>
        <label class="mb-1 block text-xs font-medium">同义词（逗号分隔）</label>
        <Input
          v-model="synonymText"
          data-testid="term-synonyms-input"
          placeholder="如：数据表, 物理表"
        />
      </div>
      <div>
        <label class="mb-1 block text-xs font-medium">评审人</label>
        <PeopleSelect
          v-model="reviewerIds"
          multiple
          placeholder="选择评审人"
          data-testid="term-reviewers-select"
          @change="handleReviewerChange"
        />
      </div>
      <div>
        <div class="mb-1 flex items-center justify-between">
          <label class="block text-xs font-medium">引用资源</label>
          <Button variant="ghost" size="sm" data-testid="add-reference" @click="addReference">
            添加引用
          </Button>
        </div>
        <div
          v-for="(reference, index) in references"
          :key="index"
          class="mb-2 flex items-center gap-2"
          :data-testid="`reference-row-${index}`"
        >
          <Input v-model="reference.name" placeholder="名称（如 Wiki）" class="w-36" />
          <Input v-model="reference.endpoint" placeholder="链接 endpoint" class="flex-1" />
          <Button
            variant="ghost"
            size="sm"
            :data-testid="`remove-reference-${index}`"
            @click="removeReference(index)"
          >
            删除
          </Button>
        </div>
        <p v-if="!references.length" class="text-xs text-muted-foreground">暂无引用资源</p>
      </div>
    </div>
    <template #footer>
      <Button variant="outline" :disabled="submitting" @click="emit('update:open', false)">
        取消
      </Button>
      <Button :disabled="submitting" data-testid="submit-term-detail" @click="handleSubmit">
        保存
      </Button>
    </template>
  </Modal>
</template>
