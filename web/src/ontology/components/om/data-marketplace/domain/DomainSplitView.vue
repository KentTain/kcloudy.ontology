<script lang="ts" setup>
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Button } from "@/components/ui/button";
import { type Domain, metadataClient } from "@/ontology/api/om";
import DomainDetails from "./DomainDetails.vue";
import DomainTreeSidebar from "./DomainTreeSidebar.vue";
import type { DomainDetailsTab } from "./domain-options";

const props = defineProps<{
  selectedFqn?: string;
}>();

const emit = defineEmits<{
  "update:selectedFqn": [value: string | undefined];
  addAsset: [value: Domain];
  addDataProduct: [value: Domain];
  addSubDomain: [value: Domain];
  delete: [value: Domain];
  edit: [value: Domain];
  refresh: [];
}>();

const sidebarRef = ref<InstanceType<typeof DomainTreeSidebar>>();
const detailsRef = ref<InstanceType<typeof DomainDetails>>();
const domain = ref<Domain | undefined>();
const loading = ref(false);
const expanded = ref(false);
const sidebarVisible = ref(true);
const activeTab = ref<DomainDetailsTab>("overview");

const selectedFqnModel = computed({
  get: () => props.selectedFqn,
  set: (value) => emit("update:selectedFqn", value),
});

watch(
  selectedFqnModel,
  (fqn) => {
    void loadDomain(fqn);
  },
  { immediate: true }
);

defineExpose({
  applyDomainSaved,
  refresh: async () => {
    await sidebarRef.value?.refresh();
    await loadDomain(selectedFqnModel.value);
  },
  refreshAssets: () => detailsRef.value?.refreshAssets(),
  refreshDataProducts: () => detailsRef.value?.refreshDataProducts(),
  refreshSubDomains: () => detailsRef.value?.refreshSubDomains(),
});

async function loadDomain(fqn?: string) {
  if (!fqn) {
    domain.value = undefined;
    return;
  }
  loading.value = true;
  try {
    domain.value = await metadataClient.api.domain.getDomainByName(fqn);
  } catch (error) {
    domain.value = undefined;
    toast.error(error instanceof Error ? error.message : "域详情加载失败");
  } finally {
    loading.value = false;
  }
}

function handleLoaded(domains: Domain[]) {
  if (!selectedFqnModel.value && domains[0]) {
    selectedFqnModel.value = domains[0].fullyQualifiedName || domains[0].name;
  }
}

function refreshDetails() {
  void loadDomain(selectedFqnModel.value);
  emit("refresh");
}

function applyDomainSaved(saved: Domain) {
  sidebarRef.value?.updateDomain(saved);
  detailsRef.value?.applyDomainSaved(saved);

  if (domain.value && isSameDomain(domain.value, saved)) {
    domain.value = mergeDomainDetails(domain.value, saved);
  }
  emit("refresh");
}

function isSameDomain(left: Domain, right: Domain) {
  return Boolean(
    (left.id && right.id && left.id === right.id) ||
      (domainKey(left) && domainKey(left) === domainKey(right))
  );
}

function domainKey(value?: Domain) {
  return value?.fullyQualifiedName || value?.name || "";
}

function mergeDomainDetails(current: Domain, saved: Domain): Domain {
  return {
    ...current,
    ...saved,
    children: saved.children ?? current.children,
    childrenCount: saved.childrenCount ?? current.childrenCount,
    parent: saved.parent ?? current.parent,
  };
}
</script>

<template>
  <div class="flex min-h-0 flex-1 overflow-hidden rounded-md border bg-background">
    <div class="h-full w-80 shrink-0" v-show="sidebarVisible && !expanded">
      <DomainTreeSidebar
        ref="sidebarRef"
        :selected-fqn="selectedFqnModel"
        @add-sub-domain="emit('addSubDomain', $event)"
        @delete="emit('delete', $event)"
        @edit="emit('edit', $event)"
        @loaded="handleLoaded"
        @select="selectedFqnModel = $event" />
    </div>

    <div class="flex min-w-0 flex-1 flex-col overflow-hidden">
      <DomainDetails
        embedded
        mode="split"
        v-if="domain || loading"
        ref="detailsRef"
        :active-tab="activeTab"
        :domain="domain"
        :expanded="expanded"
        :loading="loading"
        :show-sidebar-toggle="!expanded"
        @add-asset="emit('addAsset', $event)"
        @add-data-product="emit('addDataProduct', $event)"
        @add-sub-domain="emit('addSubDomain', $event)"
        @delete="emit('delete', $event)"
        @edit="emit('edit', $event)"
        @refresh="refreshDetails"
        @tab-change="activeTab = $event"
        @toggle-expanded="expanded = !expanded"
        @toggle-sidebar="sidebarVisible = !sidebarVisible" />
      <div class="flex h-full items-center justify-center p-8 text-center" v-else>
        <div class="grid gap-3">
          <h3 class="text-sm font-semibold">请选择域节点</h3>
          <p class="text-sm text-muted-foreground">从左侧域树选择一个节点查看详情。</p>
          <Button type="button" variant="outline" v-if="!sidebarVisible" @click="sidebarVisible = true">展开域树</Button>
        </div>
      </div>
    </div>
  </div>
</template>
