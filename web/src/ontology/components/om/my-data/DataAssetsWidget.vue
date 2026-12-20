<script lang="ts" setup>
import { DatabaseIcon, FolderSearchIcon } from "lucide-vue-next";
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { metadataClient, type SearchBucket } from "@/ontology/api/om";
import { getServiceIconSrc } from "@/ontology/components/om/service-icon-utils";
import MyDataEmptyState from "./MyDataEmptyState.vue";
import MyDataWidgetFooter from "./MyDataWidgetFooter.vue";
import MyDataWidgetHeader from "./MyDataWidgetHeader.vue";
import MyDataWidgetShell from "./MyDataWidgetShell.vue";
import {
  buildDomainFilter,
  formatNumber,
  formatServiceType,
  getExploreServiceTypePath,
  PAGE_SIZE_MEDIUM,
  type ServiceSortKey,
  serviceSortOptions,
  sortServiceBuckets,
} from "./my-data-utils";

const props = defineProps<{
  domainFqn?: string;
}>();

const router = useRouter();
const loading = ref(false);
const services = ref<SearchBucket[]>([]);
const selectedSort = ref<ServiceSortKey>("high-to-low");

const sortedServices = computed(() => sortServiceBuckets(services.value, selectedSort.value));
const visibleServices = computed(() => sortedServices.value.slice(0, PAGE_SIZE_MEDIUM));
const showMore = computed(() => !loading.value && services.value.length > PAGE_SIZE_MEDIUM);

async function loadServices() {
  loading.value = true;
  try {
    const response = await metadataClient.api.myData.searchAssetAggregations({
      index: "dataAsset",
      query: "",
      queryFilter: buildDomainFilter(props.domainFqn),
    });
    services.value = response.aggregations?.serviceType?.buckets ?? [];
  } catch (error) {
    services.value = [];
    toast.error(error instanceof Error ? error.message : "数据资产聚合加载失败");
  } finally {
    loading.value = false;
  }
}

function openService(serviceType: string) {
  router.push(getExploreServiceTypePath(serviceType, props.domainFqn));
}

function handleSortChange(value: string) {
  if (
    value === "latest" ||
    value === "a-to-z" ||
    value === "z-to-a" ||
    value === "high-to-low" ||
    value === "low-to-high"
  ) {
    selectedSort.value = value;
  }
}

watch(() => props.domainFqn, loadServices);
watch(selectedSort, loadServices);
onMounted(loadServices);
</script>

<template>
  <MyDataWidgetShell :loading="loading">
    <template #header>
      <MyDataWidgetHeader
        title="数据资产"
        :icon="DatabaseIcon"
        :options="serviceSortOptions"
        :selected="selectedSort"
        @sort-change="handleSortChange"
        @title-click="router.push('/ontology/explore')" />
    </template>

    <div
      class="grid min-h-0 flex-1 grid-cols-[repeat(auto-fit,minmax(110px,1fr))] content-start justify-items-center gap-2 overflow-auto p-4"
      v-if="visibleServices.length">
      <button
        class="flex min-h-29.5 w-27.5 flex-col items-center justify-center rounded-lg px-3 py-3 text-center transition-colors hover:bg-accent"
        type="button"
        v-for="service in visibleServices"
        :key="service.key"
        @click="openService(service.key)">
        <span class="flex h-9 items-center justify-center">
          <img
            class="size-8 object-contain"
            v-if="getServiceIconSrc(service.key)"
            :alt="formatServiceType(service.key)"
            :src="getServiceIconSrc(service.key)" />
          <DatabaseIcon class="size-8 text-muted-foreground" v-else />
        </span>
        <span class="mt-2 truncate w-full min-h-6 text-sm font-medium leading-4 text-foreground">
          {{ formatServiceType(service.key) }}
        </span>
        <span class="mt-1 inline-flex min-w-8 items-center justify-center rounded-md bg-primary/10 px-2.5 py-1 text-xs font-medium text-primary">
          {{ formatNumber(service.doc_count) }}
        </span>
      </button>
    </div>

    <MyDataEmptyState
      action-label="探索资产"
      description="当前域下没有可展示的服务类型聚合。"
      title="暂无数据资产"
      v-else
      :icon="FolderSearchIcon"
      @action="router.push('/ontology/explore')" />

    <template #footer>
      <MyDataWidgetFooter :show="showMore" @click="router.push('/ontology/explore')" />
    </template>
  </MyDataWidgetShell>
</template>
