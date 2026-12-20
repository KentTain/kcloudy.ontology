<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { metadataClient } from "@/ontology/api/om";
import {
  domainToReferenceOption,
  type EntityReferenceOption,
  mergeOptions,
} from "../user-picker/entity-reference-option";

interface DomainPickerProps {
  align?: "start" | "center" | "end";
  autoLoad?: boolean;
  class?: string;
  clearable?: boolean;
  disabled?: boolean;
  emptyText?: string;
  loadingText?: string;
  maxTagCount?: number;
  modelValue?: EntityReferenceOption | EntityReferenceOption[] | null;
  multiple?: boolean;
  pageSize?: number;
  placeholder?: string;
  sameWidth?: boolean;
}

const props = withDefaults(defineProps<DomainPickerProps>(), {
  align: "start",
  autoLoad: true,
  clearable: true,
  disabled: false,
  emptyText: "暂无域",
  loadingText: "域加载中...",
  maxTagCount: undefined,
  multiple: false,
  pageSize: 20,
  placeholder: "请选择域",
  sameWidth: true,
});

const emit = defineEmits<{
  "update:modelValue": [value: EntityReferenceOption | EntityReferenceOption[] | null];
  change: [value: EntityReferenceOption | EntityReferenceOption[] | null];
  error: [error: unknown];
}>();

const options = ref<EntityReferenceOption[]>([]);
const loading = ref(false);
const requestSeq = ref(0);
let abortController: AbortController | undefined;
let searchTimer: ReturnType<typeof setTimeout> | undefined;

const selectedValue = computed({
  get: () => props.modelValue ?? (props.multiple ? [] : null),
  set: (value: EntityReferenceOption | EntityReferenceOption[] | null) => {
    if (props.disabled) {
      return;
    }
    emit("update:modelValue", value);
    emit("change", value);
  },
});

const mergedOptions = computed(() => mergeOptions(options.value, props.modelValue));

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
  () => [props.pageSize],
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

async function loadOptions(query = "") {
  const currentSeq = requestSeq.value + 1;
  requestSeq.value = currentSeq;
  abortController?.abort();
  abortController = new AbortController();
  loading.value = true;

  try {
    const response = await metadataClient.api.domain.listDomains({
      deleted: false,
      page: 1,
      query: query.trim(),
      signal: abortController.signal,
      size: props.pageSize,
    });
    if (currentSeq !== requestSeq.value) {
      return;
    }
    options.value = response.items.map(domainToReferenceOption);
  } catch (error) {
    if (isAbortError(error) || currentSeq !== requestSeq.value) {
      return;
    }
    toast.error(error instanceof Error ? error.message : "域列表加载失败");
    emit("error", error);
  } finally {
    if (currentSeq === requestSeq.value) {
      loading.value = false;
    }
  }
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
  <UniversalSelect
    label-key="label"
    value-key="value"
    v-model="selectedValue"
    :align="align"
    :class="props.class"
    :clearable="clearable"
    :disabled="disabled"
    :empty-text="emptyText"
    :loading="loading"
    :loading-text="loadingText"
    :max-tag-count="maxTagCount"
    :multiple="multiple"
    :options="mergedOptions"
    :placeholder="placeholder"
    :same-width="sameWidth"
    @search="handleSearch" />
</template>
