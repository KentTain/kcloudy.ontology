import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { type Classification, metadataClient } from "@/ontology/api/om";
import { normalizeFqn } from "./category-utils";

export function useCategories() {
  const route = useRoute();
  const router = useRouter();
  const classifications = ref<Classification[]>([]);
  const currentClassification = ref<Classification>();
  const selectedClassificationFqn = ref("");
  const listLoading = ref(false);
  const detailLoading = ref(false);
  const listError = ref("");
  const detailError = ref("");
  const sideBarOpen = ref(true);
  let detailRequestId = 0;

  const hasClassifications = computed(() => classifications.value.length > 0);

  watch(
    () => route.query.classification,
    (value) => {
      const fqn = typeof value === "string" ? value : "";
      if (fqn && fqn !== selectedClassificationFqn.value) {
        selectedClassificationFqn.value = fqn;
        setCurrentClassificationFromList(fqn);
        void loadClassificationDetail(fqn);
      }
    }
  );

  async function loadClassifications(
    options: { preferredFqn?: string; selectFirst?: boolean } = {}
  ) {
    listLoading.value = true;
    listError.value = "";

    try {
      const response = await metadataClient.api.categories.listClassifications({
        fields: ["termCount", "owners", "domains"],
        limit: 1000,
      });
      classifications.value = response.data;

      const routeFqn =
        options.preferredFqn ||
        (typeof route.query.classification === "string" ? route.query.classification : "");
      const next =
        findClassification(routeFqn) ||
        (options.selectFirst !== false ? classifications.value[0] : undefined);

      if (next) {
        await selectClassification(normalizeFqn(next), { replace: true });
      } else {
        currentClassification.value = undefined;
        selectedClassificationFqn.value = "";
        await syncQuery("", true);
      }
    } catch (error) {
      listError.value = error instanceof Error ? error.message : "分类列表加载失败";
      toast.error(listError.value);
      classifications.value = [];
      currentClassification.value = undefined;
    } finally {
      listLoading.value = false;
    }
  }

  async function loadClassificationDetail(fqn = selectedClassificationFqn.value) {
    const requestId = ++detailRequestId;
    if (!fqn) {
      currentClassification.value = undefined;
      detailError.value = "";
      detailLoading.value = false;
      return;
    }

    detailLoading.value = true;
    detailError.value = "";
    try {
      const classification = await metadataClient.api.categories.getClassificationByName(fqn, {
        fields: ["owners", "usageCount", "termCount", "domains"],
      });
      if (requestId !== detailRequestId || selectedClassificationFqn.value !== fqn) {
        return;
      }
      currentClassification.value = classification;
      updateClassificationInList(classification);
    } catch (error) {
      if (requestId !== detailRequestId) {
        return;
      }
      detailError.value = error instanceof Error ? error.message : "分类详情加载失败";
      toast.error(detailError.value);
    } finally {
      if (requestId === detailRequestId) {
        detailLoading.value = false;
      }
    }
  }

  async function selectClassification(fqn: string, options: { replace?: boolean } = {}) {
    if (!fqn) {
      return;
    }

    selectedClassificationFqn.value = fqn;
    setCurrentClassificationFromList(fqn);
    await syncQuery(fqn, options.replace);
    await loadClassificationDetail(fqn);
  }

  async function syncQuery(fqn: string, replace = false) {
    const query = { ...route.query };
    if (fqn) {
      query.classification = fqn;
    } else {
      delete query.classification;
    }

    const navigation = { query };
    if (replace) {
      await router.replace(navigation);
    } else {
      await router.push(navigation);
    }
  }

  function findClassification(fqn: string) {
    if (!fqn) {
      return undefined;
    }

    return classifications.value.find((item) => normalizeFqn(item) === fqn || item.name === fqn);
  }

  function setCurrentClassificationFromList(fqn: string) {
    const classification = findClassification(fqn);
    if (classification) {
      currentClassification.value = classification;
    } else if (currentClassification.value && normalizeFqn(currentClassification.value) !== fqn) {
      currentClassification.value = undefined;
    }
  }

  function updateClassificationInList(classification: Classification) {
    const fqn = normalizeFqn(classification);
    classifications.value = classifications.value.map((item) =>
      normalizeFqn(item) === fqn || item.id === classification.id
        ? { ...item, ...classification }
        : item
    );
  }

  function toggleSidebar() {
    sideBarOpen.value = !sideBarOpen.value;
  }

  return {
    classifications,
    currentClassification,
    detailError,
    detailLoading,
    hasClassifications,
    listError,
    listLoading,
    loadClassificationDetail,
    loadClassifications,
    selectClassification,
    selectedClassificationFqn,
    sideBarOpen,
    toggleSidebar,
    updateClassificationInList,
  };
}
