<template>
  <main class="flex h-full min-h-0 flex-col overflow-hidden bg-background">
    <div class="mx-auto flex h-full min-h-0 w-full min-w-0 flex-col gap-4 p-4 pb-0! md:p-6">
      <div class="flex min-h-0 flex-1 overflow-hidden">
        <DomainDetails
          mode="standalone"
          ref="detailsRef"
          :active-tab="activeTab"
          :domain="domain"
          :domain-fqn="currentFqn"
          :loading="loading"
          @add-asset="openAssetDialog"
          @add-data-product="openDataProductDialog"
          @add-sub-domain="openCreateSubDomain"
          @delete="confirmDeleteDomain"
          @edit="openEditDomain"
          @refresh="loadDomain"
          @tab-change="activeTab = $event" />
      </div>

      <DomainFormDialog
        v-if="formState"
        v-model:open="formOpen"
        :domain="formState.mode === 'edit' ? formState.domain : undefined"
        :mode="formState.mode"
        :parent-domain="formState.mode === 'subdomain' ? formState.parentDomain : undefined"
        @saved="handleDomainSaved" />

      <DomainAssetPickerDialog v-model:open="assetDialogOpen" :domain="domain" @saved="handleAssetSaved" />

      <DomainDataProductDialog v-model:open="dataProductDialogOpen" :domain="domain" @saved="handleDataProductSaved" />
    </div>
  </main>
</template>

<script lang="ts" setup>
import { computed, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";

import { type Domain, metadataClient } from "@/ontology/api/om";
import DomainAssetPickerDialog from "@/ontology/components/om/data-marketplace/domain/DomainAssetPickerDialog.vue";
import DomainDataProductDialog from "@/ontology/components/om/data-marketplace/domain/DomainDataProductDialog.vue";
import DomainDetails from "@/ontology/components/om/data-marketplace/domain/DomainDetails.vue";
import DomainFormDialog from "@/ontology/components/om/data-marketplace/domain/DomainFormDialog.vue";
import {
  DOMAIN_DETAILS_TABS,
  type DomainDetailsTab,
} from "@/ontology/components/om/data-marketplace/domain/domain-options";
import {
  decodeDomainFqn,
  domainDisplayName,
  domainFqn,
  domainRoute,
} from "@/ontology/components/om/data-marketplace/domain/domain-utils";
import {
  type AppBreadcrumbItem,
  useAppBreadcrumbs,
} from "@/ontology/composables/useAppBreadcrumbs";
import { useMessageBox } from "@/ontology/composables/useMessageBox";

defineOptions({
  name: "DataMarketplaceDomainDetailsPage",
});

type DomainFormState =
  | { mode: "edit"; domain: Domain; parentDomain?: undefined }
  | { mode: "subdomain"; domain?: undefined; parentDomain: Domain };

const route = useRoute();
const router = useRouter();
const messageBox = useMessageBox();
const detailsRef = ref<InstanceType<typeof DomainDetails>>();
const domain = ref<Domain | undefined>();
const loading = ref(false);
const formOpen = ref(false);
const formState = ref<DomainFormState | undefined>();
const assetDialogOpen = ref(false);
const dataProductDialogOpen = ref(false);

const validTabs = new Set(DOMAIN_DETAILS_TABS.map((tab) => tab.value));
const routeParts = computed(() => {
  const value = route.params.fqn;
  const parts = Array.isArray(value) ? value : value ? String(value).split("/") : [];
  return parts.filter(Boolean);
});
const activeTab = computed<DomainDetailsTab>({
  get: () => {
    const maybeTab = routeParts.value.at(-1);
    return maybeTab && validTabs.has(maybeTab as DomainDetailsTab)
      ? (maybeTab as DomainDetailsTab)
      : "overview";
  },
  set: (tab) => {
    if (!currentFqn.value) {
      return;
    }
    void router.replace(domainRoute(currentFqn.value, tab === "overview" ? undefined : tab));
  },
});
const currentFqn = computed(() => {
  const parts = [...routeParts.value];
  const maybeTab = parts.at(-1);
  if (maybeTab && validTabs.has(maybeTab as DomainDetailsTab)) {
    parts.pop();
  }
  return decodeDomainFqn(parts);
});
const breadcrumbParts = computed(() => currentFqn.value.split(".").filter(Boolean));
const activeTabOption = computed(() =>
  DOMAIN_DETAILS_TABS.find((tab) => tab.value === activeTab.value)
);
const breadcrumbs = computed<AppBreadcrumbItem[]>(() => {
  const isTabPage = activeTab.value !== "overview";
  const domainBreadcrumbs = breadcrumbParts.value.map((part, index) => {
    const fqn = breadcrumbParts.value.slice(0, index + 1).join(".");
    const isLastDomainPart = index === breadcrumbParts.value.length - 1;
    return {
      label: part,
      to: !isLastDomainPart || isTabPage ? domainRoute(fqn) : undefined,
    };
  });

  return [
    { label: "数据市场" },
    { label: "域", to: "/ontology/data-marketplace/domains" },
    ...domainBreadcrumbs,
    ...(isTabPage ? [{ label: activeTabOption.value?.label ?? activeTab.value }] : []),
  ];
});

useAppBreadcrumbs(breadcrumbs);

watch(
  currentFqn,
  () => {
    void loadDomain();
  },
  { immediate: true }
);

async function loadDomain() {
  if (!currentFqn.value) {
    domain.value = undefined;
    return;
  }
  loading.value = true;
  try {
    domain.value = await metadataClient.api.domain.getDomainByName(currentFqn.value);
  } catch (error) {
    domain.value = undefined;
    toast.error(error instanceof Error ? error.message : "域详情加载失败");
  } finally {
    loading.value = false;
  }
}

function openEditDomain(target: Domain) {
  formState.value = { domain: target, mode: "edit" };
  formOpen.value = true;
}

function openCreateSubDomain(target: Domain) {
  formState.value = { mode: "subdomain", parentDomain: target };
  formOpen.value = true;
}

function openAssetDialog(target: Domain) {
  domain.value = target;
  assetDialogOpen.value = true;
}

function openDataProductDialog(target: Domain) {
  domain.value = target;
  dataProductDialogOpen.value = true;
}

async function handleDomainSaved(saved: Domain) {
  if (
    formState.value?.mode === "edit" &&
    domain.value &&
    !isSameDomain(formState.value.domain, domain.value)
  ) {
    detailsRef.value?.applyDomainSaved(saved);
    return;
  }
  await loadDomain();
  const nextFqn = domainFqn(saved);
  if (nextFqn && nextFqn !== currentFqn.value) {
    await router.replace(domainRoute(nextFqn));
  }
}

function isSameDomain(left: Domain, right: Domain) {
  const leftFqn = domainFqn(left);
  const rightFqn = domainFqn(right);
  return Boolean(
    (left.id && right.id && left.id === right.id) || (leftFqn && rightFqn && leftFqn === rightFqn)
  );
}

async function handleAssetSaved() {
  await detailsRef.value?.refreshAssets();
  await loadDomain();
}

async function handleDataProductSaved() {
  activeTab.value = "data-products";
  await detailsRef.value?.refreshDataProducts();
  await loadDomain();
}

function confirmDeleteDomain(target: Domain) {
  if (!target.id) {
    toast.error("缺少域 ID，无法删除");
    return;
  }
  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      void deleteDomain(target).finally(done);
    },
    confirmText: "删除",
    content: `确定删除域「${domainDisplayName(target)}」吗？删除后不可恢复。`,
    title: "确认删除",
    type: "warning",
  });
}

async function deleteDomain(target: Domain) {
  if (!target.id) {
    return;
  }
  try {
    await metadataClient.api.domain.deleteDomain(target.id, {
      hardDelete: true,
      recursive: false,
    });
    toast.success("域已删除");
    await router.push("/ontology/data-marketplace/domains");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "域删除失败");
  }
}
</script>
