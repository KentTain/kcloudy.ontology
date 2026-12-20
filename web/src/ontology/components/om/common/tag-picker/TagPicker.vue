<script lang="ts" setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import type { TreeNode, TreeNodeValue } from "@/components";
import { TreeSelect } from "@/components";
import { type Classification, metadataClient, type Tag } from "@/ontology/api/om";
import { normalizeSearchResponse, termQueryFilter } from "../member-options";
import {
  mergeTagLabelOptions,
  type TagLabelOption,
  tagLabelDisplayName,
  tagToOption,
} from "./tag-label-option";

type PickerNodeKind = "classification" | "tag" | "selected";
type PickerTreeNode = TreeNode & {
  kind: PickerNodeKind;
  option?: TagLabelOption;
};

interface TagPickerProps {
  align?: "start" | "center" | "end";
  autoLoad?: boolean;
  cascade?: boolean;
  class?: string;
  classificationFqn?: string;
  clearable?: boolean;
  disabled?: boolean;
  emptyText?: string;
  excludeFqns?: string[];
  includeDisabled?: boolean;
  loadingText?: string;
  modelValue?: TagLabelOption[];
  pageSize?: number;
  placeholder?: string;
  sameWidth?: boolean;
  showChevron?: boolean;
  showLine?: boolean;
}

const props = withDefaults(defineProps<TagPickerProps>(), {
  align: "start",
  autoLoad: true,
  cascade: false,
  clearable: true,
  disabled: false,
  emptyText: "暂无标签",
  excludeFqns: () => [],
  includeDisabled: false,
  loadingText: "标签加载中...",
  modelValue: () => [],
  pageSize: 100,
  placeholder: "选择标签",
  sameWidth: true,
  showChevron: true,
  showLine: false,
});

const emit = defineEmits<{
  "update:modelValue": [value: TagLabelOption[]];
  change: [value: TagLabelOption[]];
  error: [error: unknown];
}>();

const treeData = ref<PickerTreeNode[]>([]);
const expandedValues = ref<TreeNodeValue[]>([]);
const loading = ref(false);
const requestSeq = ref(0);
let abortController: AbortController | undefined;
let searchTimer: ReturnType<typeof setTimeout> | undefined;

const excludedFqns = computed(
  () => new Set(props.excludeFqns.map((value) => value.trim()).filter(Boolean))
);

const selectedTreeValues = computed(() =>
  (props.modelValue ?? [])
    .map((option) => option.value)
    .filter((value) => value && !excludedFqns.value.has(value))
);

const displayedData = computed(() =>
  withMissingSelectedOptions(treeData.value, props.modelValue ?? [])
);

const optionMap = computed(() => {
  const map = new Map<string, TagLabelOption>();
  for (const option of props.modelValue ?? []) {
    if (option.value && !excludedFqns.value.has(option.value)) {
      map.set(option.value, option);
    }
  }
  collectNodeOptions(displayedData.value, map);
  return map;
});

onMounted(() => {
  if (props.autoLoad) {
    void loadOptions();
  }
});

onBeforeUnmount(() => {
  abortController?.abort();
  clearSearchTimer();
});

watch(
  () => [
    props.autoLoad,
    props.classificationFqn,
    props.includeDisabled,
    props.pageSize,
    props.excludeFqns.join("\n"),
  ],
  () => {
    if (props.autoLoad && !props.disabled) {
      void loadOptions();
    }
  }
);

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
      : await loadClassificationTree(abortController.signal);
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
    toast.error(error instanceof Error ? error.message : "标签加载失败");
    emit("error", error);
  } finally {
    if (currentSeq === requestSeq.value) {
      loading.value = false;
    }
  }
}

async function loadClassificationTree(signal: AbortSignal) {
  const classifications = props.classificationFqn
    ? [
        await metadataClient.api.categories.getClassificationByName(props.classificationFqn, {
          fields: ["termCount", "owners", "domains"],
          signal,
        }),
      ]
    : (
        await metadataClient.api.categories.listClassifications({
          fields: ["termCount", "owners", "domains"],
          limit: 1000,
          signal,
        })
      ).data;

  return Promise.all(
    classifications.map(async (classification) => {
      const value = classificationValue(classification);
      const children = value ? await fetchTagChildren(value, signal) : [];
      return classificationToNode(classification, children);
    })
  );
}

async function loadSearchTree(query: string, signal: AbortSignal) {
  const response = await metadataClient.api.members.searchEntities<Tag>(
    {
      limit: props.pageSize,
      query: `*${query}*`,
      queryFilter: props.includeDisabled ? undefined : termQueryFilter({ disabled: "false" }),
      searchIndex: "TAG",
    },
    { signal }
  );
  const children = normalizeSearchResponse(response)
    .data.filter(isAllowedTag)
    .filter(matchesClassification)
    .map(tagToNode);

  const searchRoot: PickerTreeNode = {
    checkable: false,
    children,
    disabled: true,
    isLeaf: children.length === 0,
    kind: "selected",
    label: "搜索结果",
    value: "__classification_tag_search__",
  };
  return [searchRoot];
}

async function fetchTagChildren(parentFqn: string, signal?: AbortSignal) {
  const response = await metadataClient.api.categories.listTags({
    disabled: props.includeDisabled ? undefined : false,
    fields: ["children", "usageCount", "owners", "domains"],
    limit: props.pageSize,
    page: 1,
    parent: parentFqn,
    signal,
  });
  return response.data.filter(isAllowedTag).map(tagToNode);
}

function classificationToNode(
  classification: Classification,
  children: PickerTreeNode[]
): PickerTreeNode {
  const value = classificationValue(classification);
  return {
    checkable: false,
    children,
    disabled: true,
    isLeaf: (classification.termCount ?? children.length) === 0,
    kind: "classification",
    label: tagLabelDisplayName(classification, "未命名分类"),
    value,
  };
}

function tagToNode(tag: Tag): PickerTreeNode {
  const option = tagToOption(tag);
  return {
    children: [],
    disabled: tag.disabled === true,
    isLeaf: true,
    kind: "tag",
    label: option.label,
    option,
    value: option.value,
  };
}

function isAllowedTag(tag: Tag) {
  const value = tag.fullyQualifiedName || tag.name;
  if (!value || excludedFqns.value.has(value)) {
    return false;
  }
  return props.includeDisabled || tag.disabled !== true;
}

function matchesClassification(tag: Tag) {
  if (!props.classificationFqn) {
    return true;
  }

  const classification =
    typeof tag.classification === "string"
      ? tag.classification
      : tag.classification?.fullyQualifiedName || tag.classification?.name;
  return (
    classification === props.classificationFqn ||
    (tag.fullyQualifiedName ?? "").startsWith(`${props.classificationFqn}.`)
  );
}

function withMissingSelectedOptions(
  nodes: PickerTreeNode[],
  selected: TagLabelOption[]
): PickerTreeNode[] {
  const existingValues = new Set<string>();
  collectNodeValues(nodes, existingValues);
  const missing = mergeTagLabelOptions([], selected).filter(
    (option) =>
      option.value && !existingValues.has(option.value) && !excludedFqns.value.has(option.value)
  );

  if (missing.length === 0) {
    return nodes;
  }

  return [
    {
      checkable: false,
      children: missing.map((option) => ({
        children: [],
        isLeaf: true,
        kind: "selected",
        label: option.label,
        option,
        value: option.value,
      })),
      disabled: true,
      kind: "selected",
      label: "已选择",
      value: "__classification_tag_selected__",
    },
    ...nodes,
  ];
}

function collectNodeValues(nodes: TreeNode[], values: Set<string>) {
  for (const node of nodes) {
    if (node.value) {
      values.add(String(node.value));
    }
    collectNodeValues(node.children ?? [], values);
  }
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

function classificationValue(classification: Classification) {
  return classification.fullyQualifiedName || classification.name;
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
    :data="displayedData"
    :disabled="disabled"
    :empty-text="emptyText"
    :expanded-value="expandedValues"
    :loading="loading"
    :loading-text="loadingText"
    :model-value="selectedTreeValues"
    :placeholder="placeholder"
    :same-width="sameWidth"
    :show-chevron="showChevron"
    :show-line="showLine"
    @search="handleSearch"
    @update:expanded-value="expandedValues = $event"
    @update:model-value="handleTreeUpdate" />
</template>
