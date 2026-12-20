<script lang="ts" setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { metadataClient, type Tag, type TagLabel } from "@/ontology/api/om";
import {
  isAbortError,
  normalizeSearchResponse,
  termQueryFilter,
} from "@/ontology/components/om/common/member-options";
import {
  mergeTagLabelOptions,
  sortTagOptionsByFamilyPriority,
  type TagLabelOption,
  tagLabelDisplayName,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";

interface TierSelectPickerProps {
  align?: "start" | "center" | "end";
  autoLoad?: boolean;
  class?: string;
  clearable?: boolean;
  disabled?: boolean;
  emptyText?: string;
  includeDisabled?: boolean;
  loadingText?: string;
  maxTagCount?: number;
  modelValue?: TagLabelOption | TagLabelOption[] | null;
  multiple?: boolean;
  pageSize?: number;
  parentFqn?: string;
  placeholder?: string;
  sameWidth?: boolean;
}

const props = withDefaults(defineProps<TierSelectPickerProps>(), {
  align: "start",
  autoLoad: true,
  clearable: true,
  disabled: false,
  emptyText: "暂无分级",
  includeDisabled: false,
  loadingText: "分级加载中...",
  multiple: false,
  pageSize: 10,
  parentFqn: "Tier",
  placeholder: "请选择分级",
  sameWidth: true,
});

const emit = defineEmits<{
  "update:modelValue": [value: TagLabelOption | TagLabelOption[] | null];
  change: [value: TagLabelOption | TagLabelOption[] | null];
  error: [error: unknown];
}>();

const options = ref<TagLabelOption[]>([]);
const loading = ref(false);
const page = ref(1);
const total = ref(0);
const lastPageSize = ref(0);
const currentQuery = ref("");
const requestSeq = ref(0);
let abortController: AbortController | undefined;
let searchTimer: ReturnType<typeof setTimeout> | undefined;

const selectedValue = computed({
  get: () => props.modelValue ?? (props.multiple ? [] : null),
  set: (value) => {
    if (props.disabled) {
      return;
    }
    emit("update:modelValue", value);
    emit("change", value);
  },
});

const mergedOptions = computed(() => mergeTagLabelOptions(options.value, props.modelValue));

const hasMore = computed(() => {
  if (loading.value) {
    return false;
  }
  if (total.value > 0) {
    return options.value.length < total.value;
  }
  return lastPageSize.value >= props.pageSize;
});

onMounted(() => {
  if (props.autoLoad && !props.disabled) {
    void loadOptions({ query: "", reset: true });
  }
});

onBeforeUnmount(() => {
  abortController?.abort();
  clearSearchTimer();
});

watch(
  () => [props.autoLoad, props.disabled, props.includeDisabled, props.pageSize, props.parentFqn],
  () => {
    if (props.autoLoad && !props.disabled) {
      void loadOptions({ query: currentQuery.value, reset: true });
    }
  }
);

function handleSearch(query: string) {
  if (props.disabled) {
    return;
  }

  clearSearchTimer();
  searchTimer = setTimeout(() => {
    void loadOptions({ query, reset: true });
  }, 300);
}

function handleLoadMore() {
  if (props.disabled || loading.value || !hasMore.value) {
    return;
  }

  void loadOptions({ query: currentQuery.value, reset: false });
}

async function loadOptions({ query, reset }: { query: string; reset: boolean }) {
  const normalizedQuery = query.trim();
  const nextPage = reset ? 1 : page.value + 1;
  const currentSeq = requestSeq.value + 1;
  requestSeq.value = currentSeq;
  abortController?.abort();
  abortController = new AbortController();
  loading.value = true;

  try {
    const result = normalizedQuery
      ? await loadSearchOptions(normalizedQuery, nextPage, abortController.signal)
      : await loadTagOptions(nextPage, abortController.signal);

    if (currentSeq !== requestSeq.value) {
      return;
    }

    currentQuery.value = normalizedQuery;
    page.value = nextPage;
    total.value = result.total;
    lastPageSize.value = result.pageSize;
    options.value = reset
      ? mergeOptions([], result.options)
      : mergeOptions(options.value, result.options);
  } catch (error) {
    if (isAbortError(error) || currentSeq !== requestSeq.value) {
      return;
    }

    toast.error(error instanceof Error ? error.message : "分级列表加载失败");
    emit("error", error);
  } finally {
    if (currentSeq === requestSeq.value) {
      loading.value = false;
    }
  }
}

async function loadTagOptions(pageNumber: number, signal: AbortSignal) {
  const response = await metadataClient.api.categories.listTags({
    disabled: props.includeDisabled ? undefined : false,
    fields: ["usageCount", "owners", "domains"],
    limit: props.pageSize,
    page: pageNumber,
    parent: props.parentFqn,
    signal,
  });
  const tierOptions = sortTagOptionsByFamilyPriority(
    response.data.filter(isSelectableTierTag).map(tierTagToOption).filter(hasOptionValue),
    props.parentFqn
  );

  return {
    options: tierOptions,
    pageSize: response.data.length,
    total: response.total && response.total > pageNumber * props.pageSize ? response.total : 0,
  };
}

async function loadSearchOptions(query: string, pageNumber: number, signal: AbortSignal) {
  const response = await metadataClient.api.members.searchEntities<Tag>(
    {
      from: (pageNumber - 1) * props.pageSize,
      limit: props.pageSize,
      query: `*${query}*`,
      queryFilter: props.includeDisabled ? undefined : termQueryFilter({ disabled: "false" }),
      searchIndex: "TAG",
    },
    { signal }
  );
  const normalized = normalizeSearchResponse(response);
  const tierOptions = sortTagOptionsByFamilyPriority(
    normalized.data.filter(isSelectableTierTag).map(tierTagToOption).filter(hasOptionValue),
    props.parentFqn
  );

  return {
    options: tierOptions,
    pageSize: normalized.data.length,
    total: 0,
  };
}

function tierTagToOption(tagEntity: Tag): TagLabelOption {
  const tagFQN = tagEntity.fullyQualifiedName || tagEntity.name;
  const tag: TagLabel = {
    description: tagEntity.description,
    displayName: tagEntity.displayName,
    name: tagEntity.name,
    source: "Classification",
    style: tagEntity.style,
    tagFQN,
  };

  return {
    label: tagLabelDisplayName(tagEntity, "未命名分级"),
    raw: tagEntity,
    tag,
    value: tagFQN,
  };
}

function isSelectableTierTag(tag: Tag) {
  const value = tag.fullyQualifiedName || tag.name;
  if (!value || value === props.parentFqn) {
    return false;
  }
  if (!props.includeDisabled && tag.disabled === true) {
    return false;
  }

  const parent = referenceFqn(tag.parent);
  const classification = referenceFqn(tag.classification);
  return (
    value.startsWith(`${props.parentFqn}.`) ||
    parent === props.parentFqn ||
    classification === props.parentFqn
  );
}

function referenceFqn(reference?: string | { fullyQualifiedName?: string; name?: string }) {
  if (!reference) {
    return undefined;
  }
  if (typeof reference === "string") {
    return reference;
  }
  return reference.fullyQualifiedName || reference.name;
}

function hasOptionValue(option: TagLabelOption) {
  return Boolean(option.value);
}

function mergeOptions(existingOptions: TagLabelOption[], incomingOptions: TagLabelOption[]) {
  const map = new Map<string, TagLabelOption>();
  for (const option of [...existingOptions, ...incomingOptions]) {
    if (option.value) {
      map.set(option.value, option);
    }
  }
  return [...map.values()];
}

function clearSearchTimer() {
  if (searchTimer) {
    clearTimeout(searchTimer);
    searchTimer = undefined;
  }
}
</script>

<template>
  <UniversalSelect
    label-key="label"
    value-key="value"
    v-model="selectedValue"
    :align="align"
    :class="props.class"
    :clearable="clearable"
    :disabled="disabled"
    :empty-text="emptyText"
    :has-more="hasMore"
    :loading="loading"
    :loading-text="loadingText"
    :max-tag-count="maxTagCount"
    :multiple="multiple"
    :options="mergedOptions"
    :placeholder="placeholder"
    :same-width="sameWidth"
    @load-more="handleLoadMore"
    @search="handleSearch" />
</template>
