<script lang="ts" setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import type { TreeNode, TreeNodeValue } from "@/components";
import { TreeSelect } from "@/components";
import { type Glossary, type GlossaryTerm, metadataClient } from "@/ontology/api/om";
import {
  glossaryTermToOption,
  type TagLabelOption,
  tagLabelDisplayName,
} from "../tag-picker/tag-label-option";

type PickerNodeKind = "glossary" | "glossaryTerm" | "search";
type PickerTreeNode = TreeNode & {
  kind: PickerNodeKind;
  option?: TagLabelOption;
};

interface GlossaryTermPickerProps {
  align?: "start" | "center" | "end";
  autoLoad?: boolean;
  cascade?: boolean;
  class?: string;
  clearable?: boolean;
  disabled?: boolean;
  emptyText?: string;
  excludeFqns?: string[];
  glossaryFqn?: string;
  includeDisabled?: boolean;
  loadingText?: string;
  modelValue?: TagLabelOption[];
  pageSize?: number;
  placeholder?: string;
  sameWidth?: boolean;
  showChevron?: boolean;
  showLine?: boolean;
}

const props = withDefaults(defineProps<GlossaryTermPickerProps>(), {
  align: "start",
  autoLoad: true,
  cascade: false,
  clearable: true,
  disabled: false,
  emptyText: "暂无术语",
  excludeFqns: () => [],
  includeDisabled: false,
  loadingText: "术语加载中...",
  modelValue: () => [],
  pageSize: 100,
  placeholder: "选择术语",
  sameWidth: true,
  showChevron: true,
  showLine: false,
});

const emit = defineEmits<{
  "update:modelValue": [value: TagLabelOption[]];
  change: [value: TagLabelOption[]];
  error: [error: unknown];
}>();

const MAX_SAFE_PAGES = 500;

const treeData = ref<PickerTreeNode[]>([]);
const expandedValues = ref<TreeNodeValue[]>([]);
const loading = ref(false);
const requestSeq = ref(0);
const childControllers = new Set<AbortController>();
let abortController: AbortController | undefined;
let searchTimer: ReturnType<typeof setTimeout> | undefined;

const excludedFqns = computed(
  () => new Set(props.excludeFqns.map((value) => value.trim()).filter(Boolean))
);

const reloadKey = computed(() =>
  [
    props.autoLoad ? "1" : "0",
    props.glossaryFqn ?? "",
    props.includeDisabled ? "1" : "0",
    String(props.pageSize),
    props.excludeFqns
      .map((value) => value.trim())
      .filter(Boolean)
      .join("\n"),
  ].join("::")
);

const selectedTreeValues = computed(() =>
  (props.modelValue ?? [])
    .map((option) => option.value)
    .filter((value) => value && !excludedFqns.value.has(value))
);

const selectedDisplayNodes = computed(() =>
  (props.modelValue ?? [])
    .filter((option) => option.value && !excludedFqns.value.has(option.value))
    .map((option) => ({
      children: [],
      isLeaf: true,
      label: option.label,
      value: option.value,
    }))
);

const optionMap = computed(() => {
  const map = new Map<string, TagLabelOption>();
  for (const option of props.modelValue ?? []) {
    if (option.value && !excludedFqns.value.has(option.value)) {
      map.set(option.value, option);
    }
  }
  collectNodeOptions(treeData.value, map);
  return map;
});

onMounted(() => {
  if (props.autoLoad) {
    void loadOptions();
  }
});

onBeforeUnmount(() => {
  abortController?.abort();
  for (const controller of childControllers) {
    controller.abort();
  }
  clearSearchTimer();
});

watch(reloadKey, () => {
  if (props.autoLoad && !props.disabled) {
    void loadOptions();
  }
});

function handleSearch(query: string) {
  if (props.disabled) {
    return;
  }

  clearSearchTimer();
  searchTimer = setTimeout(() => {
    void loadOptions(query);
  }, 300);
}

function handleTreeUpdate(value: TreeNodeValue | TreeNodeValue[] | null) {
  const values = Array.isArray(value) ? value : value ? [value] : [];
  const selected = values
    .map((item) => optionMap.value.get(String(item)))
    .filter((option): option is TagLabelOption => Boolean(option));

  emit("update:modelValue", selected);
  emit("change", selected);
}

async function loadOptions(query = "") {
  const currentSeq = requestSeq.value + 1;
  requestSeq.value = currentSeq;
  abortController?.abort();
  abortController = new AbortController();
  loading.value = true;

  try {
    const nodes = query.trim()
      ? await loadSearchTree(query.trim(), abortController.signal)
      : await loadGlossaryTree(abortController.signal);
    if (currentSeq !== requestSeq.value) {
      return;
    }
    treeData.value = nodes;
    expandedValues.value =
      nodes.length === 1 && nodes[0]?.value !== undefined ? [nodes[0].value] : [];
  } catch (error) {
    if (isAbortError(error) || currentSeq !== requestSeq.value) {
      return;
    }
    treeData.value = [];
    toast.error(error instanceof Error ? error.message : "术语加载失败");
    emit("error", error);
  } finally {
    if (currentSeq === requestSeq.value) {
      loading.value = false;
    }
  }
}

async function loadGlossaryTree(signal: AbortSignal) {
  const glossaries = await fetchGlossaries(signal);

  return Promise.all(
    glossaries.map(async (glossary) => {
      const value = glossaryValue(glossary);
      const children = value ? await fetchTermChildren(value, signal) : [];
      return glossaryToNode(glossary, children);
    })
  );
}

async function fetchGlossaries(signal: AbortSignal) {
  if (props.glossaryFqn) {
    return [
      await metadataClient.api.glossary.getGlossaryByName(props.glossaryFqn, {
        fields: ["termCount", "owners", "reviewers", "tags"],
        signal,
      }),
    ];
  }

  const glossaries: Glossary[] = [];
  let after: string | undefined;
  let pages = 0;

  do {
    const response = await metadataClient.api.glossary.listGlossaries({
      after,
      fields: ["termCount", "owners", "reviewers", "tags"],
      limit: props.pageSize,
      signal,
    });
    glossaries.push(...response.data);
    after = response.paging?.after;
    pages += 1;
  } while (after && pages < MAX_SAFE_PAGES);

  return glossaries;
}

async function loadSearchTree(query: string, signal: AbortSignal) {
  const terms = await fetchSearchTerms(query, signal);
  const children = terms.filter(isAllowedTerm).map(termToNode);
  const searchRoot: PickerTreeNode = {
    checkable: false,
    children,
    disabled: true,
    isLeaf: children.length === 0,
    kind: "search",
    label: "搜索结果",
    value: "__glossary_term_search__",
  };
  return [searchRoot];
}

async function fetchSearchTerms(query: string, signal?: AbortSignal) {
  const terms: GlossaryTerm[] = [];
  let offset = 0;
  let total: number | undefined;
  let pages = 0;

  do {
    const response = await metadataClient.api.glossary.searchGlossaryTerms({
      fields: ["childrenCount", "owners", "reviewers", "tags"],
      glossaryFqn: props.glossaryFqn || undefined,
      limit: props.pageSize,
      offset,
      q: query,
      signal,
    });
    terms.push(...response.data);
    offset += response.data.length;
    total = response.total;
    pages += 1;
    if (response.data.length === 0) {
      break;
    }
  } while ((total === undefined || offset < total) && pages < MAX_SAFE_PAGES);

  return terms;
}

async function fetchTermChildren(parentFqn: string, signal?: AbortSignal) {
  const terms: GlossaryTerm[] = [];
  let after: string | undefined;
  let pages = 0;

  do {
    const response = await metadataClient.api.glossary.listGlossaryTerms({
      after,
      directChildrenOf: parentFqn,
      fields: ["childrenCount", "owners", "reviewers", "tags"],
      limit: props.pageSize,
      signal,
    });
    terms.push(...response.data);
    after = response.paging?.after;
    pages += 1;
  } while (after && pages < MAX_SAFE_PAGES);

  return terms.filter(isAllowedTerm).map(termToNode);
}

function loadChildTerms(node: TreeNode, callback: (children: TreeNode[]) => void) {
  if (!node.value) {
    callback([]);
    return;
  }

  const controller = new AbortController();
  childControllers.add(controller);
  void fetchTermChildren(String(node.value), controller.signal)
    .then(callback)
    .catch((error) => {
      if (!isAbortError(error)) {
        toast.error(error instanceof Error ? error.message : "子术语加载失败");
        emit("error", error);
      }
      callback([]);
    })
    .finally(() => {
      childControllers.delete(controller);
    });
}

function glossaryToNode(glossary: Glossary, children: PickerTreeNode[]): PickerTreeNode {
  const value = glossaryValue(glossary);
  return {
    checkable: false,
    children,
    disabled: true,
    isLeaf: (glossary.termCount ?? children.length) === 0,
    kind: "glossary",
    label: tagLabelDisplayName(glossary, "未命名业务术语"),
    value,
  };
}

function termToNode(term: GlossaryTerm): PickerTreeNode {
  const option = glossaryTermToOption(term);
  return {
    children: [],
    disabled: term.disabled === true,
    isLeaf: (term.childrenCount ?? 0) === 0,
    kind: "glossaryTerm",
    label: option.label,
    option,
    value: option.value,
  };
}

function isAllowedTerm(term: GlossaryTerm) {
  const value = term.fullyQualifiedName || term.name;
  if (!value || excludedFqns.value.has(value)) {
    return false;
  }
  return props.includeDisabled || term.disabled !== true;
}

function collectNodeOptions(nodes: TreeNode[], map: Map<string, TagLabelOption>) {
  for (const node of nodes) {
    const option = (node as PickerTreeNode).option;
    if (option?.value && !excludedFqns.value.has(option.value)) {
      map.set(option.value, option);
    }
    collectNodeOptions(node.children ?? [], map);
  }
}

function glossaryValue(glossary: Glossary) {
  return glossary.fullyQualifiedName || glossary.name;
}

function isAbortError(error: unknown) {
  return error instanceof DOMException && error.name === "AbortError";
}

function clearSearchTimer() {
  if (searchTimer) {
    clearTimeout(searchTimer);
    searchTimer = undefined;
  }
}
</script>

<template>
  <TreeSelect
    checkable
    multiple
    searchable
    :align="align"
    :cascade="cascade"
    :class="props.class"
    :clearable="clearable"
    :data="treeData"
    :disabled="disabled"
    :empty-text="emptyText"
    :expanded-value="expandedValues"
    :load-data="loadChildTerms"
    :loading="loading"
    :loading-text="loadingText"
    :model-value="selectedTreeValues"
    :placeholder="placeholder"
    :same-width="sameWidth"
    :show-chevron="showChevron"
    :selected-nodes="selectedDisplayNodes"
    :show-line="showLine"
    @search="handleSearch"
    @update:expanded-value="expandedValues = $event"
    @update:model-value="handleTreeUpdate" />
</template>
