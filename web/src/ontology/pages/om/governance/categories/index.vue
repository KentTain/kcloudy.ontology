<script lang="ts" setup>
import { AnimatePresence, Motion } from "motion-v";
import { onMounted, ref } from "vue";
import { toast } from "vue-sonner";

import { type Classification, metadataClient, type Tag } from "@/ontology/api/om";
import CategoriesSideNav from "@/ontology/components/om/governance/categories/CategoriesSideNav.vue";
import ClassificationDetails from "@/ontology/components/om/governance/categories/ClassificationDetails.vue";
import ClassificationFormDialog from "@/ontology/components/om/governance/categories/ClassificationFormDialog.vue";
import {
  buildJsonPatch,
  categoryDisplayName,
  isSystemProvider,
  normalizeFqn,
} from "@/ontology/components/om/governance/categories/category-utils";
import TagFormDialog from "@/ontology/components/om/governance/categories/TagFormDialog.vue";
import TagsTable from "@/ontology/components/om/governance/categories/TagsTable.vue";
import { useCategories } from "@/ontology/components/om/governance/categories/use-categories";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

const {
  classifications,
  currentClassification,
  listError,
  listLoading,
  loadClassificationDetail,
  loadClassifications,
  selectedClassificationFqn,
  selectClassification,
  sideBarOpen,
  toggleSidebar,
} = useCategories();

const messageBox = useMessageBox();
const classificationDialogRef = ref<InstanceType<typeof ClassificationFormDialog>>();
const tagDialogRef = ref<InstanceType<typeof TagFormDialog>>();
const tagsTableRef = ref<InstanceType<typeof TagsTable>>();

onMounted(() => {
  void loadClassifications({ selectFirst: true });
});

function openCreateClassification() {
  classificationDialogRef.value?.openCreateDialog();
}

function openEditClassification(classification?: Classification) {
  const target = classification ?? currentClassification.value;
  if (target) {
    classificationDialogRef.value?.openEditDialog(target);
  }
}

async function openCreateTag(classification?: Classification) {
  let target = classification ?? currentClassification.value;
  if (!target) {
    toast.error("请先选择分类");
    return;
  }

  if (target.disabled) {
    toast.warning("分类已禁用，无法新增标签");
    return;
  }

  const targetFqn = normalizeFqn(target);
  if (targetFqn && targetFqn !== selectedClassificationFqn.value) {
    await selectClassification(targetFqn);
    target = currentClassification.value ?? target;
  }

  tagDialogRef.value?.openCreateDialog();
}

function openEditTag(tag: Tag) {
  if (currentClassification.value?.disabled) {
    toast.warning("分类已禁用，无法编辑标签");
    return;
  }

  tagDialogRef.value?.openEditDialog(tag);
}

async function onClassificationSaved(classification: Classification) {
  await loadClassifications({
    preferredFqn: normalizeFqn(classification),
    selectFirst: true,
  });
}

async function onTagSaved() {
  await refreshCurrentClassificationState();
  await tagsTableRef.value?.refresh(true);
}

async function refreshCurrentClassificationState() {
  await Promise.all([
    loadClassificationDetail(),
    loadClassifications({
      preferredFqn: selectedClassificationFqn.value,
      selectFirst: true,
    }),
  ]);
}

async function toggleClassificationDisabled(classification?: Classification) {
  const target = classification ?? currentClassification.value;
  if (!target?.id) {
    return;
  }

  const targetFqn = normalizeFqn(target);
  const patch = buildJsonPatch(target as unknown as Record<string, unknown>, {
    disabled: !target.disabled,
  });

  try {
    await metadataClient.api.categories.patchClassification(target.id, patch);
    toast.success(target.disabled ? "分类已启用" : "分类已禁用");
    if (targetFqn === selectedClassificationFqn.value) {
      await refreshCurrentClassificationState();
    } else {
      await loadClassifications({
        preferredFqn: selectedClassificationFqn.value,
        selectFirst: true,
      });
    }
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "更新分类状态失败");
  }
}

function confirmDeleteClassification(classification?: Classification) {
  const target = classification ?? currentClassification.value;
  if (!target?.id) {
    return;
  }

  const targetFqn = normalizeFqn(target);
  if (isSystemProvider(target)) {
    toast.warning("系统分类不允许删除");
    return;
  }

  const targetId = target.id;
  messageBox.value?.open({
    beforeClose: (action, done) => {
      if (action !== "confirm") {
        done();
        return;
      }

      void (async () => {
        try {
          await metadataClient.api.categories.deleteClassification(targetId);
          toast.success("分类已删除");
          done();
          await loadClassifications({
            preferredFqn:
              targetFqn === selectedClassificationFqn.value
                ? undefined
                : selectedClassificationFqn.value,
            selectFirst: true,
          });
        } catch (error) {
          toast.error(error instanceof Error ? error.message : "删除分类失败");
          done();
        }
      })();
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确认删除分类 <strong>${categoryDisplayName(target)}</strong>？该操作会递归删除分类下标签，且不可恢复。`,
    title: "删除分类",
    type: "warning",
  });
}

async function toggleTagDisabled(tag: Tag) {
  if (currentClassification.value?.disabled) {
    toast.warning("分类已禁用，无法更新标签");
    return;
  }

  if (!tag.id) {
    toast.error("标签缺少 ID，无法更新");
    return;
  }

  const patch = buildJsonPatch(tag as unknown as Record<string, unknown>, {
    disabled: !tag.disabled,
  });

  try {
    await metadataClient.api.categories.patchTag(tag.id, patch);
    toast.success(tag.disabled ? "标签已启用" : "标签已禁用");
    await tagsTableRef.value?.refresh(false, true);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "更新标签状态失败");
  }
}

function confirmDeleteTag(tag: Tag) {
  if (currentClassification.value?.disabled) {
    toast.warning("分类已禁用，无法删除标签");
    return;
  }

  if (isSystemProvider(tag)) {
    toast.warning("系统标签不允许删除");
    return;
  }

  if (!tag.id) {
    toast.error("标签缺少 ID，无法删除");
    return;
  }

  const tagId = tag.id;
  messageBox.value?.open({
    beforeClose: (action, done) => {
      if (action !== "confirm") {
        done();
        return;
      }

      void (async () => {
        try {
          await metadataClient.api.categories.deleteTag(tagId);
          toast.success("标签已删除");
          done();
          await onTagSaved();
        } catch (error) {
          toast.error(error instanceof Error ? error.message : "删除标签失败");
          done();
        }
      })();
    },
    cancelText: "取消",
    confirmText: "删除",
    content: `确认删除标签 <strong>${categoryDisplayName(tag)}</strong>？该操作不可恢复。`,
    title: "删除标签",
    type: "warning",
  });
}

void [
  AnimatePresence,
  CategoriesSideNav,
  ClassificationDetails,
  ClassificationFormDialog,
  Motion,
  TagFormDialog,
  TagsTable,
  classificationDialogRef,
  classifications,
  confirmDeleteClassification,
  confirmDeleteTag,
  currentClassification,
  listError,
  listLoading,
  loadClassifications,
  onClassificationSaved,
  onTagSaved,
  openCreateClassification,
  openCreateTag,
  openEditClassification,
  openEditTag,
  selectedClassificationFqn,
  selectClassification,
  sideBarOpen,
  tagDialogRef,
  tagsTableRef,
  toggleClassificationDisabled,
  toggleSidebar,
  toggleTagDisabled,
];
</script>

<template>
  <main class="relative h-full overflow-hidden bg-muted/60">
    <div class="flex h-full min-h-0 overflow-hidden p-4">
      <AnimatePresence>
        <Motion
          as="div"
          class="h-full overflow-hidden"
          exit="closed"
          :animate="sideBarOpen ? 'open' : 'closed'"
          :initial="false"
          :variants="{ closed: { width: 0 }, open: { width: 316 } }">
          <div class="flex h-full w-79 min-w-79">
            <CategoriesSideNav
              :classifications="classifications"
              :error="listError"
              :loading="listLoading"
              :selected-fqn="selectedClassificationFqn"
              @add="openCreateClassification"
              @add-tag="openCreateTag"
              @delete="confirmDeleteClassification"
              @edit="openEditClassification"
              @retry="loadClassifications({ selectFirst: true })"
              @select="selectClassification"
              @toggle-disabled="toggleClassificationDisabled" />
            <div class="w-4"></div>
          </div>
        </Motion>
      </AnimatePresence>

      <section class="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg bg-background shadow-xs">
        <ClassificationDetails
          :classification="currentClassification"
          @add-tag="openCreateTag"
          @delete="confirmDeleteClassification"
          @edit="openEditClassification"
          @toggle-disabled="toggleClassificationDisabled"
          @toggle-sidebar="toggleSidebar" />
        <TagsTable
          ref="tagsTableRef"
          :classification="currentClassification"
          @delete="confirmDeleteTag"
          @edit="openEditTag"
          @toggle-disabled="toggleTagDisabled" />
      </section>
    </div>

    <ClassificationFormDialog ref="classificationDialogRef" @saved="onClassificationSaved" />
    <TagFormDialog ref="tagDialogRef" :classification="currentClassification" @saved="onTagSaved" />
  </main>
</template>
