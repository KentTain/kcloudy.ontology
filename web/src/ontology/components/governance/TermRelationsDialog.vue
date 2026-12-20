<script setup lang="ts">
/**
 * 术语关联弹窗（C9 A4）：列出当前术语的 termRelation 边，支持新增/删除。
 * 关系类型为后端 SYSTEM_RELATION_TYPE_CODES 12 类种子枚举。
 */

import { Trash2 } from "@lucide/vue";
import { ref, watch } from "vue";

import { Button, Modal, Select } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  addRelatedTerm,
  listRelatedTerms,
  RELATION_TYPES,
  removeRelatedTerm,
  type TermRelationType,
} from "@/ontology/api/governance/glossary";
import type { GlossaryTerm } from "@/ontology/types";

const props = defineProps<{
  /** 弹窗开关（model-value 绑定，无 confirm API） */
  open: boolean;
  /** 当前术语 */
  term: GlossaryTerm | null;
  /** 可选目标术语（已加载全量术语，客户端过滤自身） */
  terms: GlossaryTerm[];
}>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "changed"): void;
}>();

/** 关系类型中文标签 */
const RELATION_LABELS: Record<TermRelationType, string> = {
  relatedTo: "相关 (relatedTo)",
  synonymOf: "同义 (synonymOf)",
  antonymOf: "反义 (antonymOf)",
  hypernymOf: "上位 (hypernymOf)",
  hyponymOf: "下位 (hyponymOf)",
  partOf: "部分 (partOf)",
  hasPart: "包含部分 (hasPart)",
  calculatedFrom: "计算自 (calculatedFrom)",
  usedToCalculate: "用于计算 (usedToCalculate)",
  seeAlso: "另见 (seeAlso)",
  subClassOf: "子类 (subClassOf)",
  superClassOf: "超类 (superClassOf)",
};

const relations = ref<{ fromId: string; toId: string; relationType: string }[]>([]);
const loading = ref(false);
const submitting = ref(false);
const relationType = ref<TermRelationType>("relatedTo");
const targetTermId = ref<string | null>(null);

/** 目标术语选项：排除自身（从已加载 terms 中选） */
const targetOptions = ref<{ label: string; value: string }[]>([]);
const relationTypeOptions = RELATION_TYPES.map((type) => ({
  value: type,
  label: RELATION_LABELS[type],
}));

async function loadRelations() {
  if (!props.term) return;
  loading.value = true;
  try {
    relations.value = await listRelatedTerms(props.term.id);
  } catch (error) {
    notifyError(getErrorMessage(error, "术语关联加载失败"));
  } finally {
    loading.value = false;
  }
}

watch(
  () => [props.open, props.term?.id] as const,
  ([open]) => {
    if (open && props.term) {
      relationType.value = "relatedTo";
      targetTermId.value = null;
      targetOptions.value = props.terms
        .filter((candidate) => candidate.id !== props.term!.id)
        .map((candidate) => ({
          value: candidate.id,
          label: `${candidate.displayName || candidate.name}（${candidate.fullyQualifiedName}）`,
        }));
      void loadRelations();
    }
  }
);

/** 目标 id → 展示名（列表渲染用） */
function termName(id: string): string {
  const found = props.terms.find((term) => term.id === id);
  return found ? found.displayName || found.name : id;
}

async function submitAdd() {
  if (!props.term || !targetTermId.value) {
    notifyError("请选择目标术语");
    return;
  }
  submitting.value = true;
  try {
    await addRelatedTerm(props.term.id, targetTermId.value, relationType.value);
    notifySuccess("术语关联已保存");
    targetTermId.value = null;
    await loadRelations();
    emit("changed");
  } catch (error) {
    notifyError(getErrorMessage(error, "保存失败"));
  } finally {
    submitting.value = false;
  }
}

async function handleRemove(relation: { fromId: string; toId: string; relationType: string }) {
  if (!props.term) return;
  try {
    await removeRelatedTerm(props.term.id, relation.toId);
    notifySuccess("术语关联已删除");
    await loadRelations();
    emit("changed");
  } catch (error) {
    notifyError(getErrorMessage(error, "删除失败"));
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="术语关联"
    size="lg"
    @update:model-value="(value) => emit('update:open', value)"
  >
    <div class="space-y-4 py-2">
      <div v-if="term" class="text-sm text-muted-foreground">
        管理术语「{{ term.displayName || term.name }}」与其他术语的关联（OM termRelation 边）。
      </div>

      <!-- 关联列表 -->
      <div class="rounded-lg border" data-testid="term-relations-list">
        <div v-if="loading" class="px-4 py-6 text-center text-sm text-muted-foreground">加载中...</div>
        <div
          v-else-if="!relations.length"
          class="px-4 py-6 text-center text-sm text-muted-foreground"
        >
          暂无关联术语
        </div>
        <div v-else class="max-h-64 divide-y overflow-auto">
          <div
            v-for="(relation, index) in relations"
            :key="`${relation.fromId}-${relation.toId}-${index}`"
            class="flex items-center justify-between gap-2 px-4 py-2 text-sm"
          >
            <span class="truncate">
              {{ termName(relation.toId) }}
              <span class="ml-1 text-xs text-muted-foreground">{{ relation.relationType }}</span>
            </span>
            <Button
              variant="ghost"
              size="sm"
              class="shrink-0 text-destructive"
              :data-testid="`remove-relation-${index}`"
              @click="handleRemove(relation)"
            >
              <Trash2 class="mr-1 h-3.5" /> 删除
            </Button>
          </div>
        </div>
      </div>

      <!-- 新增关联 -->
      <div class="space-y-2 rounded-lg border p-3" data-testid="add-relation-form">
        <div class="text-sm font-medium">新增关联</div>
        <div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <Select
            v-model="relationType"
            :options="relationTypeOptions"
            data-testid="relation-type-select"
          />
          <Select
            :model-value="targetTermId"
            :options="targetOptions"
            searchable
            placeholder="选择目标术语"
            data-testid="relation-target-select"
            @update:model-value="(value) => (targetTermId = (value as string | null) ?? null)"
          />
        </div>
        <div class="flex justify-end">
          <Button size="sm" :disabled="submitting || !targetTermId" data-testid="add-relation-save" @click="submitAdd">
            保存
          </Button>
        </div>
      </div>
    </div>
    <template #footer>
      <div class="flex w-full items-center justify-end gap-2">
        <Button variant="outline" size="sm" @click="emit('update:open', false)">关闭</Button>
      </div>
    </template>
  </Modal>
</template>
