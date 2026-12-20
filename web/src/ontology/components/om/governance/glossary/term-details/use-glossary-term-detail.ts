import { computed, onBeforeUnmount, ref, watch } from "vue";

import { ApiError, type Glossary, type GlossaryTerm, metadataClient } from "@/ontology/api/om";
import { glossaryReferenceFqn, normalizeGlossaryFqn } from "../glossary-utils";
import { termFqn } from "./glossary-term-detail-types";

export function useGlossaryTermDetail(fqn: () => string) {
  const term = ref<GlossaryTerm>();
  const glossary = ref<Glossary>();
  const loading = ref(false);
  const errorMessage = ref("");
  const errorStatus = ref<number>();
  let requestId = 0;
  let controller: AbortController | undefined;

  const entityFqn = computed(() => termFqn(term.value) || fqn());
  const glossaryFqn = computed(
    () => normalizeGlossaryFqn(glossary.value) || glossaryReferenceFqn(term.value?.glossary)
  );

  watch(
    fqn,
    () => {
      void loadDetails();
    },
    { immediate: true }
  );

  onBeforeUnmount(() => controller?.abort());

  async function loadDetails(
    options: { clearOnError?: boolean; showLoading?: boolean; silent?: boolean } = {}
  ) {
    const currentFqn = fqn();
    const currentRequestId = ++requestId;
    controller?.abort();
    controller = new AbortController();

    if (!currentFqn) {
      term.value = undefined;
      glossary.value = undefined;
      errorMessage.value = "术语路径不合法";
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
      const loadedTerm = await metadataClient.api.glossary.getGlossaryTermByFqn(currentFqn, {
        signal: controller.signal,
      });
      if (!isCurrentRequest(currentRequestId, currentFqn)) {
        return;
      }
      term.value = loadedTerm;
      try {
        glossary.value = await loadGlossaryContext(loadedTerm, controller.signal);
      } catch (error) {
        if (isAbortError(error)) {
          return;
        }
        glossary.value = undefined;
      }
      if (!isCurrentRequest(currentRequestId, currentFqn)) {
        return;
      }
    } catch (error) {
      if (!isCurrentRequest(currentRequestId, currentFqn) || isAbortError(error)) {
        return;
      }
      if (clearOnError) {
        term.value = undefined;
        glossary.value = undefined;
      }
      if (!silent) {
        errorStatus.value = error instanceof ApiError ? error.status : undefined;
        errorMessage.value = error instanceof Error ? error.message : "术语详情加载失败";
      }
    } finally {
      if (currentRequestId === requestId && showLoading) {
        loading.value = false;
      }
    }
  }

  async function loadGlossaryContext(loadedTerm: GlossaryTerm, signal: AbortSignal) {
    const reference = loadedTerm.glossary;
    if (
      reference &&
      typeof reference !== "string" &&
      reference.id &&
      !reference.fullyQualifiedName &&
      !reference.name
    ) {
      return metadataClient.api.glossary.getGlossaryById(reference.id, {
        fields: ["owners", "reviewers", "domains", "termCount", "usageCount"],
        signal,
      });
    }

    const referenceFqn = glossaryReferenceFqn(reference);
    if (!referenceFqn) {
      return undefined;
    }
    return metadataClient.api.glossary.getGlossaryByName(referenceFqn, {
      fields: ["owners", "reviewers", "domains", "termCount", "usageCount"],
      signal,
    });
  }

  function isCurrentRequest(currentRequestId: number, currentFqn: string) {
    return currentRequestId === requestId && fqn() === currentFqn;
  }

  async function refreshDetails() {
    await loadDetails({ clearOnError: false, showLoading: false, silent: true });
  }

  function applySavedTerm(saved: GlossaryTerm) {
    term.value = term.value ? { ...term.value, ...saved } : saved;
  }

  function updateChildrenCount(value: number | undefined) {
    if (!term.value || value === undefined) {
      return;
    }
    term.value = { ...term.value, childrenCount: value };
  }

  function isAbortError(error: unknown) {
    return error instanceof DOMException && error.name === "AbortError";
  }

  return {
    applySavedTerm,
    entityFqn,
    errorMessage,
    errorStatus,
    glossary,
    glossaryFqn,
    loadDetails,
    loading,
    refreshDetails,
    term,
    updateChildrenCount,
  };
}
