<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="sm:max-w-2xl">
      <DialogHeader>
        <DialogTitle>语义推荐</DialogTitle>
        <DialogDescription>
          基于字段名、描述、术语与血缘信号做确定性评分，推荐目标本体属性（不落盘，采纳后创建 DRAFT 映射）。
        </DialogDescription>
      </DialogHeader>

      <div class="max-h-[60vh] overflow-y-auto">
        <div v-if="loading" class="py-10 text-center text-sm text-muted-foreground">推荐计算中...</div>
        <div v-else-if="suggestions.length === 0" class="py-10 text-center text-sm text-muted-foreground">
          {{ (columns ?? []).length === 0 ? "该表没有可推荐的列" : "没有可推荐的属性候选" }}
        </div>
        <div v-else class="flex flex-col gap-4">
          <div v-for="item in suggestions" :key="item.field" class="rounded-md border p-3">
            <div class="flex items-baseline gap-2">
              <span class="text-sm font-medium">{{ item.field }}</span>
              <span v-if="item.meaning" class="text-xs text-muted-foreground">{{ item.meaning }}</span>
            </div>
            <div v-if="item.candidates.length === 0" class="mt-2 text-xs text-muted-foreground">
              无候选属性
            </div>
            <div v-else class="mt-2 flex flex-col gap-1">
              <div
                v-for="candidate in item.candidates"
                :key="candidate.uri"
                class="flex items-center justify-between gap-2 rounded px-2 py-1 hover:bg-muted/50">
                <div class="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5">
                  <span class="text-sm">{{ candidate.label }}</span>
                  <Badge v-if="candidate.recommended" variant="default">推荐</Badge>
                  <span class="text-xs text-muted-foreground">
                    {{ (candidate.score * 100).toFixed(0) }}%
                  </span>
                  <span v-if="candidate.evidence.length" class="text-xs text-muted-foreground">
                    （{{ candidate.evidence.join("、") }}）
                  </span>
                </div>
                <Button
                  v-if="canWrite"
                  size="sm"
                  variant="outline"
                  :disabled="adoptingFields.has(item.field)"
                  data-testid="semantic-suggest-adopt"
                  @click="adopt(item, candidate)">
                  采纳
                </Button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <DialogFooter>
        <Button variant="outline" @click="close">关闭</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { computed, ref, shallowRef } from "vue";
import { toast } from "vue-sonner";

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
import { useUserStore } from "@/framework/stores";
import {
  createWorkspaceMapping,
  type MappingCandidate,
  type MappingSuggestion,
  suggestWorkspaceMappings,
  type WorkspaceMappingSuggestField,
} from "@/ontology/api/governance/workspaceMappings";
import type { TableColumn } from "@/ontology/api/om/schemas/table";

defineOptions({ name: "SemanticMappingSuggestDialog" });

const emit = defineEmits<{ saved: [] }>();

const props = defineProps<{
  tableFqn?: string;
  columns?: TableColumn[];
}>();

const userStore = useUserStore();
const canWrite = computed(() => userStore.hasPermission("ontology:mapping:write"));

const open = ref(false);
const loading = ref(false);
const suggestions = ref<MappingSuggestion[]>([]);
const adoptingFields = shallowRef(new Set<string>());

/** 列递归平铺为 suggest 字段（fqn 优先，术语取 Glossary 标签） */
function buildFields(): WorkspaceMappingSuggestField[] {
  const fields: WorkspaceMappingSuggestField[] = [];
  const walk = (items: TableColumn[], parentFqn: string) => {
    for (const column of items) {
      const fieldFqn = column.fullyQualifiedName || `${parentFqn}.${column.name}`;
      fields.push({
        name: fieldFqn,
        description: column.description || null,
        dataType: column.dataType || null,
        samples: [],
        glossaryTerms: (column.tags ?? [])
          .filter((tag) => tag.source === "Glossary")
          .map((tag) => tag.tagFQN || tag.name || tag.displayName || "")
          .filter(Boolean),
      });
      if (column.children?.length) {
        walk(column.children, fieldFqn);
      }
    }
  };
  walk(props.columns ?? [], props.tableFqn ?? "");
  return fields;
}

async function openDialog() {
  open.value = true;
  loading.value = true;
  suggestions.value = [];
  try {
    const result = await suggestWorkspaceMappings(buildFields());
    suggestions.value = result.suggestions;
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "推荐计算失败");
  } finally {
    loading.value = false;
  }
}

function close() {
  open.value = false;
}

function handleOpenChange(value: boolean) {
  if (!value) {
    close();
  }
}

async function adopt(item: MappingSuggestion, candidate: MappingCandidate) {
  const next = new Set(adoptingFields.value);
  next.add(item.field);
  adoptingFields.value = next;
  try {
    if (!candidate.uri) {
      toast.error("该候选缺少目标属性 URI，无法采纳");
      adoptingFields.value.delete(item.field);
      return;
    }
    await createWorkspaceMapping({
      sourceField: item.field,
      targetProperty: candidate.uri,
      status: "DRAFT",
    });
    toast.success(`已采纳为 DRAFT 映射：${candidate.label}`);
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "采纳失败");
  } finally {
    const after = new Set(adoptingFields.value);
    after.delete(item.field);
    adoptingFields.value = after;
  }
}

defineExpose({ openDialog });
</script>
