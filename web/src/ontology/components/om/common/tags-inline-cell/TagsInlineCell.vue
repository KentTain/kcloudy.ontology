<script lang="ts" setup>
/**
 * 资产表格标签/术语列行内编辑单元（连接库服务链统一列项）：
 * 展示态为 Badge 摘要（首条 + +N tooltip），canEdit 时 hover 显铅笔进入
 * 编辑态（TagPicker/GlossaryTermPicker 草稿 + 保存/取消）。tags 数组为
 * 标签/术语/系统条目（Tier./Certification.）混合承载，保存时合成完整
 * 数组（本通道重写 + 其余条目原样保留）后 emit save，PATCH 由表格层处理。
 */
import { Check, Pencil, X } from "@lucide/vue";
import { computed, ref, watch } from "vue";

import { Badge, Button, SmartTooltip } from "@/components";
import type { SettingsTagLabel, TagLabel } from "@/ontology/api/om";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import {
  normalizeTagForSubmit,
  type TagLabelOption,
  tagLabelDisplayName,
  tagOptionsFromLabels,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";

const props = withDefaults(
  defineProps<{
    /** 列通道：tags=分类标签，glossary=业务术语 */
    kind: "tags" | "glossary";
    /** 实体完整 tags 数组（组件内部按通道拆分与合成） */
    tags?: SettingsTagLabel[];
    /** 写权限；false 不渲染编辑入口 */
    canEdit?: boolean;
    /** 外部保存中（禁用编辑入口与按钮） */
    saving?: boolean;
  }>(),
  {
    canEdit: false,
    saving: false,
    tags: undefined,
  }
);

const emit = defineEmits<{ save: [nextTags: TagLabel[]] }>();

const editing = ref(false);
const draft = ref<TagLabelOption[]>([]);

const isSystemTag = (tag: SettingsTagLabel) => {
  const fqn = (tag.tagFQN || tag.name || "").toLowerCase();
  return fqn.startsWith("tier.") || fqn.startsWith("certification.");
};

const visibleTags = computed(() => {
  const all = props.tags ?? [];
  return props.kind === "glossary"
    ? all.filter((tag) => tag.source === "Glossary")
    : all.filter((tag) => tag.source !== "Glossary" && !isSystemTag(tag));
});

const firstTag = computed(() => visibleTags.value[0]);
const restTags = computed(() => visibleTags.value.slice(1));

function tagLabel(tag?: SettingsTagLabel) {
  return tagLabelDisplayName(tag, "-");
}

watch(
  () => [props.tags, props.kind],
  () => {
    if (editing.value) {
      draft.value = tagOptionsFromLabels(visibleTags.value as TagLabel[]);
    }
  }
);

function startEdit() {
  draft.value = tagOptionsFromLabels(visibleTags.value as TagLabel[]);
  editing.value = true;
}

function cancelEdit() {
  editing.value = false;
}

function saveDraft() {
  const retained = (props.tags ?? []).filter((tag) => {
    if (props.kind === "glossary") {
      return tag.source !== "Glossary";
    }
    return tag.source === "Glossary" || isSystemTag(tag);
  });
  const nextTags: TagLabel[] = [
    ...draft.value.map((option) => normalizeTagForSubmit(option.tag)),
    ...retained.map((tag) => normalizeTagForSubmit(tag as TagLabel)),
  ];
  editing.value = false;
  emit("save", nextTags);
}
</script>

<template>
  <div class="group/cell flex min-w-0 items-center gap-1" :data-testid="`tags-inline-cell-${kind}`">
    <!-- 展示态 -->
    <template v-if="!editing">
      <span v-if="!visibleTags.length" class="text-sm text-muted-foreground">-</span>
      <template v-else>
        <Badge
          class="h-6 max-w-28 justify-start truncate rounded-lg px-2 leading-5"
          :title="tagLabel(firstTag)"
          variant="outline"
        >
          {{ tagLabel(firstTag) }}
        </Badge>
        <SmartTooltip
          v-if="restTags.length"
          class="shrink-0"
          :content="visibleTags.map((tag) => tagLabel(tag)).join('、')"
          content-class="max-w-sm"
          content-side="top"
        >
          <Badge class="h-6 cursor-default rounded-lg px-2 leading-5 text-muted-foreground" variant="secondary">
            +{{ restTags.length }}
          </Badge>
        </SmartTooltip>
      </template>
      <Button
        v-if="canEdit && !saving"
        aria-label="编辑"
        class="shrink-0 opacity-0 transition-opacity group-hover/cell:opacity-100"
        data-testid="tags-inline-cell-edit"
        size="icon-sm"
        variant="ghost"
        @click="startEdit"
      >
        <Pencil class="size-3.5" />
      </Button>
    </template>

    <!-- 编辑态 -->
    <template v-else>
      <div class="flex min-w-0 items-center gap-1" data-testid="tags-inline-cell-editor">
        <TagPicker
          v-if="kind === 'tags'"
          v-model="draft"
          class="min-w-20 flex-1"
          :disabled="saving"
          :same-width="false"
          :show-chevron="false"
          placeholder="选择标签"
        />
        <GlossaryTermPicker
          v-else
          v-model="draft"
          class="min-w-20 flex-1"
          :disabled="saving"
          :same-width="false"
          :show-chevron="false"
          placeholder="选择术语"
        />
        <Button
          :disabled="saving"
          aria-label="保存"
          class="shrink-0"
          data-testid="tags-inline-cell-save"
          size="icon-sm"
          @click="saveDraft"
        >
          <Check class="size-3.5" />
        </Button>
        <Button
          :disabled="saving"
          aria-label="取消"
          class="shrink-0"
          data-testid="tags-inline-cell-cancel"
          size="icon-sm"
          variant="outline"
          @click="cancelEdit"
        >
          <X class="size-3.5" />
        </Button>
      </div>
    </template>
  </div>
</template>
