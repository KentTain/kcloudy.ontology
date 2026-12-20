<script lang="ts" setup>
import { Loader2Icon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { metadataClient, type TableColumn } from "@/ontology/api/om";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import {
  normalizeTagForSubmit,
  tagOptionsFromLabels,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import {
  COLUMN_CONSTRAINT_OPTIONS,
  type ColumnConstraintOption,
  type ColumnConstraintOptionValue,
  columnDescription,
} from "./database-table-schema-utils";

const props = defineProps<{
  column?: TableColumn;
  open: boolean;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [];
}>();

const saving = ref(false);
const displayName = ref("");
const description = ref("");
const constraintDraft = ref<ColumnConstraintOption | null>(null);
const tagDraft = ref<TagLabelOption[]>([]);
const glossaryDraft = ref<TagLabelOption[]>([]);

const columnFqn = computed(() => props.column?.fullyQualifiedName || props.column?.name);

watch(
  () => [props.column, props.open],
  () => {
    if (!props.open) {
      return;
    }
    displayName.value = props.column?.displayName || "";
    description.value = props.column ? columnDescription(props.column) : "";
    constraintDraft.value = columnConstraintOptionFromValue(props.column?.constraint);
    tagDraft.value = tagOptionsFromLabels(
      (props.column?.tags ?? []).filter((tag) => tag.source !== "Glossary")
    );
    glossaryDraft.value = tagOptionsFromLabels(
      (props.column?.tags ?? []).filter((tag) => tag.source === "Glossary")
    );
  },
  { immediate: true }
);

async function save() {
  const fqn = columnFqn.value;
  if (!fqn) {
    return;
  }

  saving.value = true;
  try {
    await metadataClient.api.table.patchColumn(fqn, {
      constraint: constraintDraft.value?.value,
      description: description.value.trim() || undefined,
      displayName: displayName.value.trim() || undefined,
      tags: [
        ...tagDraft.value.map((option) => normalizeTagForSubmit(option.tag)),
        ...glossaryDraft.value.map((option) => normalizeTagForSubmit(option.tag)),
      ],
    });
    toast.success("列已更新");
    emit("saved");
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "列保存失败");
  } finally {
    saving.value = false;
  }
}

function columnConstraintOptionFromValue(value?: string) {
  return (
    COLUMN_CONSTRAINT_OPTIONS.find(
      (option) => option.value === normalizeColumnConstraintValue(value)
    ) ?? null
  );
}

function normalizeColumnConstraintValue(value?: string): ColumnConstraintOptionValue | undefined {
  const normalized = value?.trim().toUpperCase();
  if (
    normalized === "NULL" ||
    normalized === "NOT_NULL" ||
    normalized === "UNIQUE" ||
    normalized === "PRIMARY_KEY"
  ) {
    return normalized;
  }
  return undefined;
}
</script>

<template>
  <Dialog :open="open" @update:open="(value) => $emit('update:open', value)">
    <DialogContent class="sm:max-w-2xl">
      <DialogHeader>
        <DialogTitle>编辑列</DialogTitle>
        <DialogDescription>{{ column?.fullyQualifiedName || column?.name || "-" }}</DialogDescription>
      </DialogHeader>

      <div class="grid gap-4">
        <div class="grid gap-2">
          <label class="text-sm font-medium">显示名</label>
          <Input placeholder="请输入显示名" v-model="displayName" :disabled="saving" />
        </div>

        <div class="grid gap-2">
          <label class="text-sm font-medium">描述</label>
          <Textarea class="min-h-18" placeholder="请输入描述" v-model="description" :disabled="saving" />
        </div>

        <div class="grid gap-2">
          <label class="text-sm font-medium">约束类型</label>
          <UniversalSelect clearable placeholder="请选择约束类型" v-model="constraintDraft" :disabled="saving" :options="COLUMN_CONSTRAINT_OPTIONS" />
        </div>

        <div class="grid gap-2">
          <label class="text-sm font-medium">标签</label>
          <TagPicker v-model="tagDraft" :disabled="saving" />
        </div>

        <div class="grid gap-2">
          <label class="text-sm font-medium">术语</label>
          <GlossaryTermPicker v-model="glossaryDraft" :disabled="saving" />
        </div>
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" :disabled="saving" @click="$emit('update:open', false)">取消</Button>
        <Button type="button" :disabled="saving" @click="save">
          <Loader2Icon class="size-4 animate-spin" v-if="saving" />
          保存
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
