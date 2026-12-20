<script setup lang="ts">
/**
 * 列批量编辑弹窗（C8 6.1）：多选列 + 描述/tags 统一编辑 → 组 JSON Patch
 * ops 单次 PATCH /tables/{id}（原值缺失用 add、已有值变化用 replace——
 * 后端 replace 目标键须已存在）。未选中列禁用提交；失败展示后端错误不关窗。
 */
import { computed, ref } from "vue";
import { Button, Input, Modal } from "@/components";
import { getErrorMessage } from "@/framework/utils/feedback";
import { type JsonPatchOperation, patchEntityById } from "@/ontology/api/shared/entityEngine";

export interface BulkEditColumn {
  name: string;
  description?: string;
  tags?: string[];
  [key: string]: unknown;
}

const props = defineProps<{
  open: boolean;
  collection: string;
  tableId: string;
  columns: BulkEditColumn[];
}>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "refreshed"): void;
}>();

const selected = ref<string[]>([]);
const description = ref("");
const tagsInput = ref("");
const submitting = ref(false);
const errorText = ref("");

const canSubmit = computed(() => selected.value.length > 0 && !submitting.value);

function parseTags(): string[] {
  return tagsInput.value
    .split(/[,，]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

async function submit() {
  if (!canSubmit.value) return;
  const ops: JsonPatchOperation[] = [];
  const tags = parseTags();
  props.columns.forEach((column, index) => {
    if (!selected.value.includes(column.name)) return;
    if (description.value && column.description !== description.value) {
      ops.push(
        column.description === undefined
          ? { op: "add", path: `/columns/${index}/description`, value: description.value }
          : { op: "replace", path: `/columns/${index}/description`, value: description.value }
      );
    }
    if (tags.length) {
      ops.push(
        column.tags === undefined
          ? { op: "add", path: `/columns/${index}/tags`, value: tags }
          : { op: "replace", path: `/columns/${index}/tags`, value: tags }
      );
    }
  });
  if (!ops.length) {
    emit("update:open", false);
    return;
  }
  submitting.value = true;
  errorText.value = "";
  try {
    await patchEntityById(props.collection, props.tableId, ops);
    emit("refreshed");
    emit("update:open", false);
    selected.value = [];
    description.value = "";
    tagsInput.value = "";
  } catch (error) {
    errorText.value = getErrorMessage(error, "批量编辑失败");
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="批量编辑列"
    @update:model-value="(value: boolean) => emit('update:open', value)"
  >
    <div class="space-y-3 py-2 text-sm" data-testid="column-bulk-dialog">
      <div class="max-h-48 space-y-1 overflow-y-auto">
        <label
          v-for="column in columns"
          :key="column.name"
          class="flex items-center gap-2"
          :data-testid="`bulk-column-${column.name}`"
        >
          <input v-model="selected" type="checkbox" :value="column.name" />
          <span class="font-medium">{{ column.name }}</span>
          <span class="text-xs text-muted-foreground">
            {{ column.dataType ?? "" }}<template v-if="column.description"> · {{ column.description }}</template>
          </span>
        </label>
      </div>

      <div class="grid grid-cols-2 gap-3">
        <div>
          <label class="mb-1 block text-xs font-medium">统一描述</label>
          <Input
            v-model="description"
            placeholder="应用到选中列"
            data-testid="bulk-description-input"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">统一 tags（逗号分隔）</label>
          <Input v-model="tagsInput" placeholder="PII, Sensitive" data-testid="bulk-tags-input" />
        </div>
      </div>

      <p
        v-if="errorText"
        class="text-xs text-destructive"
        data-testid="bulk-edit-error"
      >
        {{ errorText }}
      </p>
    </div>
    <template #footer>
      <Button variant="outline" @click="emit('update:open', false)">取消</Button>
      <Button
        :disabled="!canSubmit"
        data-testid="submit-bulk-edit"
        @click="submit"
      >
        {{ submitting ? "提交中…" : `应用到 ${selected.length} 列` }}
      </Button>
    </template>
  </Modal>
</template>
