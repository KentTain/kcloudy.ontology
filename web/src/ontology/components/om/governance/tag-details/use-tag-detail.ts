import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";

import { ApiError, type Classification, metadataClient, type Tag } from "@/ontology/api/om";
import { buildTagDisabledPatch, classificationFqn, tagFqn } from "./tag-detail-types";

const TAG_DETAIL_FIELDS = ["owners", "reviewers", "domains", "usageCount", "children"];

export function useTagDetail(fqn: () => string) {
  const loading = ref(false);
  const errorMessage = ref("");
  const errorStatus = ref<number>();
  const tag = ref<Tag>();
  const parentClassification = ref<Classification>();
  const operating = ref(false);
  let requestId = 0;

  const entityFqn = computed(() => tagFqn(tag.value) || fqn());
  const parentFqn = computed(() => classificationFqn(tag.value?.classification));

  watch(
    fqn,
    () => {
      void loadDetails();
    },
    { immediate: true }
  );

  async function loadDetails(
    options: { clearOnError?: boolean; showLoading?: boolean; silent?: boolean } = {}
  ) {
    const currentFqn = fqn();
    const currentRequestId = ++requestId;
    if (!currentFqn) {
      tag.value = undefined;
      parentClassification.value = undefined;
      errorMessage.value = "标签路径不合法";
      errorStatus.value = undefined;
      return;
    }

    const showLoading = options.showLoading ?? true;
    const clearOnError = options.clearOnError ?? true;
    const silent = options.silent ?? false;
    if (showLoading) {
      loading.value = true;
    }
    if (!silent) {
      errorMessage.value = "";
      errorStatus.value = undefined;
    }

    try {
      const loadedTag = await metadataClient.api.categories.getTagByFqn(currentFqn, {
        fields: TAG_DETAIL_FIELDS,
      });
      if (currentRequestId !== requestId || fqn() !== currentFqn) {
        return;
      }

      tag.value = loadedTag;
      await loadParentClassification(loadedTag, currentRequestId);
    } catch (error) {
      if (currentRequestId !== requestId) {
        return;
      }
      if (clearOnError) {
        tag.value = undefined;
        parentClassification.value = undefined;
      }
      if (!silent) {
        errorStatus.value = error instanceof ApiError ? error.status : undefined;
        errorMessage.value = error instanceof Error ? error.message : "标签详情加载失败";
      }
    } finally {
      if (currentRequestId === requestId && showLoading) {
        loading.value = false;
      }
    }
  }

  async function refreshDetails() {
    await loadDetails({
      clearOnError: false,
      showLoading: false,
      silent: true,
    });
  }

  async function loadParentClassification(loadedTag: Tag, currentRequestId = requestId) {
    const fqnValue = classificationFqn(loadedTag.classification);
    if (!fqnValue) {
      parentClassification.value = undefined;
      return;
    }

    try {
      const loadedClassification = await metadataClient.api.categories.getClassificationByName(
        fqnValue,
        {
          fields: ["owners", "usageCount", "termCount", "domains"],
        }
      );
      if (currentRequestId === requestId) {
        parentClassification.value = loadedClassification;
      }
    } catch {
      if (currentRequestId === requestId) {
        parentClassification.value = undefined;
      }
    }
  }

  async function toggleDisabled() {
    if (!tag.value?.id || operating.value) {
      toast.error("标签缺少 ID，无法更新");
      return;
    }

    const currentTag = tag.value;
    const tagId = currentTag.id;
    if (!tagId) {
      toast.error("标签缺少 ID，无法更新");
      return;
    }
    operating.value = true;
    try {
      tag.value = await metadataClient.api.categories.patchTag(
        tagId,
        buildTagDisabledPatch(currentTag, !currentTag.disabled)
      );
      toast.success(currentTag.disabled ? "标签已启用" : "标签已禁用");
      await refreshDetails();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "更新标签状态失败");
    } finally {
      operating.value = false;
    }
  }

  function applySavedTag(saved: Tag) {
    tag.value = tag.value ? { ...tag.value, ...saved } : saved;
  }

  return {
    applySavedTag,
    entityFqn,
    errorMessage,
    errorStatus,
    loadDetails,
    loading,
    operating,
    parentClassification,
    parentFqn,
    refreshDetails,
    tag,
    toggleDisabled,
  };
}
