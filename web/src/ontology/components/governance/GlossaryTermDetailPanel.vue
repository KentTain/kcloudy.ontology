<script setup lang="ts">
/**
 * 术语细节分区（C10 余项 B5）：synonyms/reviewers/references 只读展示 +
 * 「编辑细节」弹窗入口（glossaryTerm 详情概览区挂载）。
 */

import { ref } from "vue";

import { Badge, Button } from "@/components";
import TermDetailEditDialog from "@/ontology/components/governance/TermDetailEditDialog.vue";
import type { GlossaryTerm } from "@/ontology/types";

defineProps<{
  term: GlossaryTerm;
  canEdit: boolean;
}>();

const emit = defineEmits<(e: "saved") => void>();

const editOpen = ref(false);

function reviewerName(reviewer: { id: string; name?: string; displayName?: string }) {
  return reviewer.displayName || reviewer.name || reviewer.id;
}
</script>

<template>
  <div class="space-y-3" data-testid="term-detail-fields">
    <div class="flex items-start gap-4">
      <span class="w-20 shrink-0 pt-0.5 text-sm text-muted-foreground">同义词</span>
      <div class="flex flex-1 flex-wrap items-center gap-1">
        <Badge
          v-for="synonym in term.synonyms ?? []"
          :key="synonym"
          variant="outline"
          data-testid="term-synonym-badge"
        >
          {{ synonym }}
        </Badge>
        <span v-if="!term.synonyms?.length" class="text-sm text-muted-foreground">暂无</span>
      </div>
    </div>
    <div class="flex items-start gap-4">
      <span class="w-20 shrink-0 pt-0.5 text-sm text-muted-foreground">评审人</span>
      <div class="flex-1 text-sm">
        <template v-if="term.reviewers?.length">
          <span
            v-for="reviewer in term.reviewers"
            :key="reviewer.id"
            class="mr-2 inline-flex items-center gap-1"
            data-testid="term-reviewer-item"
          >
            {{ reviewerName(reviewer) }}
          </span>
        </template>
        <span v-else class="text-muted-foreground">暂无</span>
      </div>
    </div>
    <div class="flex items-start gap-4">
      <span class="w-20 shrink-0 pt-0.5 text-sm text-muted-foreground">引用资源</span>
      <div class="flex-1 space-y-1">
        <a
          v-for="reference in term.references ?? []"
          :key="reference.name"
          :href="reference.endpoint"
          target="_blank"
          rel="noopener"
          class="block text-sm text-primary underline-offset-2 hover:underline"
          :data-testid="`term-reference-${reference.name}`"
        >
          {{ reference.name }}
        </a>
        <span v-if="!term.references?.length" class="text-sm text-muted-foreground">暂无</span>
      </div>
    </div>
    <div v-if="canEdit">
      <Button
        variant="outline"
        size="sm"
        data-testid="open-term-detail-edit"
        @click="editOpen = true"
      >
        编辑细节
      </Button>
    </div>
    <TermDetailEditDialog
      v-model:open="editOpen"
      :term="term"
      @saved="emit('saved')"
    />
  </div>
</template>
