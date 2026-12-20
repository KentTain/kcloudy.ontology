<script lang="ts" setup>
/**
 * 术语关联弹窗：管理当前术语与其他术语的类型化关系边（relatedTerms）。
 * 关系类型取租户注册表（glossaryTermRelationSettings，含自定义类型如 impacts），
 * 建边走平台后端 POST/DELETE /glossaryTerms/{id}/relatedTerms。
 */
import { Loader2Icon, PlusIcon, Trash2Icon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { toast } from "vue-sonner";

import { Select } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  type GlossaryTerm,
  type GlossaryTermRelationType,
  metadataClient,
} from "@/ontology/api/om";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import {
  relationTypeDisplayName,
  termDetailPath,
  termDisplayName,
} from "./glossary-term-detail-types";

const props = defineProps<{
  open: boolean;
  term: GlossaryTerm | null;
}>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "changed"): void;
}>();

const messageBox = useMessageBox();

interface RelationRow {
  relationType?: string;
  term?: GlossaryTerm;
  termId: string;
}

const rows = ref<RelationRow[]>([]);
const relationTypes = ref<GlossaryTermRelationType[]>([]);
const loading = ref(false);
const submitting = ref(false);
const removingId = ref<string | null>(null);
const relationType = ref("relatedTo");
const targets = ref<TagLabelOption[]>([]);

const relationTypeOptions = computed(() => {
  const options = relationTypes.value.map((type) => ({
    label: type.displayName?.trim() || type.name,
    value: type.name,
  }));
  if (!options.some((option) => option.value === relationType.value)) {
    options.unshift({ label: relationType.value, value: relationType.value });
  }
  return options;
});

const excludeFqns = computed(() =>
  props.term?.fullyQualifiedName ? [props.term.fullyQualifiedName] : []
);

watch(
  () => props.open,
  (open) => {
    if (!open) {
      return;
    }
    relationType.value = "relatedTo";
    targets.value = [];
    void loadRelationTypes();
    void loadRelations();
  }
);

async function loadRelationTypes() {
  try {
    const settings = await metadataClient.api.settings.getGlossaryTermRelationSettings();
    relationTypes.value = settings.relationTypes ?? [];
  } catch {
    relationTypes.value = [];
  }
}

async function loadRelations() {
  const current = props.term;
  if (!current?.id) {
    return;
  }
  loading.value = true;
  try {
    const response = await metadataClient.api.glossary.listGlossaryTermRelations(current.id);
    const edges = response.data ?? [];
    const termMap = new Map<string, GlossaryTerm>();
    const ids = [...new Set(edges.map((edge) => edge.termId).filter(Boolean))];
    if (ids.length) {
      const detail = await metadataClient.api.glossary.getGlossaryTermsByIds(ids);
      for (const item of detail.data ?? []) {
        if (item.id) {
          termMap.set(item.id, item);
        }
      }
    }
    rows.value = edges.map((edge) => ({
      relationType: edge.relationType,
      term: termMap.get(edge.termId),
      termId: edge.termId,
    }));
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "术语关联加载失败");
  } finally {
    loading.value = false;
  }
}

async function submitAdd() {
  const current = props.term;
  const selected = targets.value;
  if (!current?.id || selected.length === 0 || submitting.value) {
    return;
  }
  submitting.value = true;
  let saved = 0;
  try {
    for (const option of selected) {
      const targetId = (option.raw as GlossaryTerm | undefined)?.id;
      if (!targetId) {
        toast.error(`「${option.label}」缺少术语 ID，已跳过`);
        continue;
      }
      try {
        await metadataClient.api.glossary.addGlossaryTermRelation(current.id, {
          relationType: relationType.value,
          termId: targetId,
        });
        saved += 1;
      } catch (error) {
        toast.error(
          `「${option.label}」保存失败：${error instanceof Error ? error.message : "未知错误"}`
        );
      }
    }
    if (saved > 0) {
      toast.success(`已保存 ${saved} 条术语关联`);
      targets.value = [];
      await loadRelations();
      emit("changed");
    }
  } finally {
    submitting.value = false;
  }
}

function confirmRemove(row: RelationRow) {
  const current = props.term;
  if (!current?.id || !row.termId) {
    return;
  }
  const targetName = row.term ? termDisplayName(row.term) : row.termId;
  messageBox.value?.open({
    beforeClose: (action, done) => {
      if (action !== "confirm") {
        done();
        return;
      }
      void (async () => {
        removingId.value = row.termId;
        try {
          await metadataClient.api.glossary.removeGlossaryTermRelation(
            current.id as string,
            row.termId as string
          );
          toast.success("术语关联已删除");
          done();
          await loadRelations();
          emit("changed");
        } catch (error) {
          toast.error(error instanceof Error ? error.message : "删除失败");
          done();
        } finally {
          removingId.value = null;
        }
      })();
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确认删除与术语「${targetName}」的全部关系边？该操作会同时移除双方向（含对端发起）的关联。`,
    title: "删除术语关联",
    type: "warning",
  });
}
</script>

<template>
  <Dialog :open="open" @update:open="(value) => emit('update:open', value)">
    <DialogContent class="flex max-h-[85vh] flex-col gap-0 p-0 sm:max-w-2xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <DialogTitle>相关术语</DialogTitle>
        <DialogDescription>
          管理术语「{{ term?.displayName || term?.name || "--" }}」与其他术语的类型化关系，关系类型由关系类型注册表约束。
        </DialogDescription>
      </DialogHeader>

      <div class="min-h-0 flex-1 overflow-y-auto px-6 py-4">
        <div class="rounded-lg border" data-testid="term-relations-list">
          <div class="flex items-center justify-center py-8 text-sm text-muted-foreground" v-if="loading">
            <Loader2Icon class="mr-2 size-4 animate-spin" /> 加载中...
          </div>
          <div class="py-8 text-center text-sm text-muted-foreground" v-else-if="!rows.length">暂无相关术语</div>
          <div class="divide-y" v-else>
            <div
              class="flex min-h-11 items-center justify-between gap-3 px-4 py-2"
              v-for="(row, index) in rows"
              :key="`${row.termId}-${row.relationType}-${index}`">
              <RouterLink
                class="min-w-0 flex-1 truncate text-sm text-primary hover:underline"
                v-if="row.term?.fullyQualifiedName"
                :to="termDetailPath(row.term.fullyQualifiedName)">
                {{ termDisplayName(row.term) }}
              </RouterLink>
              <span class="min-w-0 flex-1 truncate text-sm" v-else>{{ row.term ? termDisplayName(row.term) : row.termId }}</span>
              <Badge class="h-6 shrink-0 rounded-lg px-2 leading-5" data-testid="relation-type-badge" variant="outline">
                {{ relationTypeDisplayName(row.relationType, relationTypes) }}
              </Badge>
              <Button
                class="shrink-0 text-destructive"
                :data-testid="`remove-relation-${index}`"
                :disabled="removingId === row.termId"
                size="sm"
                variant="ghost"
                @click="confirmRemove(row)">
                <Trash2Icon class="size-3.5" />
              </Button>
            </div>
          </div>
        </div>

        <div class="mt-4 space-y-3 rounded-lg border p-4" data-testid="add-relation-form">
          <div class="flex items-center gap-2 text-sm font-medium">
            <PlusIcon class="size-4" /> 新增关联
          </div>
          <div class="space-y-1.5">
            <p class="text-[13px] font-medium text-muted-foreground">关系类型</p>
            <Select
              v-model="relationType"
              :options="relationTypeOptions"
              data-testid="relation-type-select"
              trigger-class="w-full" />
          </div>
          <div class="space-y-1.5">
            <p class="text-[13px] font-medium text-muted-foreground">目标术语（可多选，保存时按所选关系类型逐条建边）</p>
            <GlossaryTermPicker
              empty-text="暂无可关联术语"
              :exclude-fqns="excludeFqns"
              placeholder="选择目标术语"
              v-model="targets" />
          </div>
        </div>
      </div>

      <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
        <Button variant="outline" size="sm" @click="emit('update:open', false)">关闭</Button>
        <Button
          data-testid="add-relation-save"
          :disabled="submitting || targets.length === 0"
          size="sm"
          @click="submitAdd">
          {{ submitting ? "保存中..." : "保存" }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
