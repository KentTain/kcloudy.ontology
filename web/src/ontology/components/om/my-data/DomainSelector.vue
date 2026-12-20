<script lang="ts" setup>
import { CheckIcon, ChevronDownIcon, Globe2Icon, SearchIcon } from "lucide-vue-next";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import { type Domain, metadataClient } from "@/ontology/api/om";

const props = defineProps<{
  modelValue?: Domain;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: Domain | undefined];
}>();

const selectorOpen = ref(false);
const query = ref("");
const domains = ref<Domain[]>([]);
const loading = ref(false);
let debounceTimer: ReturnType<typeof setTimeout> | undefined;

const selectedLabel = computed(
  () => props.modelValue?.displayName || props.modelValue?.name || "全部域"
);

async function loadDomains() {
  loading.value = true;
  try {
    const response = await metadataClient.api.myData.listDomains({
      page: 1,
      query: query.value,
      size: 20,
    });
    domains.value = response.items;
  } catch (error) {
    domains.value = [];
    toast.error(error instanceof Error ? error.message : "域列表加载失败");
  } finally {
    loading.value = false;
  }
}

function selectDomain(domain?: Domain) {
  emit("update:modelValue", domain);
  selectorOpen.value = false;
}

watch(query, () => {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
  debounceTimer = setTimeout(loadDomains, 300);
});

watch(selectorOpen, (value) => {
  if (value) {
    loadDomains();
  }
});

onMounted(loadDomains);

onBeforeUnmount(() => {
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
});
</script>

<template>
  <Popover v-model:open="selectorOpen">
    <PopoverTrigger as-child>
      <Button class="h-10 min-w-37.5 justify-between gap-2 bg-white" type="button" variant="outline" :data-active="Boolean(modelValue)">
        <Globe2Icon class="size-4 text-primary" />
        <span class="min-w-0 flex-1 truncate text-left">{{ selectedLabel }}</span>
        <ChevronDownIcon class="size-4 text-muted-foreground" />
      </Button>
    </PopoverTrigger>

    <PopoverContent align="end" class="w-72 overflow-hidden p-0">
      <div class="border-b p-2">
        <div class="relative">
          <SearchIcon class="absolute top-2.5 left-2 size-4 text-muted-foreground" />
          <Input class="h-9 pl-8" placeholder="搜索域" v-model="query" />
        </div>
      </div>
      <div class="max-h-72 overflow-auto p-1">
        <button class="flex w-full items-center gap-2 rounded-sm px-2 py-2 text-left text-sm hover:bg-muted" type="button" @click="selectDomain()">
          <CheckIcon :class="['size-4', !modelValue ? 'opacity-100' : 'opacity-0']" />
          全部域
        </button>
        <div class="space-y-2 p-2" v-if="loading">
          <Skeleton class="h-8 w-full" />
          <Skeleton class="h-8 w-5/6" />
        </div>
        <button
          class="flex w-full items-center gap-2 rounded-sm px-2 py-2 text-left text-sm hover:bg-muted"
          type="button"
          v-for="domain in domains"
          :key="domain.id ?? domain.fullyQualifiedName"
          @click="selectDomain(domain)">
          <CheckIcon :class="['size-4', modelValue?.id === domain.id ? 'opacity-100' : 'opacity-0']" />
          <span class="min-w-0 flex-1 truncate">{{ domain.displayName || domain.name }}</span>
        </button>
        <p class="px-3 py-4 text-center text-sm text-muted-foreground" v-if="!loading && domains.length === 0">没有找到域</p>
      </div>
    </PopoverContent>
  </Popover>
</template>
