<script lang="ts" setup>
// biome-ignore-all lint/correctness/noUnusedImports: Vue SFC template bindings are consumed by the Vue compiler.
// biome-ignore-all lint/correctness/noUnusedVariables: Vue SFC template bindings are consumed by the Vue compiler.
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { metadataClient, type OpenMetadataUser } from "@/ontology/api/om";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import { normalizeListResponse, normalizeSearchResponse, termQueryFilter } from "../member-options";
import {
  type EntityReferenceOption,
  mergeOptions,
  userToReferenceOption,
} from "./entity-reference-option";

interface UserPickerProps {
  adminOnly?: boolean;
  align?: "start" | "center" | "end";
  autoLoad?: boolean;
  class?: string;
  clearable?: boolean;
  disabled?: boolean;
  emptyText?: string;
  excludeCurrentUser?: boolean;
  includeBot?: boolean;
  loadingText?: string;
  maxTagCount?: number;
  modelValue?: EntityReferenceOption | EntityReferenceOption[] | null;
  multiple?: boolean;
  pageSize?: number;
  placeholder?: string;
  sameWidth?: boolean;
}

const props = withDefaults(defineProps<UserPickerProps>(), {
  adminOnly: false,
  align: "start",
  autoLoad: true,
  clearable: true,
  disabled: false,
  emptyText: "暂无用户",
  excludeCurrentUser: false,
  includeBot: false,
  loadingText: "用户加载中...",
  maxTagCount: undefined,
  multiple: false,
  pageSize: 20,
  placeholder: "请选择用户",
  sameWidth: true,
});

const emit = defineEmits<{
  "update:modelValue": [value: EntityReferenceOption | EntityReferenceOption[] | null];
  change: [value: EntityReferenceOption | EntityReferenceOption[] | null];
  error: [error: unknown];
}>();

const userStore = useMetadataUserStore();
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
  () => [props.includeBot, props.excludeCurrentUser, props.adminOnly, props.pageSize],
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
    const users = await fetchUserOptions(query.trim(), abortController.signal);
    if (currentSeq !== requestSeq.value) {
      return;
    }
    options.value = users.map(userToReferenceOption);
  } catch (error) {
    if (isAbortError(error) || currentSeq !== requestSeq.value) {
      return;
    }
    toast.error(error instanceof Error ? error.message : "用户列表加载失败");
    emit("error", error);
  } finally {
    if (currentSeq === requestSeq.value) {
      loading.value = false;
    }
  }
}

async function fetchUserOptions(query: string, signal: AbortSignal) {
  if (query) {
    const response = await metadataClient.api.members.searchEntities<OpenMetadataUser>(
      {
        deleted: false,
        limit: props.pageSize,
        query,
        queryFilter: buildSearchFilter(),
        searchIndex: "USER",
      },
      { signal }
    );

    // Search filters can vary by backend mapping, so keep a client-side pass
    // for bot/admin/current-user constraints after the API query_filter.
    return normalizeSearchResponse(response).data.filter(matchesUserFilter);
  }

  const response = await metadataClient.api.members.listUsers(
    {
      fields: "profile,teams,roles,domains",
      include: "non-deleted",
      isAdmin: props.adminOnly ? true : undefined,
      isBot: props.includeBot ? undefined : false,
      limit: props.pageSize,
    },
    { signal }
  );

  return normalizeListResponse(response, 1, props.pageSize).data.filter(matchesUserFilter);
}

function buildSearchFilter() {
  const terms: Record<string, boolean> = {};
  if (!props.includeBot) {
    terms.isBot = false;
  }
  if (props.adminOnly) {
    terms.isAdmin = true;
  }

  return Object.keys(terms).length ? termQueryFilter(terms) : undefined;
}

function matchesUserFilter(user: OpenMetadataUser) {
  if (!props.includeBot && user.isBot) {
    return false;
  }
  if (props.adminOnly && !user.isAdmin) {
    return false;
  }
  if (props.excludeCurrentUser && isSameUser(user, userStore.user)) {
    return false;
  }

  return true;
}

function isSameUser(candidate: OpenMetadataUser, current?: OpenMetadataUser) {
  if (!current) {
    return false;
  }

  return (
    (Boolean(candidate.id) && candidate.id === current.id) ||
    (Boolean(candidate.name) && candidate.name === current.name) ||
    (Boolean(candidate.email) && candidate.email === current.email)
  );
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
