import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { type Glossary, metadataClient } from "@/ontology/api/om";
import { normalizeGlossaryFqn } from "./glossary-utils";

export function useGlossary() {
  const route = useRoute();
  const router = useRouter();
  const glossaries = ref<Glossary[]>([]);
  const currentGlossary = ref<Glossary>();
  const selectedGlossaryFqn = ref("");
  const listLoading = ref(false);
  const detailLoading = ref(false);
  const listError = ref("");
  const detailError = ref("");
  const sideBarOpen = ref(true);
  let detailRequestId = 0;

  const hasGlossaries = computed(() => glossaries.value.length > 0);

  watch(
    () => route.query.glossary,
    (value) => {
      const fqn = typeof value === "string" ? value : "";
      if (fqn && fqn !== selectedGlossaryFqn.value) {
        selectedGlossaryFqn.value = fqn;
        setCurrentGlossaryFromList(fqn);
        void loadGlossaryDetail(fqn);
      }
    }
  );

  async function loadGlossaries(options: { preferredFqn?: string; selectFirst?: boolean } = {}) {
    listLoading.value = true;
    listError.value = "";

    try {
      const response = await metadataClient.api.glossary.listGlossaries({
        fields: ["owners", "tags", "reviewers", "domains", "mutuallyExclusive", "termCount"],
        limit: 1000,
      });
      glossaries.value = response.data;

      const routeFqn =
        options.preferredFqn ||
        (typeof route.query.glossary === "string" ? route.query.glossary : "");
      const next =
        findGlossary(routeFqn) || (options.selectFirst !== false ? glossaries.value[0] : undefined);

      if (next) {
        await selectGlossary(normalizeGlossaryFqn(next), { replace: true });
      } else {
        currentGlossary.value = undefined;
        selectedGlossaryFqn.value = "";
        await syncQuery("", true);
      }
    } catch (error) {
      listError.value = error instanceof Error ? error.message : "业务术语列表加载失败";
      toast.error(listError.value);
      glossaries.value = [];
      currentGlossary.value = undefined;
    } finally {
      listLoading.value = false;
    }
  }

  async function loadGlossaryDetail(fqn = selectedGlossaryFqn.value) {
    const requestId = ++detailRequestId;
    if (!fqn) {
      currentGlossary.value = undefined;
      detailError.value = "";
      detailLoading.value = false;
      return;
    }

    detailLoading.value = true;
    detailError.value = "";
    try {
      const glossary = await metadataClient.api.glossary.getGlossaryByName(fqn, {
        fields: [
          "owners",
          "tags",
          "reviewers",
          "domains",
          "mutuallyExclusive",
          "usageCount",
          "termCount",
        ],
      });
      if (requestId !== detailRequestId || selectedGlossaryFqn.value !== fqn) {
        return;
      }
      currentGlossary.value = glossary;
      updateGlossaryInList(glossary);
    } catch (error) {
      if (requestId !== detailRequestId) {
        return;
      }
      detailError.value = error instanceof Error ? error.message : "业务术语详情加载失败";
      toast.error(detailError.value);
    } finally {
      if (requestId === detailRequestId) {
        detailLoading.value = false;
      }
    }
  }

  async function selectGlossary(fqn: string, options: { replace?: boolean } = {}) {
    if (!fqn) {
      return;
    }

    selectedGlossaryFqn.value = fqn;
    setCurrentGlossaryFromList(fqn);
    await syncQuery(fqn, options.replace ?? true);
    await loadGlossaryDetail(fqn);
  }

  async function syncQuery(fqn: string, replace = false) {
    const query = { ...route.query };
    if (fqn) {
      query.glossary = fqn;
    } else {
      delete query.glossary;
    }

    const navigation = { query };
    if (replace) {
      await router.replace(navigation);
    } else {
      await router.push(navigation);
    }
  }

  function findGlossary(fqn: string) {
    if (!fqn) {
      return undefined;
    }

    return glossaries.value.find((item) => normalizeGlossaryFqn(item) === fqn || item.name === fqn);
  }

  function setCurrentGlossaryFromList(fqn: string) {
    const glossary = findGlossary(fqn);
    if (glossary) {
      currentGlossary.value = glossary;
    } else if (currentGlossary.value && normalizeGlossaryFqn(currentGlossary.value) !== fqn) {
      currentGlossary.value = undefined;
    }
  }

  function updateGlossaryInList(glossary: Glossary) {
    const fqn = normalizeGlossaryFqn(glossary);
    glossaries.value = glossaries.value.map((item) =>
      normalizeGlossaryFqn(item) === fqn || item.id === glossary.id
        ? { ...item, ...glossary }
        : item
    );
  }

  function toggleSidebar() {
    sideBarOpen.value = !sideBarOpen.value;
  }

  return {
    currentGlossary,
    detailError,
    detailLoading,
    glossaries,
    hasGlossaries,
    listError,
    listLoading,
    loadGlossaries,
    loadGlossaryDetail,
    selectedGlossaryFqn,
    selectGlossary,
    sideBarOpen,
    toggleSidebar,
    updateGlossaryInList,
  };
}
