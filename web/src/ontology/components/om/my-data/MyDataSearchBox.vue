<script lang="ts" setup>
import { BoxesIcon, ClockIcon, SearchIcon } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import { type MetadataAsset, metadataClient } from "@/ontology/api/om";
import { isMetadataAssetType } from "@/ontology/api/om/models/metadata-asset";
import AssetIcon from "@/ontology/components/om/asset-manager/AssetIcon.vue";
import { getAssetEntityIconSrc } from "@/ontology/components/om/asset-manager/asset-icon-utils";
import { normalizeAssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import {
  buildDomainFilter,
  escapeSearchQuery,
  getAssetDisplayName,
  getEntityPath,
  getExploreSearchPath,
  groupSearchSuggestions,
  PAGE_SIZE_BASE,
  toRecentlyViewedItem,
} from "./my-data-utils";
import { addRecentlyViewedItem } from "./recently-viewed";

const props = defineProps<{
  domainFqn?: string;
}>();

const RECENT_SEARCHES_KEY = "openmetadata_recent_searches";

const router = useRouter();
const keyword = ref("");
const suggestionsOpen = ref(false);
const loading = ref(false);
const suggestions = ref<MetadataAsset[]>([]);
const recentSearches = ref<string[]>(readRecentSearches());
const searchFormRef = ref<HTMLFormElement>();

let debounceTimer: ReturnType<typeof setTimeout> | undefined;
let requestId = 0;

const hasKeyword = computed(() => keyword.value.trim().length > 0);
const suggestionGroups = computed(() => groupSearchSuggestions(suggestions.value));

function readRecentSearches(): string[] {
  if (typeof window === "undefined") {
    return [];
  }

  try {
    const raw = window.localStorage.getItem(RECENT_SEARCHES_KEY);
    const parsed = raw ? (JSON.parse(raw) as string[]) : [];
    return Array.isArray(parsed) ? parsed.filter(Boolean).slice(0, 6) : [];
  } catch {
    window.localStorage.removeItem(RECENT_SEARCHES_KEY);
    return [];
  }
}

function saveRecentSearch(value: string) {
  const normalized = value.trim();
  if (!normalized || typeof window === "undefined") {
    return;
  }

  recentSearches.value = [
    normalized,
    ...recentSearches.value.filter((item) => item !== normalized),
  ].slice(0, 6);
  window.localStorage.setItem(RECENT_SEARCHES_KEY, JSON.stringify(recentSearches.value));
}

async function fetchSuggestions(value: string) {
  const currentRequestId = ++requestId;
  loading.value = true;

  try {
    const response = await metadataClient.api.myData.searchSuggestions(
      escapeSearchQuery(value),
      PAGE_SIZE_BASE,
      buildDomainFilter(props.domainFqn)
    );
    if (currentRequestId === requestId) {
      suggestions.value = response.hits.hits.map((hit) => hit._source);
    }
  } catch (error) {
    if (currentRequestId === requestId) {
      suggestions.value = [];
    }
    toast.error(error instanceof Error ? error.message : "搜索建议加载失败");
  } finally {
    if (currentRequestId === requestId) {
      loading.value = false;
    }
  }
}

function scheduleSuggestionFetch() {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }

  const value = keyword.value.trim();
  if (!value) {
    suggestions.value = [];
    loading.value = false;
    return;
  }

  debounceTimer = setTimeout(() => fetchSuggestions(value), 400);
}

async function submitSearch(value = keyword.value) {
  const normalized = value.trim();
  if (!normalized) {
    return;
  }

  saveRecentSearch(normalized);
  suggestionsOpen.value = false;
  await router.push(getExploreSearchPath(normalized, props.domainFqn));
}

async function submitSuggestion(asset: MetadataAsset) {
  const path = getEntityPath(asset, props.domainFqn);
  if (!path) {
    await submitSearch(getAssetDisplayName(asset));
    return;
  }

  saveRecentSearch(getAssetDisplayName(asset));
  addRecentlyViewedItem(toRecentlyViewedItem(asset));
  suggestionsOpen.value = false;
  await router.push(path);
}

function preventContentAutoFocus(event: Event) {
  event.preventDefault();
}

function preventSearchFormDismiss(event: Event) {
  const target = event.target;
  if (target instanceof Node && searchFormRef.value?.contains(target)) {
    event.preventDefault();
  }
}

function getGroupIconSrc(entityType: string) {
  return isMetadataAssetType(entityType) ? getAssetEntityIconSrc(entityType) : undefined;
}

function toAssetRecord(asset: MetadataAsset) {
  return normalizeAssetRecord(asset);
}

function handleInputFocus() {
  suggestionsOpen.value = hasKeyword.value;
}

watch(keyword, () => {
  suggestionsOpen.value = hasKeyword.value;
  scheduleSuggestionFetch();
});

watch(
  () => props.domainFqn,
  () => {
    requestId += 1;
    scheduleSuggestionFetch();
  }
);

onBeforeUnmount(() => {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
});
</script>

<template>
  <div class="w-full lg:max-w-140">
    <Popover v-model:open="suggestionsOpen">
      <PopoverAnchor as-child>
        <form class="relative w-full" ref="searchFormRef" @submit.prevent="submitSearch()">
          <SearchIcon class="absolute top-2.5 left-3 size-4 text-muted-foreground" />
          <Input class="h-10 rounded-md bg-white pr-3 pl-9" placeholder="搜索表、数据库、Schema、仪表盘..." v-model="keyword" @focus="handleInputFocus" />
        </form>
      </PopoverAnchor>

      <PopoverContent
        align="start"
        class="max-h-120 w-(--reka-popover-trigger-width) max-w-[calc(100vw-2rem)] overflow-y-auto p-0"
        @interact-outside="preventSearchFormDismiss"
        @open-auto-focus="preventContentAutoFocus">
        <div class="space-y-3 p-4" v-if="loading">
          <div class="flex items-center gap-2">
            <Skeleton class="size-4 rounded-sm" />
            <Skeleton class="h-4 w-20 rounded-sm" />
          </div>
          <Skeleton class="h-9 w-full rounded-md" />
          <Skeleton class="h-9 w-5/6 rounded-md" />
        </div>

        <div class="py-1" v-else-if="hasKeyword && suggestionGroups.length">
          <section class="border-b py-1 last:border-b-0" v-for="group in suggestionGroups" :key="group.entityType">
            <div class="flex items-center gap-2 px-4 py-2 text-xs text-muted-foreground">
              <img
                class="size-4 object-contain"
                v-if="getGroupIconSrc(group.entityType)"
                :alt="`${group.label}图标`"
                :src="getGroupIconSrc(group.entityType)" />
              <BoxesIcon class="size-4" v-else />
              <span>{{ group.label }}</span>
            </div>

            <button
              class="flex w-full items-center gap-3 px-4 py-2 text-left transition-colors hover:bg-muted/70"
              type="button"
              v-for="asset in group.items"
              :key="asset.id ?? `${group.entityType}:${asset.fullyQualifiedName}`"
              @click="submitSuggestion(asset)">
              <AssetIcon class="size-7 border-0 bg-transparent" :asset="toAssetRecord(asset)" />
              <span class="flex min-w-0 flex-1 items-baseline gap-2">
                <span class="shrink-0 text-sm font-medium text-primary">{{ getAssetDisplayName(asset) }}</span>
                <span class="truncate text-xs text-muted-foreground" v-if="asset.fullyQualifiedName">({{ asset.fullyQualifiedName }})</span>
              </span>
            </button>
          </section>
        </div>

        <div class="flex min-h-24 flex-col items-center justify-center px-4 py-6 text-center" v-else-if="hasKeyword">
          <SearchIcon class="size-6 text-muted-foreground/70" />
          <p class="mt-2 text-sm text-muted-foreground">未找到与“{{ keyword.trim() }}”匹配的数据资产</p>
        </div>

        <template v-else>
          <div class="flex items-center gap-2 px-4 py-3 text-xs font-medium text-muted-foreground">
            <ClockIcon class="size-4" />
            <span>最近搜索</span>
          </div>
          <button
            class="flex w-full items-center gap-3 px-4 py-2 text-left text-sm hover:bg-muted/70"
            type="button"
            v-for="item in recentSearches"
            :key="item"
            @click="submitSearch(item)">
            <ClockIcon class="size-4 text-muted-foreground" />
            <span class="truncate">{{ item }}</span>
          </button>
          <p class="px-3 pb-3 text-sm text-muted-foreground" v-if="recentSearches.length === 0">暂无最近搜索</p>
        </template>

        <div class="border-t p-2">
          <Button class="h-7 w-full text-xs" size="sm" type="button" variant="ghost" @click="suggestionsOpen = false"> 关闭 </Button>
        </div>
      </PopoverContent>
    </Popover>
  </div>
</template>
