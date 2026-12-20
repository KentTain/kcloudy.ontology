import { onBeforeUnmount, ref } from "vue";
import { toast } from "vue-sonner";

import type { MetadataAsset } from "@/ontology/api/om";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import { displayEntityName } from "./lineage-layout";

export interface LineageEntityOption {
  asset: MetadataAsset;
  entityType: string;
  fqn: string;
  label: string;
  value: string;
}

export const LINEAGE_SEARCH_PAGE_SIZE = 20;

export function useLineageEntitySearch(initialQuery = "") {
  const store = useMetadataLineageStore();
  const loading = ref(false);
  const hasMore = ref(false);
  const options = ref<LineageEntityOption[]>([]);
  const page = ref(0);
  const searchQuery = ref("");
  let abortController: AbortController | undefined;
  let requestSequence = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;

  function toOption(asset: MetadataAsset): LineageEntityOption | undefined {
    const value = asset.id || asset.fullyQualifiedName;
    const fqn = asset.fullyQualifiedName;
    if (!value || !fqn) {
      return undefined;
    }

    return {
      asset,
      entityType: String(asset.entityType ?? asset.type ?? "entity"),
      fqn,
      label: displayEntityName(asset),
      value,
    };
  }

  function mergeOptions(current: LineageEntityOption[], next: LineageEntityOption[]) {
    return [...new Map([...current, ...next].map((option) => [option.value, option])).values()];
  }

  function isAbortError(error: unknown) {
    return error instanceof DOMException && error.name === "AbortError";
  }

  function clearSearchTimer() {
    if (timer) {
      clearTimeout(timer);
      timer = undefined;
    }
  }

  async function loadOptions(query: string, reset: boolean) {
    const targetPage = reset ? 1 : page.value + 1;
    const sequence = requestSequence + 1;
    requestSequence = sequence;
    abortController?.abort();
    abortController = new AbortController();
    loading.value = true;

    try {
      const response = await store.searchEntities(query, {
        page: targetPage,
        signal: abortController.signal,
        size: LINEAGE_SEARCH_PAGE_SIZE,
      });
      if (sequence !== requestSequence) {
        return;
      }

      const nextOptions = response.items
        .map(toOption)
        .filter((option): option is LineageEntityOption => Boolean(option));
      options.value = reset ? nextOptions : mergeOptions(options.value, nextOptions);
      page.value = targetPage;
      searchQuery.value = query;
      hasMore.value = targetPage * LINEAGE_SEARCH_PAGE_SIZE < response.total;
    } catch (error) {
      if (!isAbortError(error) && sequence === requestSequence) {
        toast.error(error instanceof Error ? error.message : "实体搜索失败");
      }
    } finally {
      if (sequence === requestSequence) {
        loading.value = false;
      }
    }
  }

  function search(value: string) {
    clearSearchTimer();
    const query = value.trim();
    timer = setTimeout(() => {
      void loadOptions(query, true);
    }, 300);
  }

  function loadMore() {
    if (!loading.value && hasMore.value) {
      void loadOptions(searchQuery.value, false);
    }
  }

  function reset() {
    options.value = [];
    page.value = 0;
    searchQuery.value = "";
    void loadOptions(initialQuery, true);
  }

  onBeforeUnmount(() => {
    abortController?.abort();
    clearSearchTimer();
  });

  return { hasMore, loadMore, loading, options, reset, search };
}
